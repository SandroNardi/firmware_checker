"""One background worker thread, one job at a time, and the progress the page polls."""

from __future__ import annotations

import logging
import threading
import time
import uuid

log = logging.getLogger("fwcc")

_lock = threading.Lock()
_state = {
    "taskId": "",
    "state": "idle",
    "label": "",
    "line": "",
    "done": 0,
    "total": 0,
    "summary": "",
    "error": "",
    "startedAt": 0.0,
    "orgIds": [],
}


def snapshot() -> dict:
    with _lock:
        return dict(_state, orgIds=list(_state["orgIds"]))


def is_running() -> bool:
    with _lock:
        return _state["state"] == "running"


def start(label: str, org_ids: list[str], work) -> tuple[str, bool]:
    """Start work(progress) on the worker thread.

    Returns (task_id, started). While a job runs, the running task id comes
    back and nothing new starts.
    """
    with _lock:
        if _state["state"] == "running":
            return _state["taskId"], False
        task_id = uuid.uuid4().hex[:12]
        _state.update(
            taskId=task_id,
            state="running",
            label=label,
            line="Starting",
            done=0,
            total=0,
            summary="",
            error="",
            startedAt=time.time(),
            orgIds=list(org_ids),
        )
    thread = threading.Thread(target=_run, args=(task_id, work), daemon=True, name="fwcc-worker")
    thread.start()
    return task_id, True


def _run(task_id: str, work) -> None:
    progress = Progress(task_id)
    try:
        summary = work(progress)
        progress.finish(summary or "Done")
    except Exception as exc:
        message = getattr(exc, "page_message", None) or "The load failed. See application.log."
        log.warning("Load failed: %s", exc)
        progress.fail(message)


class Progress:
    """Handle the worker uses to report progress for its own task only."""

    def __init__(self, task_id: str):
        self.task_id = task_id

    def _update(self, **fields) -> None:
        with _lock:
            if _state["taskId"] == self.task_id:
                _state.update(fields)

    def step(self, line: str) -> None:
        self._update(line=line)

    def add_total(self, extra: int) -> None:
        with _lock:
            if _state["taskId"] == self.task_id:
                _state["total"] += max(0, int(extra))

    def advance(self, line: str) -> None:
        with _lock:
            if _state["taskId"] == self.task_id:
                _state["done"] = min(_state["done"] + 1, _state["total"])
                _state["line"] = line

    def finish(self, summary: str) -> None:
        with _lock:
            if _state["taskId"] == self.task_id:
                _state.update(state="done", summary=summary, line=summary, done=_state["total"])

    def fail(self, message: str) -> None:
        self._update(state="error", error=message, line=message)


def wait_idle(timeout: float = 5.0) -> bool:
    """Wait until no job is running. Used by tests."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not is_running():
            return True
        time.sleep(0.01)
    return False
