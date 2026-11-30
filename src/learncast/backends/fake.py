"""Offline backend for tests and demos: produces a tiny MP3-shaped file, no Google account."""

from __future__ import annotations

import asyncio
from pathlib import Path

from ..models import Job
from .base import EpisodeResult, HealthReport, ProgressFn


class FakeBackend:
    def __init__(self, delay: float = 0.0, fail_with: Exception | None = None):
        self.delay = delay
        self.fail_with = fail_with
        self.calls: list[tuple[str, str]] = []

    async def produce(self, job: Job, brief: str, out_dir: Path, progress: ProgressFn) -> EpisodeResult:
        self.calls.append((job.id, brief))
        if self.fail_with:
            raise self.fail_with
        r = progress("fake: generating")
        if asyncio.iscoroutine(r):
            await r
        if self.delay:
            await asyncio.sleep(self.delay)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{job.id}.download"
        path.write_bytes(b"ID3\x04\x00\x00\x00\x00\x00\x00" + b"\x00" * 1024)
        return EpisodeResult(
            notebook_id=job.spec.sources.reuse_notebook or f"fake-nb-{job.id}",
            artifact_id=f"fake-art-{job.id}",
            audio_path=path,
            audio_mime="audio/mpeg",
            companion_text=f"• Key point about {job.spec.title}",
            source_titles=["Fake source"],
        )

    async def health(self) -> HealthReport:
        return HealthReport(ok=True, account="fake@example.com", detail="fake backend")
