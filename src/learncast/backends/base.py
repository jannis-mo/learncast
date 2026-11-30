"""Backend interface. The NotebookLM integration is unofficial, so it sits behind this seam."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable, Protocol

from ..models import Job

ProgressFn = Callable[[str], Awaitable[None] | None]


class BackendError(Exception):
    """Generic, retryable failure."""


class NeedsAuth(BackendError):
    """Google session expired or wrong account: a human has to re-login."""


class QuotaExceeded(BackendError):
    """NotebookLM refused because of the daily limit."""


class PermanentError(BackendError):
    """Retrying will not help (bad input, inaccessible sources, ...)."""


@dataclass
class EpisodeResult:
    notebook_id: str
    artifact_id: str | None
    audio_path: Path
    audio_mime: str
    companion_text: str | None = None
    source_titles: list[str] = field(default_factory=list)


@dataclass
class HealthReport:
    ok: bool
    account: str | None = None
    detail: str = ""


class Backend(Protocol):
    async def produce(self, job: Job, brief: str, out_dir: Path, progress: ProgressFn) -> EpisodeResult: ...

    async def health(self) -> HealthReport: ...


def sniff_audio(path: Path) -> tuple[str, str]:
    """Return (mime, extension) from magic bytes; NotebookLM serves MP4/M4A or MP3."""
    head = path.read_bytes()[:12]
    if len(head) >= 8 and head[4:8] == b"ftyp":
        return "audio/mp4", ".m4a"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "audio/mpeg", ".mp3"
    if head.startswith(b"OggS"):
        return "audio/ogg", ".ogg"
    if head.startswith(b"RIFF"):
        return "audio/wav", ".wav"
    return "application/octet-stream", ".bin"
