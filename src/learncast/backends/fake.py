"""Offline backend for tests and demos: produces a tiny MP3-shaped file, no Google account."""

from __future__ import annotations

import asyncio
from pathlib import Path

from ..models import Job
from .base import EpisodeResult, HealthReport, ProgressFn


class FakeBackend:
    def __init__(self, delay: float = 0.0, fail_with: Exception | None = None):
        from ..config import SourcePolicy

        self._policy = SourcePolicy()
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

    async def find_candidates(self, job: Job, progress: ProgressFn):
        from ..models import Candidate
        from ..quality import rank

        if self.fail_with:
            raise self.fail_with
        raw = [
            ("Quora answer", "https://www.quora.com/x"),
            ("Some blog", "https://randomblog.example/post"),
            ("Paper", "https://www.nature.com/articles/x"),
            ("SNB explainer", "https://www.snb.ch/de/the-snb/mandates-goals/monetary-policy"),
            ("Wikipedia", "https://de.wikipedia.org/wiki/Leitzins"),
            ("Video", "https://www.youtube.com/watch?v=abc"),
        ]
        cands = [Candidate(idx=i, title=t, url=u, research_task_id="r1") for i, (t, u) in enumerate(raw, 1)]
        r = job.spec.sources.research
        return f"fake-nb-{job.id}", rank(cands, r.quality, self._policy, r.max_sources)

    async def health(self) -> HealthReport:
        return HealthReport(ok=True, account="fake@example.com", detail="fake backend")
