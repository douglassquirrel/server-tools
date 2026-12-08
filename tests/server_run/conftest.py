"""server-run's tests: the given suite it was written against, and this project's own.

The given suite (test_server_run.py, test_mending.py) starts the program as a process for every test and waits on
real pipes and signals, so it takes about a minute: it is marked slow, and `pytest -m "not slow"` leaves it out.
"""
import os

import pytest

GIVEN = {"test_server_run.py", "test_mending.py"}


def pytest_collection_modifyitems(items):
    for item in items:
        if os.path.basename(str(item.fspath)) in GIVEN:
            item.add_marker(pytest.mark.slow)
