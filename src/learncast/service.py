"""Application service: queue, quota, worker loop, spaced-review scheduling.

MCP tools, the HTTP API and the CLI all call into this layer.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import shutil

from .backends.base import (
    Backend,
    NeedsAuth,
    PermanentError,
    QuotaExceeded,
    sniff_audio,
)
from .briefs import render_brief
from .config import Settings
from .feed import media_url
from .models import EpisodeSpec, EpisodeType, Job, JobState, Sources
from .notify import Notifier
from .quality import format_preview
from .store import Store, utcnow

log = logging.getLogger(__name__)

PRIORITY_REQUEST = 10
PRIORITY_REVIEW = 5
MAX_ATTEMPTS = 3
QUOTA_WINDOW = dt.timedelta(hours=24)
QUOTA_BACKOFF = dt.timedelta(hours=3)
REVIEWABLE = {EpisodeType.core, EpisodeType.explainer, EpisodeType.critique}


class Service:
    def __init__(self, settings: Settings, store: Store, backend: Backend, notifier: Notifier):
        self.settings = settings
        self.store = store
        self.backend = backend
        self.notifier = notifier
        self._wake = asyncio.Event()

    # --- requests ------------------------------------------------------------------
    def apply_defaults(self, spec: EpisodeSpec) -> EpisodeSpec:
        data = spec.model_dump()
        course = self.settings.courses.get(spec.sources.course or "")
        if "language" not in spec.model_fields_set:
            data["language"] = (course and course.language) or self.settings.defaults.language
        if not spec.audience:
            data["audience"] = (course and course.audience) or self.settings.defaults.audience
        r = spec.sources.research
        if r and "quality" not in r.model_fields_set:
            data["sources"]["research"]["quality"] = self.settings.sources.default_quality
        return EpisodeSpec.model_validate(data)

    def create_episode(self, spec: EpisodeSpec, *, priority: int = PRIORITY_REQUEST) -> Job:
        if spec.sources.course and spec.sources.course not in self.settings.courses:
            raise ValueError(f"unknown course {spec.sources.course!r}; known: {sorted(self.settings.courses)}")
        job = self.store.add(self.apply_defaults(spec), priority=priority)
        self._wake.set()
        return job

    def cancel(self, job_id: str) -> Job:
        job = self.store.get(job_id)
        if not job:
            raise KeyError(job_id)
        if job.state in (JobState.queued, JobState.needs_auth, JobState.failed, JobState.awaiting_approval):
            job.state = JobState.cancelled
            self.store.save(job)
        return job

    def retry(self, job_id: str) -> Job:
        job = self.store.get(job_id)
        if not job:
            raise KeyError(job_id)
        if job.state in (JobState.failed, JobState.needs_auth, JobState.cancelled):
            job.state, job.error, job.attempts, job.not_before = JobState.queued, None, 0, utcnow()
            self.store.save(job)
            self._wake.set()
        return job

    def quota(self) -> dict:
        now = utcnow()
        since = now - QUOTA_WINDOW
        used = self.store.generations_since(since)
        limit = self.settings.notebooklm.daily_audio_limit
        blocked = self.store.kv_get("quota_blocked_until")
        blocked_until = dt.datetime.fromisoformat(blocked) if blocked else None
        next_slot = None
        if used >= limit:
            oldest = self.store.oldest_generation_since(since)
            next_slot = (oldest + QUOTA_WINDOW) if oldest else now
        if blocked_until and blocked_until > now:
            next_slot = max(next_slot or blocked_until, blocked_until)
        queued = self.store.list(limit=500, states=[JobState.queued])
        return {
            "daily_limit": limit,
            "used_last_24h": used,
            "remaining": max(0, limit - used) if not (blocked_until and blocked_until > now) else 0,
            "next_slot_at": next_slot.isoformat() if next_slot else None,
            "queued": len(queued),
            "queued_due_now": sum(1 for j in queued if j.not_before <= now),
        }

    def _quota_available(self) -> bool:
        return self.quota()["remaining"] > 0

    def link_for(self, job: Job) -> str | None:
        if job.audio_file and self.settings.feed_token:
            return media_url(self.settings.public_base_url, self.settings.feed_token, job)
        return None

    # --- worker --------------------------------------------------------------------
    def _needs_preview(self, job: Job) -> bool:
        return bool(
            job.spec.preview_sources
            and job.spec.sources.research
            and not job.approved
            and hasattr(self.backend, "find_candidates")
        )

    async def run_once(self) -> Job | None:
        quota_ok = self._quota_available()
        for job in self.store.due_jobs():
            if self._needs_preview(job):
                await self._preview(job)  # research only: no audio quota used
                return self.store.get(job.id)
            if quota_ok:
                await self._run(job)
                return self.store.get(job.id)
        return None

    # --- source preview --------------------------------------------------------------
    async def _preview(self, job: Job) -> None:
        job.state, job.started_at, job.error = JobState.running, utcnow(), None
        job.attempts += 1
        self.store.save(job)

        async def progress(msg: str) -> None:
            log.info("[%s] %s", job.id, msg)

        try:
            nb_id, cands = await self.backend.find_candidates(job, progress)
        except Exception as exc:
            await self._handle_failure(job, exc)
            return
        job.notebook_id, job.candidates = nb_id, cands
        job.state, job.attempts = JobState.awaiting_approval, 0
        self.store.save(job)
        await self._message(format_preview(job.spec.title, job.id, cands, job.spec.language))

    def pending_previews(self) -> list[Job]:
        return self.store.list(limit=20, states=[JobState.awaiting_approval])

    def approve(self, job_id: str, selected: list[int] | None = None, extra_urls: list[str] | None = None) -> Job:
        job = self.store.get(job_id)
        if not job:
            raise KeyError(job_id)
        if job.state != JobState.awaiting_approval:
            raise ValueError(f"job {job_id} is {job.state.value}, not awaiting approval")
        if selected is not None:
            valid = {c.idx for c in job.candidates}
            unknown = sorted(set(selected) - valid)
            if unknown:
                raise ValueError(f"unknown source numbers {unknown}; valid: 1..{len(job.candidates)}")
            for c in job.candidates:
                c.selected = c.idx in set(selected)
        if extra_urls:
            data = job.spec.model_dump()
            data["sources"]["urls"] = list(dict.fromkeys(data["sources"]["urls"] + extra_urls))
            job.spec = EpisodeSpec.model_validate(data)
        if not any(c.selected for c in job.candidates) and not job.spec.sources.urls:
            raise ValueError("nothing selected")
        job.approved, job.state, job.not_before = True, JobState.queued, utcnow()
        self.store.save(job)
        self._wake.set()
        return job

    async def _auto_approve(self) -> None:
        hours = self.settings.sources.preview_auto_approve_hours
        if not hours:
            return
        cutoff = utcnow() - dt.timedelta(hours=hours)
        for job in self.pending_previews():
            if job.updated_at < cutoff:
                try:
                    self.approve(job.id)
                    await self._message(f"⏩ {job.spec.title}: continuing with the default source selection.")
                except ValueError as exc:
                    log.warning("auto-approve %s failed: %s", job.id, exc)

    async def _run(self, job: Job) -> None:
        job.state, job.started_at, job.error = JobState.running, utcnow(), None
        job.attempts += 1
        self.store.save(job)
        brief = render_brief(job.spec)
        self.store.record_generation(job.id)

        async def progress(msg: str) -> None:
            log.info("[%s] %s", job.id, msg)

        try:
            result = await self.backend.produce(job, brief, self.settings.audio_dir, progress)
        except Exception as exc:
            await self._handle_failure(job, exc)
            return

        self.store.kv_set("auth_alerted", "0")
        mime, ext = sniff_audio(result.audio_path)
        self.settings.audio_dir.mkdir(parents=True, exist_ok=True)
        final = self.settings.audio_dir / f"{job.id}{ext}"
        shutil.move(str(result.audio_path), final)
        job.state, job.finished_at = JobState.done, utcnow()
        job.notebook_id, job.artifact_id = result.notebook_id, result.artifact_id
        job.audio_file, job.audio_mime, job.audio_bytes = final.name, mime, final.stat().st_size
        job.companion_text, job.source_titles = result.companion_text, result.source_titles
        self.store.save(job)

        try:
            await self.notifier.episode_ready(
                job.spec.title, final, mime, job.companion_text or "", self.link_for(job)
            )
        except Exception:
            log.exception("notification failed for %s", job.id)
        self.schedule_reviews(job)

    async def _handle_failure(self, job: Job, exc: Exception) -> None:
        if isinstance(exc, NeedsAuth):
            job.state, job.error = JobState.needs_auth, str(exc)
            self.store.save(job)
            if self.store.kv_get("auth_alerted") != "1":
                self.store.kv_set("auth_alerted", "1")
                await self._alert(
                    "NotebookLM login needed. Jobs are paused. See the re-login runbook, then call retry/health. "
                    f"Detail: {exc}"
                )
        elif isinstance(exc, QuotaExceeded):
            until = utcnow() + QUOTA_BACKOFF
            self.store.kv_set("quota_blocked_until", until.isoformat())
            job.state, job.not_before, job.error = JobState.queued, until, f"quota: {exc}"
            job.attempts -= 1
            self.store.save(job)
        elif isinstance(exc, PermanentError):
            job.state, job.error, job.finished_at = JobState.failed, str(exc), utcnow()
            self.store.save(job)
            await self._alert(f"Episode failed: {job.spec.title}: {exc}")
        else:  # retryable
            log.error("job %s failed: %s", job.id, exc, exc_info=exc)
            job.error = f"{type(exc).__name__}: {exc}"
            if job.attempts >= MAX_ATTEMPTS:
                job.state, job.finished_at = JobState.failed, utcnow()
                self.store.save(job)
                link = f" Notebook: https://notebooklm.google.com/notebook/{job.notebook_id}" if job.notebook_id else ""
                await self._alert(f"Episode failed after {job.attempts} attempts: {job.spec.title}.{link}")
            else:
                job.state, job.not_before = JobState.queued, utcnow() + dt.timedelta(minutes=10 * job.attempts)
                self.store.save(job)

    async def _message(self, text: str) -> None:
        try:
            await self.notifier.message(text)
        except Exception:
            log.exception("message failed")

    async def _alert(self, text: str) -> None:
        try:
            await self.notifier.alert(text)
        except Exception:
            log.exception("alert failed")

    # --- spaced reviews (docs/05 §4) -----------------------------------------------
    def schedule_reviews(self, job: Job) -> list[Job]:
        spec = job.spec
        rv = self.settings.reviews
        if not (rv.enabled and spec.schedule_reviews and spec.series and spec.type in REVIEWABLE):
            return []
        created: list[Job] = []
        earlier = [j for j in self.store.series_done(spec.series) if j.id != job.id and j.spec.type in REVIEWABLE]
        interleave = [j.spec.title for j in earlier[-2:]]
        topics = (spec.must_cover or [spec.title]) + interleave
        base_sources = Sources(reuse_notebook=job.notebook_id) if job.notebook_id else spec.sources
        for i, days in enumerate(rv.offsets_days):
            review = EpisodeSpec(
                title=spec.title,
                type=EpisodeType.recall,
                language=spec.language,
                audience=spec.audience,
                key_terms=spec.key_terms,
                review_topics=topics if i else (spec.must_cover or [spec.title]),
                series=spec.series,
                sources=base_sources,
                schedule_reviews=False,
            )
            created.append(
                self.store.add(
                    review,
                    priority=PRIORITY_REVIEW,
                    not_before=(job.finished_at or utcnow()) + dt.timedelta(days=days),
                    parent_id=job.id,
                )
            )
        if spec.exam_date and not self.store.series_has_type(spec.series, EpisodeType.exam_drill.value):
            when = dt.datetime.combine(
                spec.exam_date - dt.timedelta(days=rv.exam_drill_days_before), dt.time(5, 0), dt.timezone.utc
            )
            if when > utcnow():
                drill_sources = (
                    Sources(course=spec.sources.course) if spec.sources.course else base_sources
                )
                drill = EpisodeSpec(
                    title=f"{spec.series}: Prüfungstraining" if spec.language.startswith("de") else f"{spec.series}: exam drill",
                    type=EpisodeType.exam_drill,
                    language=spec.language,
                    audience=spec.audience,
                    review_topics=[j.spec.title for j in earlier] + [spec.title],
                    series=spec.series,
                    sources=drill_sources,
                    schedule_reviews=False,
                )
                created.append(self.store.add(drill, priority=PRIORITY_REQUEST, not_before=when, parent_id=job.id))
        return created

    # --- loop ----------------------------------------------------------------------
    async def run_forever(self, stop: asyncio.Event) -> None:
        n = self.store.reset_running()
        if n:
            log.warning("re-queued %d interrupted job(s)", n)
        last_refresh = utcnow()
        while not stop.is_set():
            try:
                ran = await self.run_once()
            except Exception:
                log.exception("worker iteration failed")
                ran = None
            if ran is not None:
                continue  # immediately look for the next due job
            await self._auto_approve()
            refresh = getattr(self.backend, "refresh_session", None)
            if refresh and utcnow() - last_refresh > dt.timedelta(hours=12):
                last_refresh = utcnow()
                try:
                    await refresh()
                except Exception as exc:
                    log.warning("session refresh failed: %s", exc)
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self.settings.worker_poll_seconds)
            except asyncio.TimeoutError:
                pass
