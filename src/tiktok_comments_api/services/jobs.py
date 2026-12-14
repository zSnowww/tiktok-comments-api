"""Jobs de extracción en segundo plano.

La interfaz (JobStore) está separada de la implementación en memoria para
poder cambiarla por Redis + una cola (arq/Celery) cuando haya más de una
réplica, sin tocar la capa HTTP ni el servicio de extracción.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Protocol

from ..domain.errors import JobCapacityExceeded, JobNotFound
from ..domain.models import ExtractionRequest, Job, JobStatus
from .extraction import ExtractionService

logger = logging.getLogger(__name__)


class JobStore(Protocol):
    def create(self) -> Job: ...
    def get(self, job_id: str) -> Job: ...
    def save(self, job: Job) -> None: ...


class InMemoryJobStore:
    """Suficiente para una sola instancia. Los jobs mueren con el proceso."""

    def __init__(self, *, max_jobs: int = 200):
        self._jobs: dict[str, Job] = {}
        self._max_jobs = max_jobs

    def create(self) -> Job:
        job = Job(id=uuid.uuid4().hex[:12])
        self._jobs[job.id] = job
        # Poda simple: fuera los jobs terminados más viejos.
        while len(self._jobs) > self._max_jobs:
            oldest_done = next(
                (j for j in self._jobs.values() if j.status is not JobStatus.RUNNING),
                None,
            )
            if oldest_done is None:
                break
            del self._jobs[oldest_done.id]
        return job

    def get(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job is None:
            raise JobNotFound(f"job {job_id} no encontrado")
        return job

    def save(self, job: Job) -> None:
        self._jobs[job.id] = job


class SQLiteJobStore:
    """Persist completed jobs across process and container restarts."""

    def __init__(self, path: str, *, max_jobs: int = 200):
        db_path = Path(path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(db_path, check_same_thread=False)
        self._lock = threading.RLock()
        self._max_jobs = max_jobs
        with self._lock, self._connection:
            self._connection.execute(
                "CREATE TABLE IF NOT EXISTS jobs ("
                "id TEXT PRIMARY KEY, created_at REAL NOT NULL, "
                "status TEXT NOT NULL, payload TEXT NOT NULL)"
            )
            # An interrupted extraction cannot resume, but its status remains readable.
            rows = self._connection.execute(
                "SELECT id, payload FROM jobs WHERE status=?", (JobStatus.RUNNING.value,)
            ).fetchall()
            for job_id, payload in rows:
                job = Job.model_validate_json(payload)
                if job.status is JobStatus.RUNNING:
                    job.status = JobStatus.ERROR
                    job.error = "Extracción interrumpida por reinicio del servicio"
                    self._connection.execute(
                        "UPDATE jobs SET status=?, payload=? WHERE id=?",
                        (job.status.value, job.model_dump_json(), job_id),
                    )

    def create(self) -> Job:
        job = Job(id=uuid.uuid4().hex[:12])
        with self._lock, self._connection:
            self._connection.execute(
                "INSERT INTO jobs VALUES (?, ?, ?, ?)",
                (job.id, time.time(), job.status.value, job.model_dump_json()),
            )
            count = self._connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            excess = count - self._max_jobs
            if excess > 0:
                self._connection.execute(
                    "DELETE FROM jobs WHERE id IN ("
                    "SELECT id FROM jobs WHERE status != ? ORDER BY created_at ASC LIMIT ?)",
                    (JobStatus.RUNNING.value, excess),
                )
        return job

    def get(self, job_id: str) -> Job:
        with self._lock:
            row = self._connection.execute(
                "SELECT payload FROM jobs WHERE id=?", (job_id,)
            ).fetchone()
        if row is None:
            raise JobNotFound(f"job {job_id} no encontrado")
        return Job.model_validate_json(row[0])

    def save(self, job: Job) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE jobs SET status=?, payload=? WHERE id=?",
                (job.status.value, job.model_dump_json(), job.id),
            )


class JobService:
    def __init__(self, extraction: ExtractionService, store: JobStore | None = None,
                 *, max_pending_jobs: int = 10):
        self._extraction = extraction
        self._store = store or InMemoryJobStore()
        self._tasks: set[asyncio.Task] = set()
        self._max_pending_jobs = max_pending_jobs

    def start(self, request: ExtractionRequest) -> Job:
        if len(self._tasks) >= self._max_pending_jobs:
            raise JobCapacityExceeded("Demasiados jobs activos; intenta más tarde")
        job = self._store.create()
        task = asyncio.create_task(self._run(job.id, request))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    def get(self, job_id: str) -> Job:
        return self._store.get(job_id)

    async def _run(self, job_id: str, request: ExtractionRequest) -> None:
        job = self._store.get(job_id)

        def progress(extracted: int, total: int | None) -> None:
            job.extracted = max(job.extracted, extracted)
            job.total_reported_by_tiktok = total
            self._store.save(job)

        try:
            result = await self._extraction.extract(request, progress=progress)
        except Exception as exc:  # el error se reporta en el job, no se pierde
            logger.exception("job %s falló", job_id)
            job.status = JobStatus.ERROR
            job.error = str(exc)
        else:
            job.status = JobStatus.DONE
            job.result = result
            job.extracted = result.count
            job.total_reported_by_tiktok = result.total_reported_by_tiktok
        self._store.save(job)
