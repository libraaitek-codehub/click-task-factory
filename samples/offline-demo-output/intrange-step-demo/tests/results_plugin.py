"""Tiny pytest plugin: records the outcome of every test node to a JSON file.

Loaded with ``-p results_plugin`` (with /tests on PYTHONPATH). The output path
comes from the RESULTS_JSON environment variable.
"""

import json
import os

_outcomes: dict[str, str] = {}


def pytest_runtest_logreport(report):
    nodeid = report.nodeid
    if report.when == "call":
        _outcomes[nodeid] = report.outcome  # passed / failed / skipped
    elif report.outcome == "failed":
        # Setup or teardown errors count as failures.
        _outcomes[nodeid] = "failed"
    elif report.when == "setup" and report.outcome == "skipped":
        _outcomes[nodeid] = "skipped"


def pytest_sessionfinish(session, exitstatus):
    path = os.environ.get("RESULTS_JSON", "/logs/verifier/results.json")
    with open(path, "w") as f:
        json.dump(_outcomes, f, indent=1, sort_keys=True)
