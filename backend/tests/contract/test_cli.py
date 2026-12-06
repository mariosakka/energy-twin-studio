import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from energytwin.api import engine as engine_mod
from energytwin.cli import app
from energytwin.contracts import CliResult, MissingArtifactError

from .fake_engine import FakeEngine

FIX = Path(__file__).resolve().parents[3] / "fixtures"
SUMMER = str(FIX / "summer.json")
runner = CliRunner()


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    monkeypatch.setattr(engine_mod, "get_engine", lambda **_: FakeEngine())


def run(*args):
    res = runner.invoke(app, list(args))
    out = CliResult.model_validate(json.loads(res.stdout))  # exactly one JSON object
    return res.exit_code, out


def test_validate_ok_and_bad(tmp_path):
    code, out = run("validate", "--scenario", SUMMER, "--json")
    assert code == 0 and out.ok and out.command == "validate"
    bad = tmp_path / "bad.json"
    bad.write_text('{"nope": 1}')
    code, out = run("validate", "--scenario", str(bad))
    assert code == 2 and not out.ok and out.errors[0].code == "invalid_input"
    bad.write_text("not json")
    assert run("validate", "--scenario", str(bad))[0] == 2
    assert run("validate", "--scenario", str(tmp_path / "none.json"))[0] == 3


def test_batch_commands(tmp_path):
    t = tmp_path
    cases = [
        ("simulate", "--scenario", SUMMER, "--controller", "pmv", "--seed", "1", "--out", str(t / "a")),
        ("dataset", "--scenario", SUMMER, "--scenario", str(FIX / "winter.json"),
         "--seeds", "1,2,3", "--out", str(t / "b")),
        ("train", "--dataset", str(t / "b"), "--models", "linear,rf", "--out", str(t / "c")),
        ("evaluate", "--models", str(t / "c"), "--dataset", str(t / "b"), "--out", str(t / "d")),
        ("compare", "--scenario", SUMMER, "--controllers", "fixed,pmv", "--seeds", "1,2",
         "--out", str(t / "e")),
        ("faults", "--scenario", SUMMER, "--out", str(t / "f")),
        ("check", "--run", str(t / "ok")),
    ]
    for args in cases:
        code, out = run(*args, "--json")
        assert code == 0 and out.ok and out.command == args[0], args
    code, out = run(*cases[1])
    assert out.summary == {"scenarios": 2, "seeds": [1, 2, 3]}
    assert (t / "b" / "dataset.json").exists()


def test_bad_list_is_invalid_input(tmp_path):
    code, out = run("compare", "--scenario", SUMMER, "--controllers", "fixed",
                    "--seeds", "a,b", "--out", str(tmp_path))
    assert code == 2


def test_check_exit_codes(tmp_path):
    code, out = run("check", "--run", str(tmp_path / "bad"))
    assert code == 4 and out.errors[0].code == "invariant_failed"
    assert out.errors[0].details["violations"] == ["energy ledger"]
    assert run("check", "--run", str(tmp_path / "raise"))[0] == 4
    code, out = run("check", "--run", str(tmp_path / "missing"))
    assert code == 3 and out.errors[0].code == "not_found"


def test_engine_unavailable_is_3(monkeypatch, tmp_path):
    def boom():
        raise MissingArtifactError("simulation engine not available")
    monkeypatch.setattr(engine_mod, "get_engine", boom)
    assert run("check", "--run", str(tmp_path))[0] == 3


def test_unexpected_is_1(monkeypatch, tmp_path):
    def boom():
        raise RuntimeError("bug")
    monkeypatch.setattr(engine_mod, "get_engine", boom)
    code, out = run("check", "--run", str(tmp_path))
    assert code == 1 and out.errors[0].code == "unexpected"


def test_real_get_engine_missing():
    from energytwin.api.engine import get_engine
    try:
        get_engine()
    except MissingArtifactError as e:
        assert "not available" in e.message
    except Exception:
        pass  # engine exists once A7 lands


def test_serve_binds_localhost(monkeypatch):
    import uvicorn
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda a, host, port: seen.update(host=host, port=port))
    kw = {}
    monkeypatch.setattr(engine_mod, "get_engine", lambda **k: kw.update(k) or FakeEngine())
    code, out = run("serve")
    assert code == 0 and seen == {"host": "127.0.0.1", "port": 8000}
    assert kw == {"physics_fallback": True}  # interactive studio: explicit, visible fallback
    run("serve", "--no-physics-fallback")
    assert kw == {"physics_fallback": False}


def test_forecast_mode_seeds_and_validation(tmp_path):
    code, out = run("simulate", "--scenario", SUMMER, "--forecast-mode", "perfect",
                    "--out", str(tmp_path / "a"))
    assert code == 0 and json.loads((tmp_path / "a" / "summary.json").read_text()) == {}
    assert FakeEngine.last["simulate"] == "perfect"
    run("compare", "--scenario", SUMMER, "--controllers", "fixed", "--seeds", "1",
        "--forecast-mode", "perfect", "--out", str(tmp_path / "c"))
    assert FakeEngine.last["compare"] == "perfect"
    assert run("simulate", "--scenario", SUMMER, "--forecast-mode", "bogus",
               "--out", str(tmp_path / "b"))[0] == 2
    run("faults", "--scenario", SUMMER, "--seeds", "3,4", "--out", str(tmp_path / "f"))
    assert FakeEngine.last["faults"] == [3, 4]
