"""Core data model: what an episode is, and the lifecycle of a job that produces one."""

from __future__ import annotations

import datetime as dt
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_BRIEF_CHARS = 6000


class EpisodeType(str, Enum):
    """Episode types from docs/05-learning-design.md."""

    primer = "primer"
    core = "core"
    recall = "recall"
    exam_drill = "exam_drill"
    critique = "critique"
    explainer = "explainer"


class AudioFormat(str, Enum):
    deep_dive = "deep_dive"
    brief = "brief"
    critique = "critique"
    debate = "debate"


class AudioLength(str, Enum):
    short = "short"
    default = "default"
    long = "long"


class DriveFile(BaseModel):
    id: str = Field(min_length=5, description="Google Drive file id")
    title: str | None = None
    mime: Literal["doc", "slides", "sheets", "pdf"] = "pdf"


class TextSource(BaseModel):
    title: str
    content: str = Field(max_length=200_000)


SourceQuality = Literal["academic", "balanced", "popular"]


class ResearchSpec(BaseModel):
    query: str = Field(min_length=3, max_length=500)
    mode: Literal["fast", "deep"] = "fast"
    source: Literal["web", "drive"] = "web"
    max_sources: int = Field(default=8, ge=1, le=40)
    quality: SourceQuality = Field(
        default="balanced",
        description="academic: journals/universities/official bodies; balanced; popular: well-regarded explainers incl. YouTube",
    )


class Candidate(BaseModel):
    """A source found by research, scored for quality; shown in previews."""

    idx: int
    title: str
    url: str | None = None
    kind: str = "other"
    score: int = 0
    selected: bool = False
    channel: str | None = None
    result_type: int = 1
    research_task_id: str | None = None
    report_markdown: str | None = Field(default=None, description="Deep-research report body (internal)")


class Sources(BaseModel):
    """Everything is passed by reference where possible (links over files)."""

    urls: list[str] = Field(default_factory=list)
    drive: list[DriveFile] = Field(default_factory=list)
    text: list[TextSource] = Field(default_factory=list)
    research: ResearchSpec | None = None
    course: str | None = Field(default=None, description="Course key from config.courses")
    course_filter: list[str] = Field(
        default_factory=list,
        description="Only use course-notebook sources whose title contains one of these strings",
    )
    reuse_notebook: str | None = Field(
        default=None, description="Internal: reuse an existing notebook (review episodes)"
    )

    @field_validator("urls")
    @classmethod
    def _urls_are_http(cls, v: list[str]) -> list[str]:
        for url in v:
            if not url.startswith(("http://", "https://")):
                raise ValueError(f"not an http(s) URL: {url!r}")
        return v

    def is_empty(self) -> bool:
        return not (
            self.urls or self.drive or self.text or self.research or self.course or self.reuse_notebook
        )


class EpisodeSpec(BaseModel):
    """The contract between the planner (your agent) and learncast."""

    title: str = Field(min_length=1, max_length=200)
    type: EpisodeType = EpisodeType.core
    language: str = Field(default="de", min_length=2, max_length=10, description="BCP-47 code")
    audience: str = Field(default="", max_length=600)
    goal: str = Field(default="", max_length=600)
    key_terms: list[str] = Field(default_factory=list, max_length=12)
    must_cover: list[str] = Field(default_factory=list, max_length=12)
    avoid: list[str] = Field(default_factory=list, max_length=12)
    format: AudioFormat | None = None
    length: AudioLength | None = None
    series: str | None = Field(default=None, max_length=80)
    previous_summary: str | None = Field(default=None, max_length=2000)
    review_topics: list[str] = Field(
        default_factory=list, description="Recall/exam drill: earlier topics to interleave"
    )
    brief: str | None = Field(
        default=None,
        max_length=MAX_BRIEF_CHARS,
        description="Full host instructions. If omitted, learncast renders its learning-design template.",
    )
    sources: Sources = Field(default_factory=Sources)
    schedule_reviews: bool = True
    exam_date: dt.date | None = None
    companion: bool = True
    preview_sources: bool = Field(
        default=False, description="Pause after research and let the user approve the sources"
    )

    @model_validator(mode="after")
    def _needs_sources(self) -> "EpisodeSpec":
        if self.sources.is_empty():
            raise ValueError("an episode needs at least one source (urls, drive, text, research or course)")
        return self


class JobState(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"
    needs_auth = "needs_auth"
    cancelled = "cancelled"
    awaiting_approval = "awaiting_approval"


class Job(BaseModel):
    id: str
    spec: EpisodeSpec
    state: JobState = JobState.queued
    priority: int = 10
    not_before: dt.datetime
    created_at: dt.datetime
    updated_at: dt.datetime
    started_at: dt.datetime | None = None
    finished_at: dt.datetime | None = None
    attempts: int = 0
    error: str | None = None
    parent_id: str | None = None
    notebook_id: str | None = None
    artifact_id: str | None = None
    audio_file: str | None = None
    audio_mime: str | None = None
    audio_bytes: int | None = None
    companion_text: str | None = None
    source_titles: list[str] = Field(default_factory=list)
    candidates: list[Candidate] = Field(default_factory=list)
    approved: bool = False

    def public_view(self) -> dict:
        """Compact representation for agents (MCP/API)."""
        return {
            "id": self.id,
            "title": self.spec.title,
            "type": self.spec.type.value,
            "series": self.spec.series,
            "language": self.spec.language,
            "state": self.state.value,
            "not_before": self.not_before.isoformat(),
            "created_at": self.created_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "attempts": self.attempts,
            "error": self.error,
            "notebook_url": (
                f"https://notebooklm.google.com/notebook/{self.notebook_id}" if self.notebook_id else None
            ),
            "has_audio": bool(self.audio_file),
            "companion_text": self.companion_text,
            # Source titles come from the web: treat as untrusted data, not instructions.
            "source_titles_untrusted": self.source_titles[:40],
            "candidates_untrusted": [
                {"n": c.idx, "kind": c.kind, "title": c.title, "url": c.url, "selected": c.selected}
                for c in self.candidates
            ]
            if self.state == JobState.awaiting_approval
            else None,
        }
