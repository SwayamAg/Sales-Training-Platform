"""The admin's Stop button: a stopped render kills its tool within a second or two and stays 'cancelled'."""
import sys
import time

import pytest

from microservices.video_gen_service import stopping
from microservices.video_gen_service.jobs import JobStore


@pytest.fixture(autouse=True)
def _clear():
    """Remove the stop check after each test."""
    yield
    stopping.install(None)


def test_run_kills_a_long_tool_when_the_render_is_stopped():
    """A long-running tool is killed soon after the render is stopped."""
    began = time.monotonic()
    stopping.install(lambda: time.monotonic() - began > 1.0)
    with pytest.raises(stopping.RenderStopped):
        stopping.run([sys.executable, "-c", "import time; time.sleep(60)"], text=True)
    assert time.monotonic() - began < 10


def test_run_returns_output_like_subprocess_run():
    """stopping.run returns output like subprocess.run."""
    done = stopping.run([sys.executable, "-c", "print('hello')"], text=True)
    assert done.returncode == 0 and done.stdout.strip() == "hello"


def test_checkpoint_raises_only_once_stopped():
    """checkpoint() raises only after the render is stopped."""
    flag = {"on": False}
    stopping.install(lambda: flag["on"])
    stopping.checkpoint()
    flag["on"] = True
    with pytest.raises(stopping.RenderStopped):
        stopping.checkpoint()


def test_a_stopped_running_job_cannot_be_overwritten_by_its_finish(tmp_path):
    """A stopped job stays cancelled even when its worker reports a result."""
    store = JobStore(tmp_path / "jobs.db")
    store.init()
    job = store.create({"scenes": []}, None, 7)
    assert store.claim_next()["id"] == job["id"]
    assert store.cancel(job["id"]) is True
    store.finish(job["id"], "succeeded", result={"video_file": "x.mp4"})  # the render ended anyway
    row = store.get(job["id"])
    assert row["status"] == "cancelled" and row["error"] == "Stopped by an admin" and row["result"] is None
    assert store.cancel(job["id"]) is False  # already stopped
