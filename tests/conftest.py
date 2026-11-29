"""Keep the suite's workflow run state out of the owner's live store.

`nodus_mcp_server.server` calls `os.chdir(os.path.expanduser("~"))` at import,
because Claude Desktop starts servers with CWD=system32. Three test modules
import it, so the rest of the session runs in `$HOME`, and nodus-lang's
default workflow store is CWD-relative: every goal and workflow the tests ran
was recorded in `~/.nodus/`, the store the real server uses. A run of the suite
on 2026-11-28 added 6 runs there.

`NODUS_RUN_STATE_ROOT` moves both halves of a run's state (records and graph
state) for the whole process, whatever the CWD. It is set here, at conftest
import, which pytest does before it imports any test module, so it is in place
before `server` is imported. The store overrides a developer's shell may carry
are dropped too, since they would move the records elsewhere again.
"""

import os
import shutil
import tempfile

_STORE_OVERRIDES = (
    "NODUS_WORKFLOW_STORE_ROOT",
    "NODUS_WORKFLOW_STORE_PATH",
    "NODUS_WORKFLOW_STORE_BACKEND",
)

for _name in _STORE_OVERRIDES:
    os.environ.pop(_name, None)

RUN_STATE_ROOT = tempfile.mkdtemp(prefix="nodus-mcp-server-tests-")
os.environ["NODUS_RUN_STATE_ROOT"] = RUN_STATE_ROOT


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(RUN_STATE_ROOT, ignore_errors=True)
