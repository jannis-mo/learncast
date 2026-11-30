"""NotebookLM backend built on the unofficial `notebooklm-py` client.

Everything Google-specific lives here. If upstream breaks, this is the only file to fix.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from ..briefs import companion_prompt, resolve_format, resolve_length
from ..config import Settings
from ..models import AudioFormat as LcFormat
from ..models import AudioLength as LcLength
from ..models import Job
from .base import (
    BackendError,
    EpisodeResult,
    HealthReport,
    NeedsAuth,
    PermanentError,
    ProgressFn,
    QuotaExceeded,
)

log = logging.getLogger(__name__)

_DRIVE_MIME = {
    "doc": "application/vnd.google-apps.document",
    "slides": "application/vnd.google-apps.presentation",
    "sheets": "application/vnd.google-apps.spreadsheet",
    "pdf": "application/pdf",
}


async def _emit(progress: ProgressFn, msg: str) -> None:
    log.info(msg)
    r = progress(msg)
    if asyncio.iscoroutine(r):
        await r


class NotebookLMBackend:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.nlm = settings.notebooklm

    # --- client & safety ---------------------------------------------------------------
    def _client(self):
        from notebooklm import NotebookLMClient

        if not self.nlm.storage_path.exists():
            raise NeedsAuth(
                f"no NotebookLM session at {self.nlm.storage_path}; run `notebooklm login` and copy storage_state.json"
            )
        return NotebookLMClient.from_storage(str(self.nlm.storage_path), timeout=60.0)

    async def _check_account(self, client) -> str | None:
        email = None
        try:
            email = await client.get_account_email()
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("could not read account email: %s", exc)
        expected = self.nlm.expected_account
        if expected and (email or "").lower() != expected.lower():
            raise NeedsAuth(
                f"logged-in Google account is {email or 'unknown'}, expected {expected}; refusing to run"
            )
        return email

    @staticmethod
    def _map_error(exc: Exception) -> Exception:
        from notebooklm import exceptions as e

        if isinstance(exc, (e.AuthError, e.AuthExtractionError, e.HeadlessLoginRequiredError, e.HeadlessReauthError)):
            return NeedsAuth(f"Google session invalid: {exc}")
        if isinstance(exc, e.RateLimitError):
            return QuotaExceeded(str(exc))
        if isinstance(exc, (e.ValidationError, e.NotebookLimitError, e.PlayBookNotExportableError)):
            return PermanentError(str(exc))
        return BackendError(f"{type(exc).__name__}: {exc}")

    async def health(self) -> HealthReport:
        try:
            async with self._client() as client:
                email = await self._check_account(client)
                notebooks = await client.notebooks.list()
                return HealthReport(ok=True, account=email, detail=f"{len(notebooks)} notebooks visible")
        except NeedsAuth as exc:
            return HealthReport(ok=False, detail=str(exc))
        except Exception as exc:
            mapped = self._map_error(exc)
            return HealthReport(ok=False, detail=str(mapped))

    async def refresh_session(self) -> None:
        """Keep cookies fresh between jobs (best effort)."""
        async with self._client() as client:
            await client.refresh_auth()

    # --- the pipeline -----------------------------------------------------------------
    async def produce(self, job: Job, brief: str, out_dir: Path, progress: ProgressFn) -> EpisodeResult:
        try:
            async with self._client() as client:
                await self._check_account(client)
                return await self._produce(client, job, brief, out_dir, progress)
        except (NeedsAuth, QuotaExceeded, PermanentError, BackendError):
            raise
        except Exception as exc:
            raise self._map_error(exc) from exc

    async def _produce(self, client, job: Job, brief: str, out_dir: Path, progress: ProgressFn) -> EpisodeResult:
        from notebooklm import AudioFormat, AudioLength

        spec = job.spec
        src = spec.sources
        course = self.settings.courses.get(src.course) if src.course else None
        if src.course and not course:
            raise PermanentError(f"unknown course {src.course!r}; known: {sorted(self.settings.courses)}")

        source_ids: list[str] | None = None
        has_extras = bool(src.urls or src.drive or src.text or src.research)

        if src.reuse_notebook and not has_extras:
            nb_id = src.reuse_notebook
            await _emit(progress, f"reusing notebook {nb_id}")
        elif course and course.notebook_id and not has_extras:
            nb_id = course.notebook_id
            source_ids = await self._filter_sources(client, nb_id, src.course_filter)
            await _emit(progress, f"using course notebook ({len(source_ids or [])} sources selected)")
        else:
            nb_id = job.notebook_id or (await client.notebooks.create(self.nlm.notebook_title_prefix + spec.title)).id
            job.notebook_id = nb_id
            await _emit(progress, f"created notebook {nb_id}")
            added: list[str] = []
            base_nb = src.reuse_notebook or (course.notebook_id if course else None)
            if base_nb:
                ids = await self._filter_sources(client, base_nb, src.course_filter)
                if ids is None:
                    ids = [s.id for s in await client.sources.list(base_nb)]
                if ids:
                    copied = await client.sources.copy(base_nb, ids, nb_id)
                    added += [c.source.id for c in copied if getattr(c, "source", None)]
            added += await self._add_sources(client, nb_id, job, progress)
            if not added:
                raise PermanentError("no source could be added to the notebook")
            await _emit(progress, f"waiting for {len(added)} sources to be processed")
            results = await client.sources.wait_all_until_ready(
                nb_id, added, timeout=float(self.nlm.source_timeout_seconds)
            )
            # Each result is either a ready Source or the exception for that source.
            failed = [r for r in results if isinstance(r, Exception)]
            if failed:
                await _emit(progress, f"{len(failed)} source(s) not ready: " + "; ".join(str(f) for f in failed)[:600])
            if results and len(failed) == len(results):
                raise PermanentError("none of the sources finished processing (inaccessible or unsupported?)")

        if source_ids is not None and not source_ids:
            raise PermanentError(f"course_filter {src.course_filter!r} matched no sources in the course notebook")

        titles = [s.title or "" for s in await client.sources.list(nb_id)]
        if source_ids is not None:
            by_id = {s.id: s.title or "" for s in await client.sources.list(nb_id)}
            titles = [by_id.get(i, "") for i in source_ids]

        await _emit(progress, "requesting audio overview")
        status = await client.artifacts.generate_audio(
            nb_id,
            source_ids=source_ids,
            language=spec.language,
            instructions=brief,
            audio_format=AudioFormat[_FORMAT[resolve_format(spec)]],
            audio_length=AudioLength[_LENGTH[resolve_length(spec)]],
        )
        if status.is_rate_limited:
            raise QuotaExceeded(status.error or "NotebookLM audio quota reached")
        if status.is_failed:
            raise BackendError(f"generation refused: {status.error or status.error_code or 'unknown'}")
        job.artifact_id = status.task_id
        await _emit(progress, "generating audio (this takes a while)")
        final = await client.artifacts.wait_for_completion(
            nb_id, status.task_id, timeout=float(self.nlm.generation_timeout_seconds), max_interval=30.0
        )
        if final.is_rate_limited:
            raise QuotaExceeded(final.error or "NotebookLM audio quota reached")
        if not final.is_complete:
            raise BackendError(f"generation ended as {final.status}: {final.error or ''}".strip())

        out_dir.mkdir(parents=True, exist_ok=True)
        tmp = out_dir / f"{job.id}.download"
        await _emit(progress, "downloading audio")
        await client.artifacts.download_audio(nb_id, str(tmp), artifact_id=status.task_id)

        companion = None
        if spec.companion:
            try:
                answer = await client.chat.ask(nb_id, companion_prompt(spec), source_ids=source_ids)
                companion = (answer.answer or "").strip()[:3500] or None
            except Exception as exc:  # companion text is optional
                log.warning("companion text failed: %s", exc)

        return EpisodeResult(
            notebook_id=nb_id,
            artifact_id=status.task_id,
            audio_path=tmp,
            audio_mime="",
            companion_text=companion,
            source_titles=[t for t in titles if t],
        )

    async def _filter_sources(self, client, nb_id: str, needles: list[str]) -> list[str] | None:
        if not needles:
            return None
        sources = await client.sources.list(nb_id)
        lowered = [n.lower() for n in needles]
        return [s.id for s in sources if any(n in (s.title or "").lower() for n in lowered)]

    async def _add_sources(self, client, nb_id: str, job: Job, progress: ProgressFn) -> list[str]:
        src = job.spec.sources
        ids: list[str] = []
        failures: list[str] = []
        for url in src.urls:
            try:
                ids.append((await client.sources.add_url(nb_id, url)).id)
            except Exception as exc:
                failures.append(f"url {url}: {exc}")
        for f in src.drive:
            try:
                s = await client.sources.add_drive(nb_id, f.id, f.title or f.id, _DRIVE_MIME[f.mime])
                ids.append(s.id)
            except Exception as exc:
                failures.append(f"drive {f.id}: {exc}")
        for t in src.text:
            try:
                ids.append((await client.sources.add_text(nb_id, t.title, t.content)).id)
            except Exception as exc:
                failures.append(f"text {t.title}: {exc}")
        if src.research:
            r = src.research
            mode = r.mode if r.source == "web" else "fast"
            await _emit(progress, f"research ({r.source}, {mode}): {r.query}")
            try:
                started = await client.research.start(nb_id, r.query, source=r.source, mode=mode)
                task = await client.research.wait_for_completion(
                    nb_id, started.task_id, timeout=1800 if mode == "deep" else 600
                )
                found = list(task.sources)
                # Deep research yields a report entry (result_type 5) plus web sources.
                picked = [s for s in found if getattr(s, "result_type", 1) == 5]
                picked += [s for s in found if getattr(s, "result_type", 1) != 5][: r.max_sources]
                if picked:
                    imported = await client.research.import_sources(nb_id, task.task_id, picked)
                    ids += [i["id"] for i in imported if i.get("id")]
                else:
                    failures.append(f"research found nothing: {getattr(task, 'hint', '') or ''}")
            except Exception as exc:
                failures.append(f"research: {exc}")
        if failures:
            await _emit(progress, "some sources failed: " + "; ".join(failures)[:800])
        if src.research and ids:
            # research import can under-report; re-list to catch everything that landed
            ids = list({*ids, *[s.id for s in await client.sources.list(nb_id)]})
        return ids


_FORMAT = {
    LcFormat.deep_dive: "DEEP_DIVE",
    LcFormat.brief: "BRIEF",
    LcFormat.critique: "CRITIQUE",
    LcFormat.debate: "DEBATE",
}
_LENGTH = {LcLength.short: "SHORT", LcLength.default: "DEFAULT", LcLength.long: "LONG"}
