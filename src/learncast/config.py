"""Configuration: non-secret settings from YAML, secrets only from environment variables."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field


class Course(BaseModel):
    title: str
    notebook_id: str | None = Field(
        default=None, description="Persistent NotebookLM notebook holding this course's Drive files"
    )
    language: str | None = None
    audience: str | None = None


class NotebookLMSettings(BaseModel):
    storage_path: Path = Path("/secrets/storage_state.json")
    expected_account: str | None = Field(
        default=None,
        description="Refuse to run if the logged-in Google account differs (protects your main account)",
    )
    daily_audio_limit: int = Field(default=3, ge=1, le=500)
    generation_timeout_seconds: int = Field(default=1800, ge=60)
    source_timeout_seconds: int = Field(default=300, ge=30)
    keep_notebooks: bool = True
    notebook_title_prefix: str = "learncast · "


class Defaults(BaseModel):
    language: str = "de"
    audience: str = ""


class Reviews(BaseModel):
    enabled: bool = True
    offsets_days: list[int] = Field(default_factory=lambda: [1, 5])
    exam_drill_days_before: int = 2


class SourcePolicy(BaseModel):
    """User extensions to the built-in quality lists (learncast.quality)."""

    preferred_domains: list[str] = Field(default_factory=list, description="Treated like academic sources")
    blocked_domains: list[str] = Field(default_factory=list)
    trusted_youtube_channels: list[str] = Field(default_factory=list)
    default_quality: str = "balanced"
    preview_auto_approve_hours: int = Field(
        default=24, ge=0, description="Continue with the default selection after N hours (0 = wait forever)"
    )


class NotifySettings(BaseModel):
    kind: Literal["telegram", "ntfy", "log"] = "log"
    max_upload_mb: int = 48


class McpSettings(BaseModel):
    allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*", "learncast", "learncast:*"]
    )


class Settings(BaseModel):
    public_base_url: str = "http://localhost:8080"
    data_dir: Path = Path("/data")
    listen_host: str = "0.0.0.0"
    listen_port: int = 8080
    backend: Literal["notebooklm", "fake"] = "notebooklm"
    worker_poll_seconds: int = 30
    feed_title: str = "learncast"
    notebooklm: NotebookLMSettings = Field(default_factory=NotebookLMSettings)
    defaults: Defaults = Field(default_factory=Defaults)
    reviews: Reviews = Field(default_factory=Reviews)
    courses: dict[str, Course] = Field(default_factory=dict)
    sources: SourcePolicy = Field(default_factory=SourcePolicy)
    notify: NotifySettings = Field(default_factory=NotifySettings)
    mcp: McpSettings = Field(default_factory=McpSettings)

    # --- secrets: environment only, never in YAML ---
    @property
    def api_token(self) -> str | None:
        return os.environ.get("LEARNCAST_API_TOKEN") or None

    @property
    def feed_token(self) -> str | None:
        return os.environ.get("LEARNCAST_FEED_TOKEN") or None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "learncast.sqlite3"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"


def load_settings(path: str | Path | None = None) -> Settings:
    path = path or os.environ.get("LEARNCAST_CONFIG")
    raw: dict = {}
    if path:
        p = Path(path)
        if p.exists():
            raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        else:
            raise FileNotFoundError(f"config file not found: {p}")
    settings = Settings.model_validate(raw)
    if os.environ.get("LEARNCAST_BACKEND"):
        settings.backend = os.environ["LEARNCAST_BACKEND"]  # type: ignore[assignment]
    if os.environ.get("LEARNCAST_DATA_DIR"):
        settings.data_dir = Path(os.environ["LEARNCAST_DATA_DIR"])
    return settings
