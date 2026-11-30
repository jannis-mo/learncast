import pytest

from learncast.backends.fake import FakeBackend
from learncast.config import Course, Settings
from learncast.notify import LogNotifier
from learncast.service import Service
from learncast.store import Store


class RecordingNotifier(LogNotifier):
    async def message(self, text: str) -> None:
        self.messages.append(text)

    def __init__(self):
        self.ready: list[str] = []
        self.alerts: list[str] = []
        self.messages: list[str] = []

    async def episode_ready(self, title, audio, mime, text, link) -> None:
        self.ready.append(title)

    async def alert(self, text: str) -> None:
        self.alerts.append(text)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("LEARNCAST_API_TOKEN", "test-api-token")
    monkeypatch.setenv("LEARNCAST_FEED_TOKEN", "test-feed-token")
    return Settings(
        data_dir=tmp_path,
        backend="fake",
        public_base_url="https://learn.example.org",
        courses={"makro-2": Course(title="Makro II", notebook_id="nb-course", language="de", audience="BSc")},
    )


@pytest.fixture
def notifier():
    return RecordingNotifier()


@pytest.fixture
def backend():
    return FakeBackend()


@pytest.fixture
def service(settings, backend, notifier):
    store = Store(settings.db_path)
    yield Service(settings, store, backend, notifier)
    store.close()
