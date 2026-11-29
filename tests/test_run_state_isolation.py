"""The suite records its workflow runs in a temporary root, never the live store.

`server.py` moves the process to `$HOME` at import, and nodus-lang's default
store is CWD-relative, so without `tests/conftest.py` every goal a test ran was
written to `~/.nodus/`, the store the real server uses. These tests pin the
isolation from both ends: where the runs go, and that the live store gains none.
"""
import json
import os
import sqlite3
from pathlib import Path

from nodus.runtime.embedding import NodusRuntime

from nodus_mcp_server import runner
from nodus_mcp_server import server  # noqa: F401  (imported for its chdir to $HOME)

from . import conftest

LIVE = Path(os.path.expanduser("~")) / ".nodus"


def _live_run_count() -> int:
    """Runs in the owner's live store, JSON and SQLite. Read-only; 0 on CI."""
    count = 0
    runs = LIVE / "workflow_framework" / "runs"
    if runs.is_dir():
        count += sum(1 for p in runs.iterdir() if p.suffix == ".json")
    db = LIVE / "workflow_framework.sqlite3"
    if db.is_file():
        conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            count += conn.execute("SELECT count(*) FROM workflow_runs").fetchone()[0]
        except sqlite3.Error:
            pass
        finally:
            conn.close()
    return count


def _isolated_run_count() -> int:
    root = Path(conftest.RUN_STATE_ROOT)
    count = 0
    runs = root / "workflow_framework" / "runs"
    if runs.is_dir():
        count += sum(1 for p in runs.iterdir() if p.suffix == ".json")
    db = root / "workflow_framework.sqlite3"
    if db.is_file():
        conn = sqlite3.connect(str(db))
        try:
            count += conn.execute("SELECT count(*) FROM workflow_runs").fetchone()[0]
        finally:
            conn.close()
    return count


def test_run_state_points_at_the_suites_own_root():
    root = os.environ["NODUS_RUN_STATE_ROOT"]
    assert root == conftest.RUN_STATE_ROOT
    assert not Path(root).resolve().is_relative_to(LIVE.resolve()), root
    for name in conftest._STORE_OVERRIDES:
        assert name not in os.environ, name


def test_a_goal_run_lands_in_the_suites_root_not_the_live_store():
    live_before = _live_run_count()
    isolated_before = _isolated_run_count()
    rt = NodusRuntime(timeout_ms=None, max_steps=None, allowed_paths=[])
    result = runner.run_goal(rt, "summarize", {"text": "hi"})
    assert result["ok"] is True, json.dumps(result)[:400]
    assert _isolated_run_count() > isolated_before, "the run was not recorded in the suite's root"
    assert _live_run_count() == live_before, "the suite wrote a run into the owner's live store"
