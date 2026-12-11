"""Jobs de extracción en segundo plano.

La interfaz (JobStore) está separada de la implementación en memoria para
poder cambiarla por Redis + una cola (arq/Celery) cuando haya más de una
réplica, sin tocar la capa HTTP ni el servicio de extracción.
"""
from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Protocol

from ..domain.errors import JobNotFound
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


class JobService:
    def __init__(self, extraction: ExtractionService, store: JobStore | None = None):
        self._extraction = extraction
        self._store = store or InMemoryJobStore()
        self._tasks: set[asyncio.Task] = set()

    def start(self, request: ExtractionRequest) -> Job:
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
            job.extracted = extracted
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
