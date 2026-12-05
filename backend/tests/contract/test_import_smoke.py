import importlib

import pytest


@pytest.mark.parametrize("mod", ["contracts", "physics", "occupants", "ml", "control", "faults",
                                 "sim", "cli", "api"])
def test_import(mod):
    importlib.import_module(f"energytwin.{mod}")
