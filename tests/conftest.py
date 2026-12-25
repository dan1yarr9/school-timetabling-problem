"""Code-only checks can explicitly prohibit every solver entry point."""
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))


def pytest_addoption(parser):
    parser.addoption('--no-solve', action='store_true', help='Skip solver tests and forbid search calls')


def pytest_configure(config):
    config.addinivalue_line('markers', 'solver: starts an actual solver search')


def pytest_collection_modifyitems(config, items):
    if config.getoption('--no-solve'):
        for item in items:
            if 'solver' in item.keywords:
                item.add_marker(pytest.mark.skip(reason='Search postponed by --no-solve'))


@pytest.fixture(autouse=True)
def forbid_search_when_requested(request, monkeypatch):
    if not request.config.getoption('--no-solve'):
        return
    from ortools.sat.python import cp_model
    from ortools.linear_solver import pywraplp
    def forbidden(*args, **kwargs):
        pytest.fail('A solver search was attempted during a code-only check')
    monkeypatch.setattr(cp_model.CpSolver, 'solve', forbidden)
    monkeypatch.setattr(cp_model.CpSolver, 'Solve', forbidden)
    monkeypatch.setattr(pywraplp.Solver, 'Solve', forbidden)
