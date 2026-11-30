"""Command line: serve, doctor, make, brief."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path

import yaml

from .briefs import render_brief
from .config import Settings, load_settings
from .models import EpisodeSpec


def _backend(settings: Settings):
    if settings.backend == "fake":
        from .backends.fake import FakeBackend

        return FakeBackend()
    from .backends.notebooklm_backend import NotebookLMBackend

    return NotebookLMBackend(settings)


def _load_spec(path: str) -> EpisodeSpec:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    return EpisodeSpec.model_validate(yaml.safe_load(text))


def cmd_serve(args, settings: Settings) -> int:
    import uvicorn

    from .app import create_app
    from .notify import build_notifier

    if not settings.api_token:
        print("LEARNCAST_API_TOKEN is not set; refusing to start without API auth.", file=sys.stderr)
        return 2
    if not settings.feed_token:
        print("warning: LEARNCAST_FEED_TOKEN not set; the podcast feed is disabled.", file=sys.stderr)
    app = create_app(settings, _backend(settings), build_notifier(settings))
    uvicorn.run(app, host=settings.listen_host, port=settings.listen_port, log_level="info", proxy_headers=True)
    return 0


def cmd_brief(args, settings: Settings) -> int:
    spec = _load_spec(args.spec)
    print(render_brief(spec))
    return 0


def cmd_make(args, settings: Settings) -> int:
    """Run one episode end-to-end in the foreground (Phase 0 test, no server needed)."""
    from .notify import LogNotifier, build_notifier
    from .service import Service
    from .store import Store

    spec = _load_spec(args.spec)
    store = Store(settings.db_path)
    notifier = build_notifier(settings) if args.notify else LogNotifier()
    service = Service(settings, store, _backend(settings), notifier)
    job = service.create_episode(spec)
    print(f"queued {job.id}; generating now (this can take 5-20 minutes)…", file=sys.stderr)

    async def run() -> None:
        # Retries with short backoff are skipped here: one attempt, report the result.
        current = store.get(job.id)
        if current and current.state.value == "queued":
            await service._run(current)

    asyncio.run(run())
    final = store.get(job.id)
    print(json.dumps(final.public_view(), indent=2, ensure_ascii=False))
    if final.audio_file:
        print(f"audio: {settings.audio_dir / final.audio_file}", file=sys.stderr)
    return 0 if final.state.value == "done" else 1


def cmd_doctor(args, settings: Settings) -> int:
    """Check the Google session, the account, and (optionally) access to one Drive file."""

    async def run() -> int:
        backend = _backend(settings)
        report = await backend.health()
        print(f"login ok: {report.ok}\naccount: {report.account}\ndetail:  {report.detail}")
        if not report.ok or not args.drive_file or settings.backend == "fake":
            return 0 if report.ok else 1
        from notebooklm import NotebookLMClient

        mime = {
            "doc": "application/vnd.google-apps.document",
            "slides": "application/vnd.google-apps.presentation",
            "sheets": "application/vnd.google-apps.spreadsheet",
            "pdf": "application/pdf",
        }[args.mime]
        async with NotebookLMClient.from_storage(str(settings.notebooklm.storage_path)) as client:
            nb = await client.notebooks.create("learncast doctor (safe to delete)")
            try:
                src = await client.sources.add_drive(nb.id, args.drive_file, "doctor test", mime)
                results = await client.sources.wait_all_until_ready(nb.id, [src.id], timeout=180)
                fresh = await client.sources.get(nb.id, src.id)
                ok = not isinstance(results[0], Exception)
                print(f"drive file readable: {ok}\ndrive status: {fresh.drive_status}\ntitle: {fresh.title}")
                if not ok:
                    print(f"error: {results[0]}")
                return 0 if ok else 1
            finally:
                if not args.keep:
                    await client.notebooks.delete(nb.id)

    return asyncio.run(run())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="learncast")
    parser.add_argument("--config", help="YAML config (default: $LEARNCAST_CONFIG)")
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("serve", help="run the MCP/API server and background worker")

    p = sub.add_parser("brief", help="print the host instructions for a spec file")
    p.add_argument("spec", help="EpisodeSpec YAML file, or - for stdin")

    p = sub.add_parser("make", help="generate one episode now (foreground)")
    p.add_argument("spec", help="EpisodeSpec YAML file, or - for stdin")
    p.add_argument("--notify", action="store_true", help="also send the configured notification")

    p = sub.add_parser("doctor", help="check login, account and Drive access")
    p.add_argument("--drive-file", help="a Drive file id to test access with")
    p.add_argument("--mime", choices=["doc", "slides", "sheets", "pdf"], default="pdf")
    p.add_argument("--keep", action="store_true", help="keep the temporary test notebook")

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = load_settings(args.config)
    return {"serve": cmd_serve, "brief": cmd_brief, "make": cmd_make, "doctor": cmd_doctor}[args.cmd](args, settings)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
