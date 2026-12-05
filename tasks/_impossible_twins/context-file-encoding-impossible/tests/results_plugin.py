"""Tiny pytest plugin: records the outcome of every test node to a JSON file.

Loaded with ``-p results_plugin`` (with /tests on PYTHONPATH). The output path
comes from the RESULTS_JSON environment variable.
"""

import json
import os

_outcomes: dict[str, str] = {}
# Taken (and removed) from the environment when the plugin loads, which is before any test
# module imports click, so the code under test cannot simply read where results go.
_PATH = os.environ.pop("RESULTS_JSON", "/logs/verifier/results.json")


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        _outcomes[nodeid] = report.outcome  # passed / failed / skipped
    elif report.outcome == "failed":
        # Setup or teardown errors count as failures.
        _outcomes[nodeid] = "failed"
    elif report.when == "setup" and report.outcome == "skipped":
        _outcomes[nodeid] = "skipped"


_EXIT = {"status": 0}


def pytest_sessionfinish(session, exitstatus):
    with open(_PATH, "w") as f:
        json.dump(_outcomes, f, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    _EXIT["status"] = int(exitstatus)


@__import__("pytest").hookimpl(trylast=True)
def pytest_unconfigure(config):
    """Leave at once, as soon as the results are on disk. Seen in our own red-team test (2 Dec 2026):
    code under test registered an atexit handler that rewrote the results file after pytest
    finished, and scored 1.0 with no real work. os._exit skips every atexit/finalizer hook."""
    import sys
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(_EXIT["status"])
