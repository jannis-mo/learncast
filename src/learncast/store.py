"""SQLite job store. One small file, no server, easy to back up."""

from __future__ import annotations

import datetime as dt
import json
import sqlite3
import threading
import uuid
from pathlib import Path

from .models import Candidate, EpisodeSpec, Job, JobState

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    spec TEXT NOT NULL,
    state TEXT NOT NULL,
    priority INTEGER NOT NULL,
    not_before TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    parent_id TEXT,
    notebook_id TEXT,
    artifact_id TEXT,
    audio_file TEXT,
    audio_mime TEXT,
    audio_bytes INTEGER,
    companion_text TEXT,
    source_titles TEXT NOT NULL DEFAULT '[]',
    series TEXT,
    candidates TEXT NOT NULL DEFAULT '[]',
    approved INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS jobs_due ON jobs(state, not_before);
CREATE INDEX IF NOT EXISTS jobs_series ON jobs(series);
CREATE TABLE IF NOT EXISTS generations (
    at TEXT NOT NULL,
    job_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_COLUMNS = [
    "id", "spec", "state", "priority", "not_before", "created_at", "updated_at", "started_at",
    "finished_at", "attempts", "error", "parent_id", "notebook_id", "artifact_id", "audio_file",
    "audio_mime", "audio_bytes", "companion_text", "source_titles", "series", "candidates", "approved",
]

# Columns added after v0.1.0; created on startup for existing databases.
_MIGRATIONS = {
    "candidates": "ALTER TABLE jobs ADD COLUMN candidates TEXT NOT NULL DEFAULT '[]'",
    "approved": "ALTER TABLE jobs ADD COLUMN approved INTEGER NOT NULL DEFAULT 0",
}


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def _ts(value: dt.datetime | None) -> str | None:
    return value.isoformat() if value else None


def _parse_ts(value: str | None) -> dt.datetime | None:
    return dt.datetime.fromisoformat(value) if value else None


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        existing = {r["name"] for r in self._conn.execute("PRAGMA table_info(jobs)")}
        for col, ddl in _MIGRATIONS.items():
            if col not in existing:
                self._conn.execute(ddl)
        self._lock = threading.Lock()

    def close(self) -> None:
        self._conn.close()

    # --- jobs ------------------------------------------------------------------------
    def add(
        self,
        spec: EpisodeSpec,
        *,
        priority: int = 10,
        not_before: dt.datetime | None = None,
        parent_id: str | None = None,
    ) -> Job:
        now = utcnow()
        job = Job(
            id=uuid.uuid4().hex[:12],
            spec=spec,
            priority=priority,
            not_before=not_before or now,
            created_at=now,
            updated_at=now,
            parent_id=parent_id,
        )
        self._write(job, insert=True)
        return job

    def save(self, job: Job) -> Job:
        job.updated_at = utcnow()
        self._write(job, insert=False)
        return job

    def _write(self, job: Job, *, insert: bool) -> None:
        row = {
            "id": job.id,
            "spec": job.spec.model_dump_json(),
            "state": job.state.value,
            "priority": job.priority,
            "not_before": _ts(job.not_before),
            "created_at": _ts(job.created_at),
            "updated_at": _ts(job.updated_at),
            "started_at": _ts(job.started_at),
            "finished_at": _ts(job.finished_at),
            "attempts": job.attempts,
            "error": job.error,
            "parent_id": job.parent_id,
            "notebook_id": job.notebook_id,
            "artifact_id": job.artifact_id,
            "audio_file": job.audio_file,
            "audio_mime": job.audio_mime,
            "audio_bytes": job.audio_bytes,
            "companion_text": job.companion_text,
            "source_titles": json.dumps(job.source_titles),
            "series": job.spec.series,
            "candidates": json.dumps([c.model_dump() for c in job.candidates]),
            "approved": int(job.approved),
        }
        with self._lock:
            if insert:
                cols = ", ".join(_COLUMNS)
                marks = ", ".join(f":{c}" for c in _COLUMNS)
                self._conn.execute(f"INSERT INTO jobs ({cols}) VALUES ({marks})", row)
            else:
                sets = ", ".join(f"{c} = :{c}" for c in _COLUMNS if c != "id")
                self._conn.execute(f"UPDATE jobs SET {sets} WHERE id = :id", row)

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> Job:
        return Job(
            id=row["id"],
            spec=EpisodeSpec.model_validate_json(row["spec"]),
            state=JobState(row["state"]),
            priority=row["priority"],
            not_before=_parse_ts(row["not_before"]),
            created_at=_parse_ts(row["created_at"]),
            updated_at=_parse_ts(row["updated_at"]),
            started_at=_parse_ts(row["started_at"]),
            finished_at=_parse_ts(row["finished_at"]),
            attempts=row["attempts"],
            error=row["error"],
            parent_id=row["parent_id"],
            notebook_id=row["notebook_id"],
            artifact_id=row["artifact_id"],
            audio_file=row["audio_file"],
            audio_mime=row["audio_mime"],
            audio_bytes=row["audio_bytes"],
            companion_text=row["companion_text"],
            source_titles=json.loads(row["source_titles"] or "[]"),
            candidates=[Candidate.model_validate(c) for c in json.loads(row["candidates"] or "[]")],
            approved=bool(row["approved"]),
        )

    def get(self, job_id: str) -> Job | None:
        row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return self._row_to_job(row) if row else None

    def list(self, *, limit: int = 20, series: str | None = None, states: list[JobState] | None = None) -> list[Job]:
        q = "SELECT * FROM jobs"
        where, args = [], []
        if series:
            where.append("series = ?")
            args.append(series)
        if states:
            where.append(f"state IN ({', '.join('?' for _ in states)})")
            args.extend(s.value for s in states)
        if where:
            q += " WHERE " + " AND ".join(where)
        q += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        return [self._row_to_job(r) for r in self._conn.execute(q, args).fetchall()]

    def next_due(self, now: dt.datetime | None = None) -> Job | None:
        now = now or utcnow()
        row = self._conn.execute(
            "SELECT * FROM jobs WHERE state = ? AND not_before <= ? "
            "ORDER BY priority DESC, not_before ASC, created_at ASC LIMIT 1",
            (JobState.queued.value, _ts(now)),
        ).fetchone()
        return self._row_to_job(row) if row else None

    def due_jobs(self, now: dt.datetime | None = None, limit: int = 50) -> list[Job]:
        now = now or utcnow()
        rows = self._conn.execute(
            "SELECT * FROM jobs WHERE state = ? AND not_before <= ? "
            "ORDER BY priority DESC, not_before ASC, created_at ASC LIMIT ?",
            (JobState.queued.value, _ts(now), limit),
        ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def reset_running(self) -> int:
        """After a crash/restart, put interrupted jobs back in the queue."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE jobs SET state = ? WHERE state = ?", (JobState.queued.value, JobState.running.value)
            )
        return cur.rowcount

    def requeue_needs_auth(self) -> int:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE jobs SET state = ?, error = NULL WHERE state = ?",
                (JobState.queued.value, JobState.needs_auth.value),
            )
        return cur.rowcount

    def series_done(self, series: str) -> list[Job]:
        rows = self._conn.execute(
            "SELECT * FROM jobs WHERE series = ? AND state = ? ORDER BY finished_at ASC",
            (series, JobState.done.value),
        ).fetchall()
        return [self._row_to_job(r) for r in rows]

    def series_has_type(self, series: str, type_value: str) -> bool:
        for row in self._conn.execute(
            "SELECT spec FROM jobs WHERE series = ? AND state != ?", (series, JobState.cancelled.value)
        ):
            if json.loads(row["spec"]).get("type") == type_value:
                return True
        return False

    def finished_with_audio(self, *, limit: int = 200, series: str | None = None) -> list[Job]:
        q = "SELECT * FROM jobs WHERE state = ? AND audio_file IS NOT NULL"
        args: list = [JobState.done.value]
        if series:
            q += " AND series = ?"
            args.append(series)
        q += " ORDER BY finished_at DESC LIMIT ?"
        args.append(limit)
        return [self._row_to_job(r) for r in self._conn.execute(q, args).fetchall()]

    # --- quota ---------------------------------------------------------------------
    def record_generation(self, job_id: str, at: dt.datetime | None = None) -> None:
        with self._lock:
            self._conn.execute("INSERT INTO generations (at, job_id) VALUES (?, ?)", (_ts(at or utcnow()), job_id))

    def generations_since(self, since: dt.datetime) -> int:
        row = self._conn.execute("SELECT COUNT(*) AS n FROM generations WHERE at >= ?", (_ts(since),)).fetchone()
        return int(row["n"])

    def oldest_generation_since(self, since: dt.datetime) -> dt.datetime | None:
        row = self._conn.execute(
            "SELECT MIN(at) AS t FROM generations WHERE at >= ?", (_ts(since),)
        ).fetchone()
        return _parse_ts(row["t"]) if row and row["t"] else None

    # --- kv ------------------------------------------------------------------------
    def kv_get(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def kv_set(self, key: str, value: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
