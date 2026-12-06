"""SimEngine: the real Engine facade used by CLI and API (ADR-018)."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from energytwin.contracts import (
    CONTROLLER_IDS,
    FEATURE_COLUMNS,
    PV_SENSOR_ID,
    IncompatibleModelError,
    InvalidInputError,
    MissingArtifactError,
    ModelMetadata,
    OperationResult,
    Scenario,
    Simulator,
)
from energytwin.contracts.constants import DT_S
from energytwin.faults import (
    DEFAULT_NOISE,
    IsolationForestDetector,
    ResidualThresholdDetector,
    detection_metrics,
    residuals,
)
from energytwin.occupants import vary_scenario
from energytwin.physics import PhysicsAirPredictor, PhysicsTemperaturePredictor, pv_ac_power_w

from .artifacts import check_run, write_run
from .dataset import generate_dataset
from .simulation import Simulation

SUMMARY_FIELDS = ("total_load_kwh", "hvac_kwh", "pv_kwh", "import_kwh", "export_kwh", "cost",
                  "peak_kw", "comfort_violation_person_hours", "occupied_person_hours",
                  "comfort_fraction", "co2_violation_person_hours",
                  "invalid_comfort_person_hours", "worst_profile_violation_hours")
PAIRED = ("total_load_kwh", "hvac_kwh", "import_kwh", "cost", "peak_kw",
          "comfort_violation_person_hours", "comfort_fraction", "co2_violation_person_hours")


def _dump(path: Path, obj) -> str:
    path.write_text(json.dumps(obj, indent=2, sort_keys=True, default=float), encoding="utf-8")
    return str(path)


def _expected_from_reference(ref: Simulation) -> list[dict[str, float]]:
    """Digital-twin expectation for THIS run (ADR-021): one-step physics prediction from the run's
    own true state t-1, its applied actions, weather and schedule (tick 0: initial truth). The twin
    equals the plant (perfect-model assumption), so the residual is sensor noise plus fault."""
    from energytwin.contracts import zone_feature_row
    from energytwin.occupants import occupancy_counts

    sc, pred, air = ref.scenario, PhysicsTemperaturePredictor(), PhysicsAirPredictor()
    out = []
    for t in range(len(ref.states)):
        if t == 0:
            e = {f"{z}.{c}": v for z, s in ref.states[0].zones.items()
                 for c, v in (("temperature_c", s.temperature_c), ("co2_ppm", s.co2_ppm))}
            e[PV_SENSOR_ID] = 0.0
            out.append(e)
            continue
        prev, w, occ = ref.states[t - 1], sc.weather[t - 1], occupancy_counts(sc, t - 1)
        temps = {z: s.temperature_c for z, s in prev.zones.items()}
        pprev = ref.states[t - 2] if t >= 2 else prev
        rows = []
        for z in sc.zones:
            s, a = prev.zones[z.id], ref.applied[t - 1][z.id]
            rows.append(zone_feature_row(sc, z.id, s.temperature_c, pprev.zones[z.id].temperature_c,
                                         s.rh_pct, s.co2_ppm, w, occ[z.id], a.hvac_thermal_w,
                                         a.airflow_m3_s, temps))
        tn = pred.predict(pd.DataFrame(rows, columns=list(FEATURE_COLUMNS)))
        e = {}
        for z, t_next in zip(sc.zones, tn, strict=True):
            s, a = prev.zones[z.id], ref.applied[t - 1][z.id]
            _, co2 = air.next_air(z, float(t_next), s.rh_pct, s.co2_ppm, occ[z.id], a.airflow_m3_s,
                                  w, DT_S)
            e[f"{z.id}.temperature_c"], e[f"{z.id}.co2_ppm"] = float(t_next), co2
        # healthy-array model from weather, never the run's own (possibly derated) output
        e[PV_SENSOR_ID] = pv_ac_power_w(w.pv_irradiance_w_m2, w.temperature_c, sc.pv.panel_count,
                                        sc.pv.inverter_efficiency)
        out.append(e)
    return out


def _mean_std(v: list[float]) -> tuple[float | None, float | None]:
    v = [x for x in v if x is not None]
    if not v:
        return None, None
    return float(np.mean(v)), float(np.std(v, ddof=1)) if len(v) > 1 else 0.0


class SimEngine:
    def __init__(self, forecast_mode: str = "persistence", fallback_to_physics: bool = False):
        self.forecast_mode, self.fallback = forecast_mode, fallback_to_physics

    def _sim(self, scenario, seed, controller, model_dir=None, forecast_mode=None,
             **kw) -> Simulation:
        return Simulation(scenario, seed, controller, model_dir,
                          forecast_mode=forecast_mode or self.forecast_mode,
                          fallback_to_physics=self.fallback, **kw)

    # ---- Engine ----
    def create_simulator(self, scenario: Scenario, seed: int, controller: str,
                         model_dir: Path | None = None) -> Simulator:
        return self._sim(scenario, seed, controller, model_dir)

    def simulate(self, scenario, controller, seed, out, model_dir=None,
                 forecast_mode=None) -> OperationResult:
        sim = self._sim(scenario, seed, controller, model_dir, forecast_mode)
        t0 = time.perf_counter()
        sim.run()
        rt = time.perf_counter() - t0
        arts = write_run(sim, Path(out), rt)
        return OperationResult(arts, {**sim.summary().model_dump(), "run_id": sim.run_id,
                                      "controller": controller, "seed": seed,
                                      "steps": scenario.steps, "runtime_s": rt,
                                      "forecast_mode": sim.forecast_mode,
                                      "fallback_ticks": sim.fallback_ticks})

    def dataset(self, scenarios, seeds, out) -> OperationResult:
        r = generate_dataset(scenarios, seeds, Path(out))
        m, sp = r["manifest"], r["split"]
        out = Path(out)
        return OperationResult(
            {n: str(out / n) for n in ("rows.csv", "pv_rows.csv", "manifest.json", "split.json")},
            {"n_rows": m["n_rows"], "n_pv_rows": m["n_pv_rows"], "data_hash": m["data_hash"],
             "split_hash": sp.split_hash, "synthetic": True,
             "groups": {k: len(v) for k, v in sp.assignment.items()}})

    def train(self, dataset_dir, models, out, seed=0) -> OperationResult:
        from energytwin.ml import SplitManifest, fit, fit_pv, load_dataset, save_model
        from energytwin.ml.models import MODEL_TYPES

        bad = [m for m in models if m not in MODEL_TYPES]
        if bad or not models:
            raise InvalidInputError(f"unknown model types {bad}", {"allowed": list(MODEL_TYPES)})
        dpath = Path(dataset_dir)
        if not (dpath / "split.json").exists():
            raise MissingArtifactError(f"no split.json in {dpath}")
        ds, split = load_dataset(dpath), SplitManifest.load(dpath / "split.json")
        out, arts, summ = Path(out), {}, {}
        for m in models:
            for kind, name, fn in (("temperature", m, fit), ("pv", f"pv_{m}", fit_pv)):
                if kind == "pv" and ds.pv is None:
                    continue
                t0 = time.perf_counter()
                model, meta = fn(ds, split, m, seed, **({"grid": True} if kind == "temperature" else {})) \
                    if kind == "temperature" else fn(ds, split, m, seed)
                save_model(out / name, model)
                arts[name] = str(out / name)
                summ[name] = {"model_id": meta.model_id, "validation": meta.metrics["validation"],
                              "n_train": meta.metrics["n_train"],
                              "train_seconds": time.perf_counter() - t0}
        return OperationResult(arts, {"models": summ, "split_hash": split.split_hash,
                                      "data_hash": ds.manifest["data_hash"], "seed": seed})

    def evaluate(self, models_dir, dataset_dir, out) -> OperationResult:
        """Held-out test split only; never trains."""
        from energytwin.ml import (
            SplitManifest,
            evaluate,
            evaluate_pv,
            load_dataset,
            load_model,
            split_frame,
        )

        mdir, dpath = Path(models_dir), Path(dataset_dir)
        ds, split = load_dataset(dpath), SplitManifest.load(dpath / "split.json")
        test = split_frame(ds.rows, split, "test")
        test_pv = split_frame(ds.pv, split, "test") if ds.pv is not None else None
        found = sorted(p.parent for p in mdir.glob("*/metadata.json"))
        if not found:
            raise MissingArtifactError(f"no models under {mdir}")
        result, phys = {}, PhysicsTemperaturePredictor()
        for p in found:
            model = load_model(p, dt_s=DT_S)
            if model.metadata.split_hash != split.split_hash:
                raise IncompatibleModelError(f"{p.name} was trained on a different split",
                                             {"model": model.metadata.split_hash,
                                              "dataset": split.split_hash})
            if model.metadata.target == "pv_ac_w":
                result[p.name] = evaluate_pv(model, test_pv)
            else:
                result[p.name] = evaluate(model, test, phys)
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        payload = {"split": "test", "n_test_rows": len(test), "split_hash": split.split_hash,
                   "synthetic": True, "note": "surrogate accuracy on simulator data only",
                   "results": result}
        arts = {"metrics.json": _dump(out / "metrics.json", payload)}
        summ = {}
        for k, r in result.items():
            if "model" in r:
                summ[k] = {"model": r["model"]["overall"], "persistence": r["persistence"]["overall"],
                           "physics": r["physics"]["overall"]}
            else:
                summ[k] = r
        return OperationResult(arts, {"n_test_rows": len(test), "models": summ})

    def compare(self, scenario, controllers, seeds, out, models_dir=None,
                forecast_mode=None) -> OperationResult:
        fm = forecast_mode or self.forecast_mode
        bad = [c for c in controllers if c not in CONTROLLER_IDS]
        if bad or not controllers or not seeds:
            raise InvalidInputError("need valid controllers and at least one seed",
                                    {"unknown": bad, "allowed": list(CONTROLLER_IDS)})
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        rows = []
        for seed in seeds:
            sc = vary_scenario(scenario, seed)  # identical member for every controller
            for c in controllers:
                sim = self._sim(sc, seed, c, models_dir, fm)
                t0 = time.perf_counter()
                sim.run()
                rt = time.perf_counter() - t0
                write_run(sim, out / c / f"seed-{seed}", rt)
                rows.append({"controller": c, "seed": seed, **sim.summary().model_dump(),
                             "runtime_s": rt, "fallback_ticks": sim.fallback_ticks,
                             "forecast_mode": fm})
        df = pd.DataFrame(rows)
        if "fixed" in controllers:
            base = df[df.controller == "fixed"].set_index("seed")
            for m in PAIRED:
                df[f"d_{m}_vs_fixed"] = [
                    None if pd.isna(r[m]) or pd.isna(base.loc[r["seed"], m]) else r[m] - base.loc[r["seed"], m]
                    for _, r in df.iterrows()]
        df.to_csv(out / "compare.csv", index=False, lineterminator="\n")
        stats = []
        for c in controllers:
            sub = df[df.controller == c]
            for m in [*SUMMARY_FIELDS, "runtime_s", *[x for x in df.columns if x.startswith("d_")]]:
                mean, std = _mean_std([None if pd.isna(x) else float(x) for x in sub[m]])
                stats.append({"controller": c, "metric": m, "mean": mean, "std": std,
                              "n": int(sub[m].notna().sum())})
        pd.DataFrame(stats).to_csv(out / "compare_stats.csv", index=False, lineterminator="\n")
        summ = {c: {s["metric"]: {"mean": s["mean"], "std": s["std"]} for s in stats
                    if s["controller"] == c and s["metric"] in (
                        "total_load_kwh", "hvac_kwh", "cost", "peak_kw", "comfort_fraction",
                        "comfort_violation_person_hours", "co2_violation_person_hours",
                        "runtime_s", "d_total_load_kwh_vs_fixed",
                        "d_comfort_violation_person_hours_vs_fixed")} for c in controllers}
        _dump(out / "compare_summary.json", {"seeds": list(seeds), "forecast_mode": fm,
                                              "scenario": scenario.id, "stats": summ})
        return OperationResult({"compare.csv": str(out / "compare.csv"),
                                "compare_stats.csv": str(out / "compare_stats.csv"),
                                "compare_summary.json": str(out / "compare_summary.json")},
                               {"scenario": scenario.id, "seeds": list(seeds),
                                "forecast_mode": fm, "stats": summ,
                                "fallback_ticks": {c: int(df[df.controller == c].fallback_ticks.sum())
                                                   for c in controllers}})

    def faults(self, scenario, seed, out, seeds=None) -> OperationResult:
        """Fixed-thermostat run with the scenario's faults, evaluated on `seeds` (default [seed]).
        Detectors are fit on healthy runs (faults stripped) of seeds disjoint from the evaluation
        seeds; hyperparameters are chosen on a separate healthy validation run (ADR-021).
        Expected values = digital-twin prediction driven by the evaluated run's own actions.
        Detection never changes actions (P0), so each fault trace is also run without detectors
        and compared."""
        seeds = list(seeds) if seeds else [seed]
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        healthy_sc = scenario.model_copy(update={"faults": ()})
        cols = [f"{z}.{c}" for z in scenario.zone_ids for c in ("temperature_c", "co2_ppm")] + [PV_SENSOR_ID]

        def frame(sim: Simulation) -> pd.DataFrame:
            exp = _expected_from_reference(sim)
            return pd.DataFrame([{c: r[c] for c in cols} for r in
                                 (residuals(o, {c: exp[i][c] for c in cols})
                                  for i, o in enumerate(sim.observations))])

        def healthy(s: int) -> Simulation:
            sim = self._sim(healthy_sc, s, "fixed")
            sim.run()
            return sim

        used = set(seeds)
        free = (s for s in range(10_000, 10_100) if s not in used)
        fit_seeds, val_seed = [next(free) for _ in range(3)], next(free)
        fit_df = pd.concat([frame(healthy(s)) for s in fit_seeds], ignore_index=True)
        val_sim = healthy(val_seed)
        val_df, val_exp = frame(val_sim), _expected_from_reference(val_sim)

        def val_false_alarm_rate(det) -> float:
            det.fit(fit_df)
            return len({a.tick for o in val_sim.observations for a in det.detect(o, val_exp[o.tick])}
                       ) / len(val_sim.observations)

        # most sensitive setting whose validation false-alarm rate (ticks) is <= 2 %; else most conservative
        target, tuned = 0.02, {}
        for name, grid, make in (
                ("residual_threshold", (95.0, 97.5, 99.0, 99.5, 99.9), ResidualThresholdDetector),
                ("isolation_forest", (0.05, 0.02, 0.01, 0.005, 0.001),
                 lambda v: IsolationForestDetector(v, 0))):
            rates = {v: val_false_alarm_rate(make(v)) for v in grid}
            ok = [v for v in grid if rates[v] <= target]
            tuned[name] = {"grid": {str(v): r for v, r in rates.items()},
                           "chosen": ok[0] if ok else grid[-1], "make": make}
        windows = [(f.start_tick, f.start_tick + f.duration_ticks) for f in scenario.faults]
        n = scenario.steps + 1
        report = {"faults": [f.model_dump() for f in scenario.faults], "synthetic": True,
                  "sensor_noise": dict(DEFAULT_NOISE), "twin": "perfect model (ADR-021)",
                  "eval_seeds": seeds, "fit_seeds": fit_seeds, "validation_seed": val_seed,
                  "healthy_residual_rows": len(fit_df), "validation_rows": len(val_df),
                  "tuning": {k: {x: v[x] for x in ("grid", "chosen")} for k, v in tuned.items()},
                  "detectors": {}, "per_seed": {}, "impact_of_faults_vs_healthy": {}}
        arts, pooled = {}, {k: [] for k in tuned}
        for i, sd in enumerate(seeds):
            ref = healthy(sd)
            plain = self._sim(scenario, sd, "fixed")
            plain.run()
            expected = _expected_from_reference(plain)
            tag = f"seed-{sd}"
            write_run(plain, out / tag / "faulty_no_detection")
            arts[f"{tag}/faulty_no_detection"] = str(out / tag / "faulty_no_detection")
            report["impact_of_faults_vs_healthy"][tag] = {
                k: v - getattr(ref.summary(), k) if isinstance(v, float) else None
                for k, v in plain.summary().model_dump().items()}
            for name, t in tuned.items():
                det = t["make"](t["chosen"])
                det.fit(fit_df)
                sim = self._sim(scenario, sd, "fixed", detector=det, expected=expected)
                sim.run()
                write_run(sim, out / tag / name)
                arts[f"{tag}/{name}"] = str(out / tag / name)
                ticks = sorted({a.tick for a in sim.alerts})
                # an event counts as detected only by an alert on its own sensor (D11)
                own = [sorted({a.tick for a in sim.alerts if a.sensor_id == f.sensor_id})
                       for f in scenario.faults]
                m = detection_metrics(ticks, windows, n, own)
                m["alert_ticks"], m["alerts_total"] = ticks, len(sim.alerts)
                m["same_trace_as_no_detection"] = sim.summary() == plain.summary() and \
                    [d.actions for d in sim.decisions] == [d.actions for d in plain.decisions]
                report["per_seed"].setdefault(tag, {})[name] = m
                pooled[name].append((i, ticks, m["same_trace_as_no_detection"], own))
                if name == "residual_threshold" and i == 0:
                    report["thresholds"] = det.thresholds
        for name, rows in pooled.items():
            m = detection_metrics([i * n + t for i, ticks, _, _ in rows for t in ticks],
                                  [(i * n + a, i * n + b) for i, _, _, _ in rows for a, b in windows],
                                  len(rows) * n,
                                  [[i * n + t for t in w] for i, _, _, own in rows for w in own])
            m["same_trace_as_no_detection"] = all(r[2] for r in rows)
            report["detectors"][name] = m  # pooled over eval seeds (ticks concatenated)
        arts["faults.json"] = _dump(out / "faults.json", report)
        return OperationResult(arts, {
            "faults": len(scenario.faults), "eval_seeds": seeds,
            "tuning": {k: v["chosen"] for k, v in report["tuning"].items()},
            "detectors": {k: {x: v[x] for x in ("precision", "recall", "f1", "event_recall",
                                                "false_alarms", "mean_delay_ticks",
                                                "same_trace_as_no_detection")}
                          for k, v in report["detectors"].items()}})

    def check(self, run_dir) -> OperationResult:
        ok, violations = check_run(Path(run_dir))
        return OperationResult({}, {"ok": ok, "violations": violations})

    def list_models(self, models_root) -> list[ModelMetadata]:
        root = Path(models_root)
        if not root.is_dir():
            return []
        paths = sorted({*root.glob("*/metadata.json"), *root.glob("*/*/metadata.json")})
        return [ModelMetadata.model_validate_json(p.read_text(encoding="utf-8")) for p in paths]
