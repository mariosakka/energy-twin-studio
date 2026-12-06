"""FastAPI app: localhost, single process, bounded in-memory run registry."""
from __future__ import annotations

import json
import re
import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from energytwin.contracts import (
    ApiError,
    EnergyTwinError,
    Engine,
    Fault,
    InvalidInputError,
    MissingArtifactError,
    Scenario,
    Simulator,
    StaleTickError,
)

from .errors import to_error

MODEL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateRun(_Body):
    scenario: dict[str, Any]  # validated in the handler so semantic errors give 400, not 422
    seed: int
    controller: str
    model_dir_id: str | None = None


class StepBody(_Body):
    expected_tick: int = Field(ge=0)
    steps: int = Field(ge=1, le=96)


class ResetBody(_Body):
    expected_tick: int = Field(ge=0)


class FaultBody(_Body):
    expected_tick: int = Field(ge=0)
    fault: Fault


def _json(status: int, err: ApiError) -> JSONResponse:
    return JSONResponse(status_code=status, content=err.model_dump())


def create_app(engine: Engine, runs_root: Path, max_runs: int = 16,
               max_history: int = 35040, static_dir: Path | None = None) -> FastAPI:
    """Registry policy: when full, the oldest run is evicted (documented, never an error)."""
    app = FastAPI(title="EnergyTwin Studio")
    runs: OrderedDict[str, Simulator] = OrderedDict()
    lock = threading.Lock()
    models_root = Path(runs_root) / "models"

    @app.exception_handler(RequestValidationError)
    async def _malformed(_: Request, exc: RequestValidationError) -> JSONResponse:
        errs = [{"loc": list(e["loc"]), "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return _json(422, ApiError(code="malformed_body", message="malformed request body",
                                   details={"errors": errs}))

    async def _mapped(_: Request, exc: Exception) -> JSONResponse:
        err, _, status = to_error(exc)
        return _json(status, err)

    # specific types (not Exception) so unexpected bugs still surface as server errors
    for kind in (EnergyTwinError, ValueError):
        app.add_exception_handler(kind, _mapped)

    def get_run(run_id: str) -> Simulator:
        if run_id not in runs:
            raise MissingArtifactError(f"unknown run {run_id}")
        return runs[run_id]

    def check_tick(sim: Simulator, expected: int) -> None:
        if sim.tick != expected:
            raise StaleTickError("stale expected_tick", {"expected_tick": expected,
                                                         "current_tick": sim.tick})

    def model_dir(model_id: str | None) -> Path | None:
        if model_id is None:
            return None
        if not MODEL_ID.fullmatch(model_id):
            raise MissingArtifactError(f"unknown model {model_id}")
        path = models_root / model_id
        if path.is_dir():
            return path
        # GET /v1/models lists metadata ids ("rf-<hash>-s0"); resolve one to the set directory
        # that holds <controller>/metadata.json, as the engine expects.
        for meta in sorted({*models_root.glob("*/metadata.json"), *models_root.glob("*/*/metadata.json")}):
            try:
                found = json.loads(meta.read_text(encoding="utf-8")).get("model_id") == model_id
            except (OSError, ValueError):
                continue
            if found:
                return meta.parent.parent
        raise MissingArtifactError(f"unknown model {model_id}")

    def snap(s: Any) -> dict:
        return s.model_dump(mode="json")

    @app.post("/v1/runs", status_code=201)
    def create_run(body: CreateRun) -> dict:
        scenario = Scenario.model_validate(body.scenario)
        if scenario.steps > max_history:
            raise InvalidInputError("scenario exceeds max_history",
                                    {"steps": scenario.steps, "max_history": max_history})
        if body.controller in ("linear", "rf", "mlp") and body.model_dir_id is None:
            # the engine's physics fallback covers out-of-domain inputs, never a missing model
            raise MissingArtifactError(f"controller {body.controller} needs a models directory")
        mdir = model_dir(body.model_dir_id)
        with lock:
            sim = engine.create_simulator(scenario, body.seed, body.controller, mdir)
            runs[sim.run_id] = sim
            while len(runs) > max_runs:
                runs.popitem(last=False)
            return snap(sim.history()[-1])

    @app.get("/v1/runs/{run_id}")
    def latest(run_id: str) -> dict:
        with lock:
            return snap(get_run(run_id).history()[-1])

    @app.post("/v1/runs/{run_id}/step")
    def step(run_id: str, body: StepBody) -> dict:
        with lock:
            sim = get_run(run_id)
            check_tick(sim, body.expected_tick)
            for _ in range(body.steps):
                s = sim.step()
            return snap(s)

    @app.post("/v1/runs/{run_id}/reset")
    def reset(run_id: str, body: ResetBody) -> dict:
        with lock:
            sim = get_run(run_id)
            check_tick(sim, body.expected_tick)
            return snap(sim.reset())

    @app.get("/v1/runs/{run_id}/history")
    def history(run_id: str) -> dict:
        with lock:
            return {"snapshots": [snap(s) for s in get_run(run_id).history()]}

    @app.get("/v1/runs/{run_id}/summary")
    def summary(run_id: str) -> dict:
        with lock:
            return get_run(run_id).summary().model_dump(mode="json")

    @app.get("/v1/models")
    def models() -> list[dict]:
        return [m.model_dump(mode="json") for m in engine.list_models(models_root)]

    @app.post("/v1/runs/{run_id}/faults")
    def fault(run_id: str, body: FaultBody) -> dict:
        with lock:
            sim = get_run(run_id)
            check_tick(sim, body.expected_tick)
            return snap(sim.inject_fault(body.fault))

    @app.delete("/v1/runs/{run_id}", status_code=204)
    def delete(run_id: str) -> Response:
        with lock:
            get_run(run_id)
            del runs[run_id]
        return Response(status_code=204)

    # Built frontend at / with SPA fallback; registered last so /v1 routes win. Only files under
    # static_dir are served (resolved path must stay inside it).
    root = Path(static_dir).resolve() if static_dir else None
    if root and (root / "index.html").is_file():
        app.state.static_dir = root

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            if path.startswith("v1/"):
                raise MissingArtifactError(f"unknown route /{path}")
            f = (root / path).resolve()
            return FileResponse(f if f.is_file() and f.is_relative_to(root) else root / "index.html")

    return app
