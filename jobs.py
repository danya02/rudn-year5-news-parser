from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Optional


@dataclass
class Job:
    id: str
    kind: str        # "download" | "parse"
    mode: str        # e.g. "direct", "trafilatura"
    max_score: float # rows with validity_score <= this were in scope
    status: str      # "running" | "done" | "error"
    progress: int
    total: int
    error: Optional[str]


_jobs: dict[str, Job] = {}


def create_job(kind: str, mode: str, max_score: float) -> Job:
    job = Job(
        id=str(uuid.uuid4()),
        kind=kind,
        mode=mode,
        max_score=max_score,
        status="running",
        progress=0,
        total=0,
        error=None,
    )
    _jobs[job.id] = job
    return job


def get_job(job_id: str) -> Optional[Job]:
    return _jobs.get(job_id)


def all_jobs() -> list[Job]:
    return list(_jobs.values())
