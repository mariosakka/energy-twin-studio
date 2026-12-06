"""Deterministic fake Engine/Simulator for CLI and API tests."""
from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

from energytwin.contracts import (
    Fault,
    InvalidInputError,
    ModelMetadata,
    OperationResult,
    RunSummary,
    Scenario,
    Snapshot,
    validate_fault,
)

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "snapshot.json"
_COUNTER = iter(range(1, 10**9))


class FakeSimulator:
    def __init__(self, scenario: Scenario, seed: int, controller: str) -> None:
        self.run_id = f"fake{next(_COUNTER):04d}"
        self.scenario, self.seed, self.controller = scenario, seed, controller
        self.tick = 0
        self.faults: list[Fault] = []
        self._hist = [self._snap()]

    def _snap(self) -> Snapshot:
        d = json.loads(FIXTURE.read_text(encoding="utf-8"))
        d.update(run_id=self.run_id, tick=self.tick)
        d["decision"]["controller"] = self.controller
        return Snapshot.model_validate(d)

    def reset(self) -> Snapshot:
        self.tick, self.faults = 0, []
        self._hist = [self._snap()]
        return self._hist[0]

    def step(self) -> Snapshot:
        if self.tick >= self.scenario.steps:
            raise InvalidInputError("run finished")
        self.tick += 1
        self._hist.append(self._snap())
        return self._hist[-1]

    def run(self, n_steps: int | None = None):
        raise NotImplementedError

    def history(self) -> list[Snapshot]:
        return list(self._hist)

    def summary(self) -> RunSummary:
        return RunSummary(total_load_kwh=1.0, hvac_kwh=0.5, pv_kwh=0.0, import_kwh=1.0,
                          export_kwh=0.0, cost=0.1, peak_kw=1.0,
                          comfort_violation_person_hours=0.0, occupied_person_hours=0.0,
                          comfort_fraction=None, co2_violation_person_hours=0.0,
                          invalid_comfort_person_hours=0.0, worst_profile_violation_hours=0.0)

    def inject_fault(self, fault: Fault) -> Snapshot:
        try:
            validate_fault(fault, self.scenario)
        except ValueError as exc:
            raise InvalidInputError(str(exc)) from exc
        self.faults.append(fault)
        return self._hist[-1]


class FakeEngine:
    """check() reports violations when the run dir name contains 'bad'."""
    last: dict = {}  # last forecast_mode / seeds received per command (CLI plumbing tests)

    def __init__(self, models: list[ModelMetadata] | None = None) -> None:
        self.models = models or []
        self.models_roots: list[Path] = []
        self.model_dirs: list[Path | None] = []

    def create_simulator(self, scenario, seed, controller, model_dir=None):
        self.model_dirs.append(model_dir)
        return FakeSimulator(scenario, seed, controller)

    def _write(self, out: Path, name: str, summary: dict) -> OperationResult:
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_text("{}", encoding="utf-8")
        return OperationResult({name: str(out / name)}, summary)

    def simulate(self, scenario, controller, seed, out, model_dir=None,
                 forecast_mode="persistence"):
        FakeEngine.last["simulate"] = forecast_mode
        return self._write(out, "summary.json", {"controller": controller, "seed": seed,
                                                 "forecast_mode": forecast_mode})

    def dataset(self, scenarios: Sequence[Scenario], seeds, out):
        return self._write(out, "dataset.json", {"scenarios": len(scenarios), "seeds": list(seeds)})

    def train(self, dataset_dir, models, out, seed=0):
        return self._write(out, "models.json", {"models": list(models), "seed": seed})

    def evaluate(self, models_dir, dataset_dir, out):
        return self._write(out, "eval.json", {})

    def compare(self, scenario, controllers, seeds, out, models_dir=None,
                forecast_mode="persistence"):
        FakeEngine.last["compare"] = forecast_mode
        return self._write(out, "compare.json", {"controllers": list(controllers),
                                                 "seeds": list(seeds),
                                                 "forecast_mode": forecast_mode})

    def faults(self, scenario, seed, out, seeds=None):
        FakeEngine.last["faults"] = list(seeds or [seed])
        return self._write(out, "faults.json", {"seed": seed, "seeds": list(seeds or [seed])})

    def check(self, run_dir):
        from energytwin.contracts import InvariantError, MissingArtifactError
        run_dir = Path(run_dir)
        if "missing" in run_dir.name:
            raise MissingArtifactError(f"no run at {run_dir}")
        if "raise" in run_dir.name:
            raise InvariantError("ledger mismatch")
        if "bad" in run_dir.name:
            return OperationResult({}, {"ok": False, "violations": ["energy ledger"]})
        return OperationResult({}, {"ok": True, "violations": []})

    def list_models(self, models_root):
        self.models_roots.append(Path(models_root))
        return self.models
