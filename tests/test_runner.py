"""Tests for goal/workflow/exec runner against live nodus-lang."""
import pytest
from nodus.runtime.embedding import NodusRuntime
from nodus_mcp_server import runner


@pytest.fixture(scope="module")
def rt():
    return NodusRuntime(timeout_ms=None, max_steps=None, allowed_paths=[])


# ── exec_code ─────────────────────────────────────────────────────────────────

def test_exec_print_int(rt):
    result = runner.exec_code(rt, "print(1 + 1)")
    assert result["ok"] is True
    assert result["stdout"] == "2.0"  # Nodus numbers print as floats


def test_exec_print_string(rt):
    result = runner.exec_code(rt, 'print("hello")')
    assert result["ok"] is True
    assert result["stdout"] == "hello"


def test_exec_print_captured(rt):
    result = runner.exec_code(rt, 'print("hi")')
    assert result["ok"] is True
    assert result["stdout"] == "hi"


def test_exec_empty_code_succeeds(rt):
    # Empty program is valid Nodus — returns ok=True with no output
    result = runner.exec_code(rt, "")
    assert result["ok"] is True
    assert result["stdout"] == ""


def test_exec_let_binding(rt):
    result = runner.exec_code(rt, 'let x = 42\nprint(x)')
    assert result["ok"] is True
    assert result["stdout"] == "42.0"  # Nodus numbers print as floats


def test_exec_syntax_error(rt):
    result = runner.exec_code(rt, "let x = ")
    assert result["ok"] is False
    assert "error" in result


def test_exec_throw(rt):
    result = runner.exec_code(rt, 'throw "boom"')
    assert result["ok"] is False
    assert "boom" in result.get("error", "")


# ── run_goal ──────────────────────────────────────────────────────────────────

def test_run_goal_summarize_short(rt):
    result = runner.run_goal(rt, "summarize", {"text": "hi"})
    assert result["ok"] is True
    classify = result["steps"]["classify"]
    assert classify["size"] == "short"
    assert classify["chars"] == 2
    assert classify["empty"] is False


def test_run_goal_summarize_empty(rt):
    result = runner.run_goal(rt, "summarize", {"text": ""})
    assert result["ok"] is True
    classify = result["steps"]["classify"]
    assert classify["empty"] is True
    assert classify["chars"] == 0


def test_run_goal_summarize_long(rt):
    result = runner.run_goal(rt, "summarize", {"text": "x" * 2001})
    assert result["ok"] is True
    assert result["steps"]["classify"]["size"] == "long"


def test_run_goal_pipeline(rt):
    result = runner.run_goal(rt, "pipeline", {"items": [1, 2, 3], "label": "batch"})
    assert result["ok"] is True
    report = result["steps"]["report"]
    assert report["label"] == "batch"
    assert report["item_count"] == 3
    assert report["has_items"] is True
    assert report["status"] == "complete"


def test_run_goal_pipeline_empty_items(rt):
    result = runner.run_goal(rt, "pipeline", {"items": [], "label": "empty"})
    assert result["ok"] is True
    assert result["steps"]["report"]["has_items"] is False
    assert result["steps"]["report"]["item_count"] == 0


def test_run_goal_not_found(rt):
    result = runner.run_goal(rt, "nonexistent_goal_xyz", {})
    assert result["ok"] is False
    assert "not found" in result["error"].lower()


def test_run_goal_path_traversal_blocked(rt):
    result = runner.run_goal(rt, "../../../etc/passwd", {})
    assert result["ok"] is False


# ── run_workflow ───────────────────────────────────────────────────────────────

def test_run_workflow_research(rt):
    result = runner.run_workflow(rt, "research", {"topic": "LLM context windows"})
    assert result["ok"] is True
    plan = result["steps"]["plan"]
    assert plan["query"] == "LLM context windows"
    assert plan["strategy"] == "step-by-step"
    execute = result["steps"]["execute"]
    assert execute["topic"] == "LLM context windows"
    assert execute["status"] == "complete"


def test_run_workflow_not_found(rt):
    result = runner.run_workflow(rt, "nonexistent_workflow_xyz", {})
    assert result["ok"] is False
    assert "not found" in result["error"].lower()


def test_run_workflow_missing_param_is_refused(rt, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.run_workflow(rt, "research", {})
    assert result["ok"] is False
    assert "topic" in result["error"]


def test_run_workflow_unknown_param_is_refused(rt, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.run_workflow(rt, "research", {"topic": "x", "nope": 1})
    assert result["ok"] is False
    assert "nope" in result["error"]


# ── resume_workflow_tool ───────────────────────────────────────────────────────

@pytest.mark.parametrize("checkpoint", ["planned", "executed", None])
def test_resume_keeps_the_params_the_run_started_with(rt, tmp_path, monkeypatch, checkpoint):
    """Resume reloads the workflow in a fresh VM and has no params to pass.

    Through 0.1.14 `topic` was an injected global, so every resume of the
    built-in workflow failed with `Undefined variable: topic`.
    """
    monkeypatch.chdir(tmp_path)
    started = runner.run_workflow(rt, "research", {"topic": "LLM context windows"})
    assert started["ok"] is True

    resumed = runner.resume_workflow_tool(started["graph_id"], checkpoint)

    assert resumed["ok"] is True, resumed
    assert resumed["graph_id"] == started["graph_id"]
    assert resumed["steps"]["plan"]["query"] == "LLM context windows"
    assert resumed["steps"]["execute"]["topic"] == "LLM context windows"


def test_resume_unknown_graph_id(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.resume_workflow_tool("g_0000000000", None)
    assert result["ok"] is False
    assert "no saved state" in result["error"]


@pytest.mark.parametrize("graph_id", [
    "../../../outside",
    "..\\..\\..\\outside",
    "/etc/outside",
    "C:/outside",
    "g_abc/../../outside",
    "",
    "x" * 129,
])
def test_resume_refuses_a_graph_id_that_is_not_an_id(tmp_path, monkeypatch, graph_id):
    """The id comes from the client and nodus-lang builds a path from it."""
    cwd = tmp_path / "a" / "b" / "c"
    cwd.mkdir(parents=True)
    monkeypatch.chdir(cwd)
    (tmp_path / "outside.json").write_text('{"metadata": {"workflow_name": "research"}}')

    assert runner.resume_workflow_tool(graph_id, None) == {
        "ok": False,
        "error": "invalid graph_id",
    }


# ── A failed step's thrown message reaches the client (#18) ───────────────────

_BOOM = """\
workflow boom(x) {
    step ready {
        checkpoint "ready"
        return x
    }

    step check after ready {
        throw "x must be positive"
    }
}
"""


@pytest.fixture
def boom(tmp_path, monkeypatch):
    """A workflow whose second step always throws, alone in a workflows directory."""
    wf_dir = tmp_path / "workflows"
    wf_dir.mkdir()
    (wf_dir / "boom.nd").write_text(_BOOM, encoding="utf-8")
    monkeypatch.setattr(runner, "WORKFLOWS_DIR", str(wf_dir))
    monkeypatch.chdir(tmp_path)


# closes: #18
def test_failed_goal_step_returns_the_thrown_message(rt, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    result = runner.run_goal(rt, "summarize", {"text": None})
    assert result == {
        "ok": False,
        "error": "goal step(s) failed: measure: missing required param: text",
        "goal": "summarize",
    }


# closes: #18
def test_failed_workflow_step_returns_the_thrown_message(rt, boom):
    result = runner.run_workflow(rt, "boom", {"x": -1})
    assert result == {
        "ok": False,
        "error": "workflow step(s) failed: check: x must be positive",
        "workflow": "boom",
    }


# closes: #18
def test_failed_resume_returns_the_thrown_message(rt, boom):
    from nodus.orchestration.task_graph import list_graph_ids

    before = set(list_graph_ids())
    assert runner.run_workflow(rt, "boom", {"x": -1})["ok"] is False
    (graph_id,) = set(list_graph_ids()) - before
    result = runner.resume_workflow_tool(graph_id, "ready")
    assert result == {
        "ok": False,
        "error": "workflow step(s) failed on resume: check: x must be positive",
        "graph_id": graph_id,
    }


# closes: #18
def test_every_failure_response_is_built_in_one_place():
    """Each path used to build its own, and all three dropped the message."""
    import ast
    import inspect

    tree = ast.parse(inspect.getsource(runner))
    readers = {
        fn.name
        for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
        for node in ast.walk(fn)
        if isinstance(node, ast.Constant) and node.value == "failed"
    }
    assert readers == {"_is_failed_result", "_failure"}


# ── An error value is a failure, and an unfinished run says so (#25) ──────────

_CYCLE = """\
%s cycle {
    step a after b { return 1i }
    step b after a { return 2i }
}
"""

_WAITS = """\
%s waits {
    step first { return 1i }
    step hold after first { return workflow_wait("approved", "order-7") }
    step last after hold { return 2i }
}
"""


@pytest.fixture(params=["goal", "workflow"])
def run_added(request, rt, tmp_path, monkeypatch):
    """Run a definition added to the goals or the workflows directory."""
    kind = request.param
    monkeypatch.setattr(runner, "GOALS_DIR" if kind == "goal" else "WORKFLOWS_DIR", str(tmp_path))
    monkeypatch.chdir(tmp_path)

    def run(name, source):
        (tmp_path / f"{name}.nd").write_text(source % kind, encoding="utf-8")
        return kind, (runner.run_goal if kind == "goal" else runner.run_workflow)(rt, name, {})

    return run


# closes: #25
def test_an_error_value_is_a_failure_with_its_message(run_added):
    kind, result = run_added("cycle", _CYCLE)
    assert result["ok"] is False, result
    assert result[kind] == "cycle"
    assert "cycle detected" in result["error"]
    assert "steps" not in result


# closes: #25
def test_a_paused_run_says_it_is_waiting_and_for_what(run_added):
    _, result = run_added("waits", _WAITS)
    assert result["ok"] is True, result
    assert result["status"] == "waiting"
    assert result["wait"] == {"step": "hold", "event_type": "approved", "correlation_key": "order-7"}
    assert result["graph_id"]
    assert "last" not in result["steps"]


# closes: #25
def test_a_finished_run_has_no_status(rt, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert set(runner.run_workflow(rt, "research", {"topic": "x"})) == {"ok", "workflow", "steps", "graph_id"}


# closes: #25
@pytest.mark.parametrize("returned, expected", [
    ("error value", {"ok": False, "error": "workflow resume failed: it broke"}),
    ("waiting", {"ok": True, "status": "waiting", "wait": {"step": "s", "event_type": "e"}}),
    ("retry", {"ok": True, "status": "retry_scheduled", "retry": {"step": "s", "attempt": 1.0, "last_error": "no"}}),
])
def test_resume_reports_error_values_and_unfinished_runs(rt, tmp_path, monkeypatch, returned, expected):
    """nodus-lang's answer is replaced here: a retry is deferred only where a sweeper runs, and
    the shipped workflow neither waits nor returns an error value on resume."""
    from nodus.vm.types import Record
    from nodus.vm.vm import VM

    answers = {
        "error value": Record({"kind": "workflow_error", "message": "it broke"}, kind="error"),
        "waiting": {"status": "waiting", "steps": {}, "failed": [],
                    "wait": {"step": "s", "event_type": "e", "schema": object(), "deadline_ms": None}},
        "retry": {"status": "retry_scheduled", "steps": {}, "failed": [],
                  "retry": {"step": "s", "attempt": 1.0, "last_error": "no", "task_id": "t"}},
    }
    monkeypatch.chdir(tmp_path)
    started = runner.run_workflow(rt, "research", {"topic": "x"})
    monkeypatch.setattr(VM, "builtin_resume_workflow", lambda self, *a: answers[returned])

    result = runner.resume_workflow_tool(started["graph_id"], None)

    assert {k: v for k, v in result.items() if k not in ("graph_id", "steps")} == expected
    assert result["graph_id"] == started["graph_id"]


_APPROVAL = """\
workflow approval {
    step draft {
        checkpoint "drafted"
        return 1i
    }
    step hold after draft { return workflow_wait("approved", %s) }
    step ship after hold { return "shipped" }
}
"""


@pytest.fixture
def parked(rt, tmp_path, monkeypatch):
    """Start a run that parks on a wait with the given options; returns its first response."""
    monkeypatch.setattr(runner, "WORKFLOWS_DIR", str(tmp_path))
    monkeypatch.chdir(tmp_path)

    def start(options):
        (tmp_path / "approval.nd").write_text(_APPROVAL % options, encoding="utf-8")
        started = runner.run_workflow(rt, "approval", {})
        assert started["status"] == "waiting", started
        return started

    return start


# closes: #25
@pytest.mark.parametrize("checkpoint", [None, "drafted"])
def test_resume_refuses_a_run_that_is_waiting_for_its_event(parked, checkpoint):
    """It used to answer `ok: true` with `ship` run: an approval nobody gave."""
    from nodus_lang_workflow.runner import get_default_workflow_runner

    started = parked('"order-7"')
    store = get_default_workflow_runner().store
    before = store.get_run(started["graph_id"])

    result = runner.resume_workflow_tool(started["graph_id"], checkpoint)

    assert result["ok"] is False, result
    assert "waiting for event 'approved'" in result["error"]
    assert result["status"] == "waiting"
    # nodus-lang does not store the waiting step's name with the run.
    assert result["wait"] == {"event_type": "approved", "correlation_key": "order-7"}
    assert result["graph_id"] == started["graph_id"]
    assert "steps" not in result
    after = store.get_run(started["graph_id"])
    assert (after.status, after.wait) == (before.status, before.wait), "the refusal changed the run"


# closes: #25
def test_resume_continues_a_wait_whose_deadline_was_a_schedule(parked):
    """`on_timeout: "resume"` means: carry on when the time comes. Past it, resume is right."""
    import time

    started = parked('{deadline_ms: 50i, on_timeout: "resume"}')
    time.sleep(0.2)
    result = runner.resume_workflow_tool(started["graph_id"], None)
    assert result["ok"] is True, result
    assert result["steps"]["ship"] == "shipped"
    assert "status" not in result


# closes: #25
def test_resume_reports_a_wait_that_timed_out(parked):
    import time

    started = parked("{deadline_ms: 50i}")
    time.sleep(0.2)
    result = runner.resume_workflow_tool(started["graph_id"], None)
    assert result["ok"] is False, result
    assert "waiting for event" not in result["error"], "a timed-out run is not still waiting"
    assert "steps" not in result
