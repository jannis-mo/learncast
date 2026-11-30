import datetime as dt

from learncast.backends.base import NeedsAuth, QuotaExceeded
from learncast.models import EpisodeSpec, JobState
from learncast.store import utcnow


def spec(**kw):
    base = {"title": "IS-LM", "sources": {"urls": ["https://example.org/a"]}}
    base.update(kw)
    return EpisodeSpec.model_validate(base)


async def test_episode_runs_and_lands_as_audio(service, settings, notifier):
    job = service.create_episode(spec())
    ran = await service.run_once()
    assert ran.id == job.id and ran.state == JobState.done
    assert (settings.audio_dir / ran.audio_file).exists()
    assert ran.audio_file.endswith(".mp3") and ran.audio_mime == "audio/mpeg"
    assert notifier.ready == ["IS-LM"]


async def test_course_defaults_applied(service):
    job = service.create_episode(EpisodeSpec.model_validate({"title": "T", "sources": {"course": "makro-2"}}))
    assert job.spec.language == "de" and job.spec.audience == "BSc"


def test_unknown_course_rejected(service):
    import pytest

    with pytest.raises(ValueError):
        service.create_episode(EpisodeSpec.model_validate({"title": "T", "sources": {"course": "nope"}}))


async def test_series_schedules_spaced_recalls_and_exam_drill(service):
    exam = (utcnow() + dt.timedelta(days=20)).date()
    service.create_episode(spec(series="makro", exam_date=exam.isoformat(), must_cover=["A", "B"]))
    done = await service.run_once()
    reviews = [j for j in service.store.list(limit=50) if j.parent_id == done.id]
    types = sorted(j.spec.type.value for j in reviews)
    assert types == ["exam_drill", "recall", "recall"]
    recalls = sorted((j for j in reviews if j.spec.type.value == "recall"), key=lambda j: j.not_before)
    assert recalls[0].not_before - done.finished_at == dt.timedelta(days=1)
    assert recalls[1].not_before - done.finished_at == dt.timedelta(days=5)
    assert recalls[0].spec.sources.reuse_notebook == done.notebook_id
    assert all(not j.spec.schedule_reviews for j in reviews)
    # reviews are not due yet
    assert await service.run_once() is None


async def test_recall_does_not_schedule_more_reviews(service):
    service.create_episode(spec(type="recall", series="x"))
    done = await service.run_once()
    assert [j for j in service.store.list() if j.parent_id == done.id] == []


async def test_quota_blocks_and_counts(service, settings):
    settings.notebooklm.daily_audio_limit = 1
    service.create_episode(spec(title="one"))
    service.create_episode(spec(title="two"))
    assert (await service.run_once()).spec.title == "one"
    assert await service.run_once() is None
    q = service.quota()
    assert q["remaining"] == 0 and q["next_slot_at"] and q["queued"] == 1


async def test_quota_exceeded_from_backend_requeues(service, backend):
    backend.fail_with = QuotaExceeded("limit")
    job = service.create_episode(spec())
    await service.run_once()
    j = service.store.get(job.id)
    assert j.state == JobState.queued and j.not_before > utcnow() and j.attempts == 0
    assert service.quota()["remaining"] == 0


async def test_needs_auth_pauses_and_alerts_once(service, backend, notifier):
    backend.fail_with = NeedsAuth("expired")
    a = service.create_episode(spec(title="a"))
    service.create_episode(spec(title="b"))
    await service.run_once()
    await service.run_once()
    assert service.store.get(a.id).state == JobState.needs_auth
    assert len(notifier.alerts) == 1
    assert service.store.requeue_needs_auth() == 2


async def test_retryable_error_backs_off_then_fails(service, backend, notifier):
    backend.fail_with = RuntimeError("boom")
    job = service.create_episode(spec())
    for _ in range(3):
        j = service.store.get(job.id)
        j.not_before = utcnow()
        service.store.save(j)
        await service.run_once()
    j = service.store.get(job.id)
    assert j.state == JobState.failed and j.attempts == 3
    assert notifier.alerts and "failed" in notifier.alerts[0]


async def test_priority_requests_before_reviews(service):
    from learncast.service import PRIORITY_REVIEW

    service.store.add(spec(title="review"), priority=PRIORITY_REVIEW)
    service.create_episode(spec(title="request"))
    assert (await service.run_once()).spec.title == "request"


async def test_preview_flow(service, notifier):
    from learncast.models import EpisodeSpec

    sent = []

    async def message(text):
        sent.append(text)

    notifier.message = message
    job = service.create_episode(EpisodeSpec.model_validate(
        {"title": "Leitzins", "preview_sources": True, "sources": {"research": {"query": "Leitzins", "max_sources": 2}}}
    ))
    assert job.spec.sources.research.quality == "balanced"
    await service.run_once()
    j = service.store.get(job.id)
    assert j.state == JobState.awaiting_approval and sent and "Leitzins" in sent[0]
    assert service.quota()["used_last_24h"] == 0  # preview does not use audio quota
    assert [p.id for p in service.pending_previews()] == [job.id]
    import pytest
    with pytest.raises(ValueError):
        service.approve(job.id, [99])
    service.approve(job.id, [1, 3])
    j = service.store.get(job.id)
    assert j.approved and [c.idx for c in j.candidates if c.selected] == [1, 3]
    done = await service.run_once()
    assert done.state == JobState.done


async def test_preview_auto_approve(service):
    from learncast.models import EpisodeSpec

    job = service.create_episode(EpisodeSpec.model_validate(
        {"title": "X", "preview_sources": True, "sources": {"research": {"query": "abc"}}}
    ))
    await service.run_once()
    j = service.store.get(job.id)
    j.updated_at = utcnow() - dt.timedelta(hours=25)
    service.store._write(j, insert=False)
    await service._auto_approve()
    assert service.store.get(job.id).state == JobState.queued


async def test_existing_v010_database_is_migrated(tmp_path):
    import sqlite3

    from learncast.store import Store

    db = tmp_path / "old.sqlite3"
    con = sqlite3.connect(db)
    con.executescript("""CREATE TABLE jobs (id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL,
        priority INTEGER NOT NULL, not_before TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        started_at TEXT, finished_at TEXT, attempts INTEGER NOT NULL DEFAULT 0, error TEXT, parent_id TEXT,
        notebook_id TEXT, artifact_id TEXT, audio_file TEXT, audio_mime TEXT, audio_bytes INTEGER,
        companion_text TEXT, source_titles TEXT NOT NULL DEFAULT '[]', series TEXT);""")
    con.close()
    store = Store(db)
    job = store.add(spec())
    assert store.get(job.id).candidates == []
