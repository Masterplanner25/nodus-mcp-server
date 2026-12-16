"""Goal and workflow execution helpers."""
from __future__ import annotations

import os
import re
from typing import Any

from nodus.vm.vm import VM
from nodus.runtime.module_loader import ModuleLoader
from nodus.tooling.sandbox import capture_output, configure_vm_limits
from nodus.tooling.runner import _resolve_goal_from_vm, _resolve_workflow_from_vm
from nodus.support.config import MAX_STEPS, MAX_STDOUT_CHARS

_HERE = os.path.dirname(os.path.abspath(__file__))
GOALS_DIR = os.path.join(_HERE, "goals")
WORKFLOWS_DIR = os.path.join(_HERE, "workflows")

#: nodus-lang builds a state file's path from the graph id without checking it,
#: and this id comes straight from the MCP client, so `../../x` would load any
#: `.json` file the process can read. Real ids are `g_` plus hex.
_GRAPH_ID_RE = re.compile(r"[A-Za-z0-9_-]{1,128}")


def _load(directory: str, name: str, kind: str) -> tuple[str, str]:
    safe = os.path.basename(name)  # prevent path traversal
    path = os.path.join(directory, f"{safe}.nd")
    if not os.path.isfile(path):
        raise FileNotFoundError(f"{kind} '{safe}' not found (looked in {directory})")
    with open(path, encoding="utf-8") as fh:
        return fh.read(), path


def _load_into_vm(code: str, path: str, params: dict, timeout_ms: int) -> tuple[VM, str]:
    """Compile and execute module-level code (goal/workflow definition) into a sandboxed VM.

    host_globals must be passed to ModuleLoader — passing them only to the VM constructor
    is not enough because _execute_module overwrites vm.host_globals via reset_program.
    """
    vm = VM([], {}, code_locs=[], source_path=path, allowed_paths=[])
    configure_vm_limits(vm, max_steps=MAX_STEPS, timeout_ms=timeout_ms)
    loader = ModuleLoader(vm=vm, host_globals=params)
    module_name = os.path.abspath(path)
    base_dir = os.path.dirname(module_name)
    with capture_output(max_stdout_chars=MAX_STDOUT_CHARS) as (stdout, _):
        loader.load_module_from_source(code, module_name=module_name, base_dir=base_dir)
    return vm, stdout.getvalue()


def _result_data(result: Any) -> dict:
    """What nodus-lang returned, as a dict. Anything else is a failure (#25).

    nodus-lang returns some failures (a dependency cycle, a run that ends with a
    step unfinished) as an error `Record` instead of raising. All three paths read
    that as `{}`, which has no failed steps, so they answered `ok: true`.
    """
    if isinstance(result, dict):
        return result
    fields = getattr(result, "fields", None)
    message = fields.get("message") if isinstance(fields, dict) else None
    return {"ok": False, "error": message or f"nodus-lang returned no result ({type(result).__name__})"}


#: A run that stopped without finishing: its status -> (the key nodus-lang puts the
#: details under, the fields a client gets). The rest is internal to nodus-lang, or
#: a program's own value, which may not be JSON.
_UNFINISHED: dict[str, tuple[str, tuple[str, ...]]] = {
    "waiting": ("wait", ("step", "event_type", "correlation_key", "deadline_ms")),
    "retry_scheduled": ("retry", ("step", "attempt", "max_retries", "next_attempt_at", "last_error")),
}


def _unfinished(data: dict) -> dict:
    """`status` and its details for a run that has not finished; empty for one that has (#25)."""
    status = data.get("status")
    if status not in _UNFINISHED:
        return {}
    key, names = _UNFINISHED[status]
    details = data.get(key) or {}
    return {"status": status, key: {n: details[n] for n in names if details.get(n) is not None}}


def _is_failed_result(data: dict) -> bool:
    return bool(data.get("failed")) or data.get("ok") is False


def _failure(data: dict, steps_failed: str, run_failed: str, stdout: str, **fields: Any) -> dict:
    """The response for a failed goal, workflow or resume. All three build it here (#18).

    Names the failed steps, then the thrown message nodus-lang returns under
    `error`, so a client can tell a bad argument from any other failure.
    """
    failed = data.get("failed") or []
    message = f"{steps_failed}: {', '.join(str(f) for f in failed)}" if failed else run_failed
    if data.get("error"):
        message += f": {data['error']}"
    out: dict = {"ok": False, "error": message, **fields}
    if stdout:
        out["stdout"] = stdout
    return out


def run_goal(runtime: Any, name: str, params: dict) -> dict:
    try:
        code, path = _load(GOALS_DIR, name, "goal")
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    try:
        vm, def_stdout = _load_into_vm(code, path, params, timeout_ms=30_000)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    try:
        goal = _resolve_goal_from_vm(vm, name)
        with capture_output(max_stdout_chars=MAX_STDOUT_CHARS) as (run_out, _):
            goal_result = vm.builtin_run_goal(goal)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    combined_stdout = (def_stdout + run_out.getvalue()).strip()
    goal_data = _result_data(goal_result)
    if _is_failed_result(goal_data):
        return _failure(goal_data, "goal step(s) failed", "goal execution failed", combined_stdout, goal=name)
    steps = goal_data.get("steps", {})
    graph_id = goal_data.get("graph_id")
    out: dict = {"ok": True, "goal": name, "steps": steps, **_unfinished(goal_data)}
    if graph_id:
        out["graph_id"] = graph_id
    if combined_stdout:
        out["stdout"] = combined_stdout
    return out


def run_workflow(runtime: Any, name: str, params: dict) -> dict:
    try:
        code, path = _load(WORKFLOWS_DIR, name, "workflow")
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    try:
        vm, def_stdout = _load_into_vm(code, path, {}, timeout_ms=60_000)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    try:
        workflow = _resolve_workflow_from_vm(vm, name)
        with capture_output(max_stdout_chars=MAX_STDOUT_CHARS) as (run_out, _):
            # Bound as declared parameters, not injected as globals: nodus-lang
            # keeps them in the run record and restores them on resume.
            wf_result = vm.builtin_run_workflow(workflow, params or None)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    combined_stdout = (def_stdout + run_out.getvalue()).strip()
    wf_data = _result_data(wf_result)
    if _is_failed_result(wf_data):
        return _failure(wf_data, "workflow step(s) failed", "workflow execution failed", combined_stdout,
                        workflow=name)
    steps = wf_data.get("steps", {})
    graph_id = wf_data.get("graph_id")
    out: dict = {"ok": True, "workflow": name, "steps": steps, **_unfinished(wf_data)}
    if graph_id:
        out["graph_id"] = graph_id
    if combined_stdout:
        out["stdout"] = combined_stdout
    return out


def _refuse_if_waiting(graph_id: str, state: dict) -> dict | None:
    """The refusal for a run still waiting for its event, or None if it may resume (#25).

    This server cannot deliver an event, and nodus-lang takes a resume without one as
    the event arriving empty: an approval nobody gave. A wait past its deadline is
    nodus-lang's to settle, and one declared `on_timeout: "resume"` then continues, so
    it is settled first. Both records must say waiting, as nodus-lang requires: a run
    whose graph has moved past the wait resumes normally.
    """
    from nodus_lang_workflow.runner import get_default_workflow_runner

    if state.get("status") != "waiting":
        return None
    store = get_default_workflow_runner().store
    store.expire_wait_timeout(graph_id, release_schedules=True)
    record = store.get_run(graph_id)
    if record is None or record.status != "waiting":
        return None
    wait = (state.get("metadata") or {}).get("wait") or {}
    return {
        "ok": False,
        "error": f"run is waiting for event '{wait.get('event_type')}' and was not resumed: "
                 "this server cannot deliver events",
        "graph_id": graph_id,
        **_unfinished({"status": "waiting", "wait": wait}),
    }


def resume_workflow_tool(graph_id: str, checkpoint: str | None) -> dict:
    from nodus.orchestration.task_graph import load_graph_state

    if not _GRAPH_ID_RE.fullmatch(graph_id):
        return {"ok": False, "error": "invalid graph_id"}

    # Find the workflow name from persisted state so we can reload the definition.
    state = load_graph_state(graph_id)
    if state is None:
        return {"ok": False, "error": f"no saved state found for graph_id '{graph_id}'"}
    metadata = state.get("metadata") or {}
    workflow_name = metadata.get("workflow_name")
    if not workflow_name:
        return {"ok": False, "error": f"cannot determine workflow name from state for '{graph_id}'"}

    # Load the workflow .nd file into a fresh VM so _rebuild_workflow_graph
    # can reconstruct the graph from the persisted state.
    try:
        code, path = _load(WORKFLOWS_DIR, workflow_name, "workflow")
    except FileNotFoundError as exc:
        return {"ok": False, "error": str(exc)}
    try:
        vm, def_stdout = _load_into_vm(code, path, {}, timeout_ms=60_000)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    try:
        # Last before the resume: settling a wait whose deadline passed is only safe
        # when the run is resumed straight after.
        refusal = _refuse_if_waiting(graph_id, state)
        if refusal is not None:
            return refusal
        with capture_output(max_stdout_chars=MAX_STDOUT_CHARS) as (run_out, _):
            wf_result = vm.builtin_resume_workflow(graph_id, checkpoint)
    except Exception as exc:
        return {"ok": False, "error": str(exc)}

    combined_stdout = (def_stdout + run_out.getvalue()).strip()
    wf_data = _result_data(wf_result)
    if _is_failed_result(wf_data):
        return _failure(wf_data, "workflow step(s) failed on resume", "workflow resume failed", combined_stdout,
                        graph_id=graph_id)
    steps = wf_data.get("steps", {})
    resumed_graph_id = wf_data.get("graph_id", graph_id)
    out: dict = {"ok": True, "graph_id": resumed_graph_id, "steps": steps, **_unfinished(wf_data)}
    if checkpoint:
        out["resumed_from"] = checkpoint
    if combined_stdout:
        out["stdout"] = combined_stdout
    return out


def exec_code(runtime: Any, code: str) -> dict:
    result = runtime.run_source(code, timeout_ms=10_000)
    if not result["ok"]:
        err = result.get("error") or {}
        return {"ok": False, "error": err.get("message", "execution failed")}
    return {
        "ok": True,
        "stdout": result.get("stdout", "").strip(),
    }
