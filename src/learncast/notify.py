"""Notifiers: tell the user an episode is ready (or that something needs attention)."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Protocol

import httpx

from .config import Settings

log = logging.getLogger(__name__)


class Notifier(Protocol):
    async def episode_ready(self, title: str, audio: Path | None, mime: str | None, text: str, link: str | None) -> None: ...

    async def alert(self, text: str) -> None: ...

    async def message(self, text: str) -> None: ...


class LogNotifier:
    async def episode_ready(self, title, audio, mime, text, link) -> None:
        log.info("episode ready: %s (%s)", title, link or audio)

    async def alert(self, text: str) -> None:
        log.warning("alert: %s", text)

    async def message(self, text: str) -> None:
        log.info("message: %s", text)


class TelegramNotifier:
    """Sends via the Telegram Bot API. Works with a bot that another program (e.g. Hermes)
    is polling: sending does not interfere with getUpdates."""

    def __init__(self, token: str, chat_id: str, max_upload_mb: int = 48, thread_id: str | None = None):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id
        self.thread_id = thread_id
        self.max_bytes = max_upload_mb * 1024 * 1024

    def _common(self) -> dict:
        d = {"chat_id": self.chat_id}
        if self.thread_id:
            d["message_thread_id"] = self.thread_id
        return d

    async def _send_text(self, client: httpx.AsyncClient, text: str) -> None:
        for chunk in _chunks(text, 4000):
            r = await client.post(f"{self.base}/sendMessage", data={**self._common(), "text": chunk})
            r.raise_for_status()

    async def episode_ready(self, title, audio, mime, text, link) -> None:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, write=600.0)) as client:
            sent_audio = False
            if audio and audio.exists() and audio.stat().st_size <= self.max_bytes:
                with audio.open("rb") as fh:
                    r = await client.post(
                        f"{self.base}/sendAudio",
                        data={**self._common(), "title": title[:64], "caption": f"🎧 {title}"[:1024]},
                        files={"audio": (audio.name, fh, mime or "audio/mpeg")},
                    )
                if r.is_success:
                    sent_audio = True
                else:
                    log.warning("telegram sendAudio failed: %s %s", r.status_code, r.text[:300])
            header = f"🎧 {title}" if not sent_audio else ""
            if not sent_audio and link:
                header += f"\n{link}"
            body = "\n\n".join(p for p in [header.strip(), text.strip()] if p)
            if body:
                await self._send_text(client, body)

    async def alert(self, text: str) -> None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await self._send_text(client, f"⚠️ learncast: {text}")

    async def message(self, text: str) -> None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await self._send_text(client, text)


class NtfyNotifier:
    def __init__(self, url: str):
        self.url = url

    async def episode_ready(self, title, audio, mime, text, link) -> None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = {"Title": f"Episode ready: {title}"[:200]}
            if link:
                headers["Click"] = link
            await client.post(self.url, content=(text or title).encode(), headers=headers)

    async def alert(self, text: str) -> None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.post(self.url, content=text.encode(), headers={"Title": "learncast", "Priority": "high"})

    async def message(self, text: str) -> None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.post(self.url, content=text.encode(), headers={"Title": "learncast"})


def _chunks(text: str, size: int) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] or [""]


def build_notifier(settings: Settings) -> Notifier:
    kind = settings.notify.kind
    if kind == "telegram":
        token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if not (token and chat):
            raise RuntimeError("notify.kind=telegram needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID")
        return TelegramNotifier(token, chat, settings.notify.max_upload_mb, os.environ.get("TELEGRAM_THREAD_ID"))
    if kind == "ntfy":
        url = os.environ.get("NTFY_URL")
        if not url:
            raise RuntimeError("notify.kind=ntfy needs NTFY_URL")
        return NtfyNotifier(url)
    return LogNotifier()
