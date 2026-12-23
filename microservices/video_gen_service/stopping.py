"""Stopping a render part-way (the admin's Stop button).

A render runs in a worker process, so the API cannot stop it directly: POST /jobs/{id}/cancel marks
the job 'cancelled' and the render notices. run_render_job installs a check that reads the job's
status; every stage calls checkpoint(), and the long external tools (the Remotion engine, ffmpeg,
Rhubarb) are started through run(), which looks once a second and kills the tool's whole process
tree when the job has been stopped. One render runs per worker process, so the check is a global."""
import os
import subprocess
import time
from typing import Callable, List, Optional

POLL_SECONDS = 1.0


class RenderStopped(Exception):
    """The admin stopped this render."""


_check: Optional[Callable[[], bool]] = None


def install(check: Optional[Callable[[], bool]]) -> None:
    """Set (or with None, clear) the function that says whether this process's render was stopped."""
    global _check
    _check = check


def stopped() -> bool:
    """True when the current render has been stopped by an admin."""
    return bool(_check and _check())


def checkpoint() -> None:
    """Raise RenderStopped if the current render has been stopped."""
    if stopped():
        raise RenderStopped("Stopped by an admin")


def throttled(check: Callable[[], bool], every: float = POLL_SECONDS) -> Callable[[], bool]:
    """The check, run at most once per `every` seconds (it reads the database); a True answer sticks."""
    state = {"at": 0.0, "value": False}

    def wrapped() -> bool:
        """Call the check at most every few seconds; once it says stopped, keep saying so."""
        now = time.monotonic()
        if not state["value"] and now - state["at"] >= every:
            state["at"], state["value"] = now, bool(check())
        return state["value"]
    return wrapped


def kill_tree(proc: subprocess.Popen) -> None: #SAM
    """End the process and its children (npx starts node, which starts Chrome for Remotion)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()


def wait(proc: subprocess.Popen, timeout: Optional[float] = None) -> int:
    """proc.wait that gives up when the render is stopped (killing the process) or the timeout passes."""
    end = time.monotonic() + timeout if timeout else None
    while True:
        try:
            return proc.wait(timeout=POLL_SECONDS)
        except subprocess.TimeoutExpired:
            if stopped():
                kill_tree(proc)
                raise RenderStopped("Stopped by an admin")
            if end and time.monotonic() >= end:
                kill_tree(proc)
                raise


def run(args: List[str], timeout: Optional[float] = None, **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run(..., capture_output=True) that stops the tool when the render is stopped."""
    checkpoint()
    kwargs.pop("capture_output", None)
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs)
    end = time.monotonic() + timeout if timeout else None
    while True:
        try:
            out, err = proc.communicate(timeout=POLL_SECONDS)  # a retry after TimeoutExpired loses no output
            return subprocess.CompletedProcess(args, proc.returncode, out, err)
        except subprocess.TimeoutExpired:
            if stopped():
                kill_tree(proc)
                proc.communicate()
                raise RenderStopped("Stopped by an admin")
            if end and time.monotonic() >= end:
                kill_tree(proc)
                out, err = proc.communicate()
                raise subprocess.TimeoutExpired(args, timeout, out, err)
