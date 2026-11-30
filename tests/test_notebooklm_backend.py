"""Exercise the NotebookLM pipeline logic against an in-memory stand-in for notebooklm-py."""

from types import SimpleNamespace

import pytest

from learncast.backends.base import NeedsAuth, PermanentError, QuotaExceeded
from learncast.backends.notebooklm_backend import NotebookLMBackend
from learncast.models import EpisodeSpec, Job
from learncast.store import utcnow


class FakeStatus(SimpleNamespace):
    is_rate_limited = False
    is_failed = False
    is_complete = True
    error = None
    error_code = None
    status = "completed"


class FakeClient:
    def __init__(self, email="bot@example.com", rate_limited=False):
        self.email = email
        self.rate_limited = rate_limited
        self.sources_by_nb = {"nb-course": [SimpleNamespace(id="c1", title="Kapitel 4 IS-LM"),
                                            SimpleNamespace(id="c2", title="Kapitel 5 Phillips")]}
        self.generate_kwargs = None
        self.research_queries = []
        self.research_results = [
            SimpleNamespace(url=f"https://x{i}.example/a", title=f"web {i}", result_type=1) for i in range(12)
        ]
        outer = self

        class Notebooks:
            async def create(self, title):
                outer.sources_by_nb["nb-new"] = []
                return SimpleNamespace(id="nb-new")

        class Sources:
            async def list(self, nb):
                return list(outer.sources_by_nb.get(nb, []))

            async def add_url(self, nb, url):
                s = SimpleNamespace(id=f"u{len(outer.sources_by_nb[nb])}", title=url)
                outer.sources_by_nb[nb].append(s)
                return s

            async def add_drive(self, nb, fid, title, mime):
                s = SimpleNamespace(id=f"d-{fid}", title=title)
                outer.sources_by_nb[nb].append(s)
                return s

            async def add_text(self, nb, title, content):
                s = SimpleNamespace(id=f"t{len(outer.sources_by_nb[nb])}", title=title)
                outer.sources_by_nb[nb].append(s)
                return s

            async def copy(self, nb, ids, target):
                out = []
                for i in ids:
                    s = SimpleNamespace(id=f"copy-{i}", title=f"copy {i}")
                    outer.sources_by_nb[target].append(s)
                    out.append(SimpleNamespace(original_id=i, source=s))
                return out

            async def wait_all_until_ready(self, nb, ids, timeout):
                return [SimpleNamespace(id=i) for i in ids]

        class Research:
            async def start(self, nb, query, source, mode):
                outer.research_queries.append(query)
                return SimpleNamespace(task_id="r1")

            async def wait_for_completion(self, nb, task_id, timeout):
                return SimpleNamespace(
                    task_id="r1",
                    hint="",
                    sources=outer.research_results,
                )

            async def import_sources(self, nb, task_id, picked):
                res = []
                outer.imported = list(picked)
                for s in picked:
                    title = s["title"] if isinstance(s, dict) else s.title
                    src = SimpleNamespace(id=f"r-{title}", title=title)
                    outer.sources_by_nb[nb].append(src)
                    res.append({"id": src.id, "title": title})
                return res

        class Artifacts:
            async def generate_audio(self, nb, **kw):
                outer.generate_kwargs = {"nb": nb, **kw}
                return FakeStatus(task_id="a1", is_rate_limited=outer.rate_limited)

            async def wait_for_completion(self, nb, task_id, timeout, max_interval):
                return FakeStatus(task_id=task_id)

            async def download_audio(self, nb, path, artifact_id=None):
                open(path, "wb").write(b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 100)
                return path

        class Chat:
            async def ask(self, nb, q, source_ids=None):
                return SimpleNamespace(answer="• Punkt 1")

        self.notebooks, self.sources, self.research = Notebooks(), Sources(), Research()
        self.artifacts, self.chat = Artifacts(), Chat()

    async def get_account_email(self):
        return self.email

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


def make_job(**kw):
    spec = EpisodeSpec.model_validate({"title": "IS-LM", "language": "de", **kw})
    now = utcnow()
    return Job(id="abcdef123456", spec=spec, not_before=now, created_at=now, updated_at=now)


@pytest.fixture
def backend(settings):
    settings.notebooklm.expected_account = "bot@example.com"
    b = NotebookLMBackend(settings)
    b.fake = FakeClient()
    b._client = lambda: b.fake
    return b


async def noop(_):
    return None


async def test_course_notebook_with_filter(backend, tmp_path):
    job = make_job(sources={"course": "makro-2", "course_filter": ["kapitel 4"]})
    res = await backend.produce(job, "BRIEF", tmp_path, noop)
    kw = backend.fake.generate_kwargs
    assert kw["nb"] == "nb-course" and kw["source_ids"] == ["c1"]
    assert kw["instructions"] == "BRIEF" and kw["language"] == "de"
    assert kw["audio_format"].name == "DEEP_DIVE" and kw["audio_length"].name == "DEFAULT"
    assert res.source_titles == ["Kapitel 4 IS-LM"] and res.companion_text == "• Punkt 1"
    assert res.audio_path.exists()


async def test_filter_without_match_is_permanent(backend, tmp_path):
    job = make_job(sources={"course": "makro-2", "course_filter": ["kapitel 9"]})
    with pytest.raises(PermanentError):
        await backend.produce(job, "B", tmp_path, noop)


async def test_new_notebook_with_urls_drive_research(backend, tmp_path):
    job = make_job(
        type="recall",
        sources={
            "urls": ["https://example.org/a"],
            "drive": [{"id": "FILE12345", "mime": "pdf"}],
            "research": {"query": "IS-LM Modell", "max_sources": 3},
        },
    )
    await backend.produce(job, "B", tmp_path, noop)
    kw = backend.fake.generate_kwargs
    assert kw["nb"] == "nb-new" and kw["source_ids"] is None
    assert kw["audio_format"].name == "BRIEF" and kw["audio_length"].name == "SHORT"
    titles = [s.title for s in backend.fake.sources_by_nb["nb-new"]]
    assert sum(t.startswith("web ") for t in titles) == 3  # max_sources honoured
    assert job.notebook_id == "nb-new"


async def test_course_plus_extras_copies_into_new_notebook(backend, tmp_path):
    job = make_job(sources={"course": "makro-2", "course_filter": ["Phillips"], "urls": ["https://example.org/b"]})
    await backend.produce(job, "B", tmp_path, noop)
    ids = [s.id for s in backend.fake.sources_by_nb["nb-new"]]
    assert "copy-c2" in ids and "copy-c1" not in ids


async def test_wrong_account_refused(backend, tmp_path):
    backend.fake.email = "main@example.com"
    with pytest.raises(NeedsAuth):
        await backend.produce(make_job(sources={"course": "makro-2"}), "B", tmp_path, noop)


async def test_rate_limit_maps_to_quota(backend, tmp_path):
    backend.fake.rate_limited = True
    with pytest.raises(QuotaExceeded):
        await backend.produce(make_job(sources={"course": "makro-2"}), "B", tmp_path, noop)


async def test_academic_quality_ranks_and_blocks(backend, tmp_path):
    backend.fake.research_results = [
        SimpleNamespace(url="https://www.quora.com/q", title="quora", result_type=1),
        SimpleNamespace(url="https://seo.example/top10", title="seo", result_type=1),
        SimpleNamespace(url="https://www.snb.ch/x", title="snb", result_type=1),
        SimpleNamespace(url="https://de.wikipedia.org/wiki/X", title="wiki", result_type=1),
        SimpleNamespace(url="https://www.sciencedirect.com/x", title="paper", result_type=1),
    ]
    job = make_job(sources={"research": {"query": "Leitzins", "quality": "academic", "max_sources": 2}})
    await backend.produce(job, "B", tmp_path, noop)
    assert "wissenschaftliche Quellen" in backend.fake.research_queries[0]
    imported = [d["title"] for d in backend.fake.imported]
    assert imported == ["paper", "snb"]


async def test_preview_candidates_then_import_approved(backend, tmp_path):
    job = make_job(sources={"research": {"query": "Leitzins", "max_sources": 3}}, preview_sources=True)
    nb, cands = await backend.find_candidates(job, noop)
    assert nb == "nb-new" and len(cands) == 12 and sum(c.selected for c in cands) == 3
    for c in cands:
        c.selected = c.idx in (5, 7)
    job.candidates, job.approved = cands, True
    backend.fake.research_queries.clear()
    await backend.produce(job, "B", tmp_path, noop)
    assert backend.fake.research_queries == []  # no second research run
    assert len(backend.fake.imported) == 2
