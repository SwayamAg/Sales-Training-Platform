"""Pulls queued render jobs and runs them in a process pool, off the API's event loop (BUG-04).

A prototype stand-in for the Celery/ARQ + Redis worker in TO-Debug.md §6.1: the queue
lives in SQLite, so jobs survive a restart (interrupted ones are re-queued on startup)."""
import asyncio
import logging
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Dict, Optional, Set

from .config import Settings
from .jobs import JobStore
from .renderer import render_options, run_render_job

log = logging.getLogger(__name__)


class RenderWorker: #SAM
    """Runs queued render jobs in separate processes, so encoding never blocks the API."""
    def __init__(self, store: JobStore, settings: Settings):
        """Keep the job store and settings; start() begins working."""
        self.store = store
        self.settings = settings
        self._wake = asyncio.Event()
        self._stop = asyncio.Event()
        self._task: Optional[asyncio.Task] = None
        self._pool: Optional[ProcessPoolExecutor] = None
        self._in_flight: Set[asyncio.Future] = set()

    @property
    def running(self) -> bool:
        """True while the worker loop is running."""
        return self._task is not None and not self._task.done()

    def options(self) -> Dict[str, Any]:
        """The render options passed to each job."""
        return render_options(self.settings)

    def start(self) -> None:
        """Re-queue jobs cut off by the last shutdown and start the loop and process pool."""
        requeued = self.store.requeue_interrupted()
        if requeued:
            log.info("Re-queued %d render job(s) interrupted by the last shutdown", requeued)
        self._pool = ProcessPoolExecutor(max_workers=self.settings.workers)
        self._task = asyncio.create_task(self._loop())

    def wake(self) -> None:
        """Tell the loop a new job is waiting."""
        self._wake.set()

    async def stop(self) -> None:
        """Stop taking jobs, give running renders a grace period, then shut the pool down."""
        self._stop.set()
        self._wake.set()
        if self._task:
            await self._task
        if self._in_flight:  # give renders already under way a moment to finish
            await asyncio.wait(self._in_flight, timeout=self.settings.shutdown_grace_seconds)
        if self._pool:
            # Renders still in progress stay 'running' and are re-queued on the next start
            self._pool.shutdown(wait=False, cancel_futures=True)

    async def _loop(self) -> None:
        """Take queued jobs and run them, up to the configured number at once."""
        loop = asyncio.get_running_loop()
        in_flight = self._in_flight
        while not self._stop.is_set():
            if len(in_flight) >= self.settings.workers:
                stop_waiter = asyncio.ensure_future(self._stop.wait())
                await asyncio.wait(in_flight | {stop_waiter}, return_when=asyncio.FIRST_COMPLETED)
                stop_waiter.cancel()
                continue
            job = self.store.claim_next()
            if not job:
                self._wake.clear()
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
                continue
            future = loop.run_in_executor(self._pool, run_render_job, job["id"], str(self.store.db_path),
                                          str(self.settings.generated_dir), self.options())
            in_flight.add(future)
            future.add_done_callback(lambda f, job_id=job["id"]: self._done(job_id, f, in_flight))

    def _done(self, job_id: str, future: asyncio.Future, in_flight: Set[asyncio.Future]) -> None:
        """When a render process ends: mark the job failed if the process itself died, and look for more work."""
        in_flight.discard(future)
        if future.cancelled():
            return
        exc = future.exception()
        if exc:  # the worker process itself died; the job never recorded an outcome
            log.error("Render worker crashed on job %s: %s", job_id, exc)
            self.store.finish(job_id, "failed", error=f"Render worker crashed: {exc}")
        self._wake.set()
