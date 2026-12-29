"""Dlouhá práce na pozadí. Úloha žije tak dlouho jako MCP server, hotové soubory zůstávají na disku."""

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from dabbidabb.errors import DabbiError

log = logging.getLogger(__name__)
Progress = Callable[[float, str], None]
_KEEP_FINISHED = 50


class Cancelled(BaseException):
    """BaseException, aby ho cestou nezachytilo žádné `except Exception`."""


@dataclass
class Job:
    job_id: str
    kind: str
    key: tuple
    state: Literal["running", "done", "failed", "cancelled"] = "running"
    percent: float = 0.0
    message: str = "Začínám"
    error: str | None = None
    result: dict[str, Any] | None = None
    cancel: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)


class JobManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, Job] = {}

    def start(self, kind: str, key: tuple, work: Callable[[Progress], dict[str, Any]]) -> Job:
        """Stejná běžící úloha se nespustí podruhé, vrátí se ta původní."""
        with self._lock:
            for job in self._jobs.values():
                if job.key == key and job.state == "running" and not job.cancel.is_set():
                    return job
            finished = [j.job_id for j in self._jobs.values() if j.state != "running"]
            for job_id in finished[: max(0, len(finished) - _KEEP_FINISHED)]:
                del self._jobs[job_id]
            job = Job(job_id=uuid.uuid4().hex[:8], kind=kind, key=key)
            self._jobs[job.job_id] = job
        threading.Thread(target=self._run, args=(job, work), name=f"job-{job.job_id}", daemon=True).start()
        return job

    def get(self, job_id: str) -> Job:
        try:
            return self._jobs[job_id.strip()]
        except KeyError:
            raise DabbiError(
                "JOB_NOT_FOUND",
                f"Úloha {job_id!r} neexistuje.",
                "Úlohy končí se serverem. Spusť práci znovu, hotové soubory zůstaly na disku.",
            ) from None

    def _run(self, job: Job, work: Callable[[Progress], dict[str, Any]]) -> None:
        def report(percent: float, message: str) -> None:
            if job.cancel.is_set():
                raise Cancelled
            job.percent, job.message = percent, message

        try:
            job.result = work(report)
            job.percent, job.message, job.state = 100.0, "Hotovo", "done"
        except Cancelled:
            job.message, job.state = "Zrušeno", "cancelled"
        except DabbiError as e:
            job.error, job.state = e.describe(), "failed"
        except Exception as e:
            log.exception("Úloha %s selhala", job.job_id)
            job.error, job.state = f"ERROR: {type(e).__name__}: {e}", "failed"
        finally:
            job.finished.set()
