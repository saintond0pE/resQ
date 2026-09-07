"""
Automated Pipeline Scheduler (Chapter 3, Unit 2).

Provides lightweight, periodic background execution for resQ pipeline.
Decoupled from pipeline execution logic.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from config import settings
from pipeline import resQPipeline, PipelineRunResult

logger = logging.getLogger(__name__)


class PipelineScheduler:
    """
    Lightweight periodic scheduler wrapper for resQPipeline.

    Separates scheduling abstraction from pipeline execution logic.
    """

    def __init__(
        self,
        pipeline: Optional[resQPipeline] = None,
        interval_seconds: Optional[int] = None,
        enabled: bool = False,
        execution_mode: str = "PERIODIC_INTERVAL",
    ):
        self.pipeline = pipeline or resQPipeline()
        self.interval_seconds = interval_seconds or (settings.SCHEDULER_INTERVAL_MINUTES * 60)
        self.enabled = enabled
        self.execution_mode = execution_mode
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.last_run_time: Optional[datetime] = None
        self.last_run_result: Optional[PipelineRunResult] = None
        self.total_scheduled_runs: int = 0

    def start(self):
        """Start the background scheduler thread."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                logger.info("Pipeline scheduler is already running.")
                return

            self.enabled = True
            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="resQPipelineScheduler")
            self._thread.start()
            logger.info(f"Started resQ pipeline scheduler (interval: {self.interval_seconds}s).")

    def stop(self, timeout: float = 5.0):
        """Stop the background scheduler thread."""
        with self._lock:
            self.enabled = False
            self._stop_event.set()

        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
            logger.info("Stopped resQ pipeline scheduler.")

    def is_running(self) -> bool:
        """Check if scheduler thread is actively running."""
        with self._lock:
            return self.enabled and (self._thread is not None and self._thread.is_alive())

    def trigger_now(self) -> PipelineRunResult:
        """Manually trigger a pipeline run immediately through the scheduler."""
        logger.info("Manual pipeline run triggered via scheduler.")
        result = self.pipeline.run(raise_on_concurrent=False)
        with self._lock:
            self.last_run_time = datetime.now(timezone.utc)
            self.last_run_result = result
            self.total_scheduled_runs += 1
        return result

    def get_status(self) -> Dict[str, Any]:
        """Return current status of the scheduler."""
        with self._lock:
            return {
                "enabled": self.enabled,
                "is_running": self.is_running(),
                "interval_seconds": self.interval_seconds,
                "execution_mode": self.execution_mode,
                "total_scheduled_runs": self.total_scheduled_runs,
                "last_run_time": self.last_run_time.isoformat() if self.last_run_time else None,
                "last_run_status": self.last_run_result.status.value if self.last_run_result else None,
                "last_run_id": self.last_run_result.run_id if self.last_run_result else None,
            }

    def _run_loop(self):
        """Background thread worker loop."""
        while not self._stop_event.is_set():
            try:
                if self.enabled:
                    logger.info("Executing scheduled resQ pipeline run.")
                    result = self.pipeline.run(raise_on_concurrent=False)
                    with self._lock:
                        self.last_run_time = datetime.now(timezone.utc)
                        self.last_run_result = result
                        self.total_scheduled_runs += 1
            except Exception as e:
                logger.error(f"Error during scheduled pipeline run: {e}")

            # Sleep in small increments to allow quick stop responsiveness
            slept = 0.0
            step = 0.5
            while slept < self.interval_seconds and not self._stop_event.is_set():
                time.sleep(step)
                slept += step
