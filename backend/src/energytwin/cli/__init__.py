"""EnergyTwin CLI. Every command prints exactly one CliResult JSON object on stdout.

Exit codes: 0 ok, 2 invalid input, 3 missing/incompatible artifact, 4 failed invariant
(`check` summary with "ok": false, or InvariantError), 1 unexpected. `--json` is accepted for
spec compatibility; JSON is always printed. Logs go to stderr.
"""
from __future__ import annotations

import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Optional

import typer

from energytwin.api import engine as engine_mod
from energytwin.api.errors import to_error
from energytwin.contracts import CliResult, InvalidInputError, OperationResult, load_scenario

# package path -> repo root (editable install): backend/src/energytwin/cli/ -> ../../../../frontend/dist
DEFAULT_DIST = Path(__file__).resolve().parents[4] / "frontend" / "dist"

app = typer.Typer(help="EnergyTwin Studio CLI", add_completion=False)

JsonFlag = typer.Option(False, "--json", help="Accepted; JSON is always printed.")


def _ints(text: str) -> list[int]:
    try:
        return [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ValueError(f"expected comma-separated integers, got {text!r}") from None


def _names(text: str) -> list[str]:
    return [x.strip() for x in text.split(",") if x.strip()]


def _forecast(mode: str) -> str:
    if mode not in ("persistence", "perfect"):
        raise InvalidInputError(f"forecast mode must be persistence|perfect, got {mode!r}")
    return mode


def _emit(command: str, fn: Callable[[], OperationResult]) -> None:
    try:
        res = fn()
        errors, code = [], 0
        if res.summary.get("ok") is False:  # failed invariant reported by engine.check
            err = {"code": "invariant_failed", "message": "invariant check failed",
                   "details": {"violations": res.summary.get("violations", [])}}
            errors, code = [err], 4
        out = CliResult(ok=code == 0, command=command, artifacts=res.artifacts,
                        summary=res.summary, errors=errors)
    except Exception as exc:  # noqa: BLE001 - boundary: map everything to the contract
        err, code, _ = to_error(exc)
        if code == 1:
            print(traceback.format_exc(), file=sys.stderr)
        out = CliResult(ok=False, command=command, errors=[err])
    typer.echo(out.model_dump_json())
    raise typer.Exit(code)


@app.command()
def validate(scenario: Path = typer.Option(..., "--scenario"), json_: bool = JsonFlag) -> None:
    """Validate a scenario file (no engine needed)."""
    def run() -> OperationResult:
        s = load_scenario(scenario)
        return OperationResult({"scenario": str(scenario)},
                               {"zones": len(s.zones), "steps": s.steps})
    _emit("validate", run)


@app.command()
def simulate(scenario: Path = typer.Option(..., "--scenario"),
             controller: str = typer.Option("fixed", "--controller"),
             seed: int = typer.Option(42, "--seed"), out: Path = typer.Option(..., "--out"),
             models: Path | None = typer.Option(None, "--models"),
             forecast_mode: str = typer.Option("persistence", "--forecast-mode",
                                               help="persistence|perfect"),
             json_: bool = JsonFlag) -> None:
    """Run one scenario and write run artifacts."""
    _emit("simulate", lambda: engine_mod.get_engine().simulate(
        load_scenario(scenario), controller, seed, out, models, _forecast(forecast_mode)))


@app.command()
def dataset(scenario: list[Path] = typer.Option(..., "--scenario"),
            seeds: str = typer.Option(..., "--seeds"), out: Path = typer.Option(..., "--out"),
            json_: bool = JsonFlag) -> None:
    """Generate a training dataset from scenarios and seeds."""
    _emit("dataset", lambda: engine_mod.get_engine().dataset(
        [load_scenario(p) for p in scenario], _ints(seeds), out))


@app.command()
def train(dataset: Path = typer.Option(..., "--dataset"),
          models: str = typer.Option(..., "--models"), out: Path = typer.Option(..., "--out"),
          seed: int = typer.Option(0, "--seed"), json_: bool = JsonFlag) -> None:
    """Train temperature models."""
    _emit("train", lambda: engine_mod.get_engine().train(dataset, _names(models), out, seed))


@app.command()
def evaluate(models: Path = typer.Option(..., "--models"),
             dataset: Path = typer.Option(..., "--dataset"),
             out: Path = typer.Option(..., "--out"), json_: bool = JsonFlag) -> None:
    """Evaluate trained models on a dataset."""
    _emit("evaluate", lambda: engine_mod.get_engine().evaluate(models, dataset, out))


@app.command()
def compare(scenario: Path = typer.Option(..., "--scenario"),
            controllers: str = typer.Option(..., "--controllers"),
            seeds: str = typer.Option(..., "--seeds"), out: Path = typer.Option(..., "--out"),
            models: Path | None = typer.Option(None, "--models"),
            forecast_mode: str = typer.Option("persistence", "--forecast-mode",
                                              help="persistence|perfect"),
            json_: bool = JsonFlag) -> None:
    """Compare controllers over seeds."""
    _emit("compare", lambda: engine_mod.get_engine().compare(
        load_scenario(scenario), _names(controllers), _ints(seeds), out, models,
        _forecast(forecast_mode)))


@app.command()
def faults(scenario: Path = typer.Option(..., "--scenario"),
           seed: int = typer.Option(42, "--seed"), out: Path = typer.Option(..., "--out"),
           seeds: str | None = typer.Option(None, "--seeds", help="evaluation seeds, e.g. 42,43,44"),
           json_: bool = JsonFlag) -> None:
    """Run the fault-detection experiment."""
    _emit("faults", lambda: engine_mod.get_engine().faults(
        load_scenario(scenario), seed, out, _ints(seeds) if seeds else None))


@app.command()
def check(run: Path = typer.Option(..., "--run"), json_: bool = JsonFlag) -> None:
    """Check run artifacts; exit 4 when invariants fail."""
    _emit("check", lambda: engine_mod.get_engine().check(run))


@app.command()
def serve(host: str = typer.Option("127.0.0.1", "--host"),
          port: int = typer.Option(8000, "--port"),
          runs_root: Path = typer.Option(Path("runs"), "--runs-root"),
          static_dir: Path | None = typer.Option(None, "--static-dir",
                                                 help="built frontend (default frontend/dist)"),
          physics_fallback: bool = typer.Option(
              True, "--physics-fallback/--no-physics-fallback",
              help="ML controllers fall back to the physics predictor (shown as the decision's "
                   "fallback) instead of failing the run when a model is out of domain")) -> None:
    """Serve the API and, if built, the frontend at / (localhost by default)."""
    def run() -> OperationResult:
        import uvicorn

        from energytwin.api import create_app
        application = create_app(engine_mod.get_engine(physics_fallback=physics_fallback), runs_root,
                                 static_dir=static_dir or DEFAULT_DIST)
        summary: dict = {"host": host, "port": port, "url": f"http://{host}:{port}/"}
        if not getattr(application.state, "static_dir", None):
            summary["hint"] = "frontend not built: run `npm --prefix frontend run build`"
        print(CliResult(ok=True, command="serve", summary=summary).model_dump_json(), flush=True)
        uvicorn.run(application, host=host, port=port)
        return OperationResult({}, {})
    try:
        run()
    except Exception as exc:  # noqa: BLE001
        err, code, _ = to_error(exc)
        typer.echo(CliResult(ok=False, command="serve", errors=[err]).model_dump_json())
        raise typer.Exit(code) from exc
