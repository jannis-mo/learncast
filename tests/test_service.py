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
