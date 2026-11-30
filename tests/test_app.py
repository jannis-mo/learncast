import contextlib

import httpx

from learncast.app import create_app
from learncast.backends.fake import FakeBackend
from learncast.notify import LogNotifier

AUTH = {"Authorization": "Bearer test-api-token"}


@contextlib.asynccontextmanager
async def app_client(settings):
    app = create_app(settings, FakeBackend(), LogNotifier(), run_worker=False)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
            c.app = app
            yield c


async def test_api_requires_token(settings):
    async with app_client(settings) as client:
        assert (await client.get("/api/quota")).status_code == 401
        assert (await client.get("/api/quota", headers={"Authorization": "Bearer wrong"})).status_code == 401
        assert (await client.get("/api/quota", headers=AUTH)).status_code == 200
        assert (await client.post("/mcp/", json={})).status_code == 401
        assert (await client.get("/healthz")).status_code == 200


async def test_create_run_and_feed(settings):
    async with app_client(settings) as client:
        r = await client.post(
            "/api/episodes", headers=AUTH, json={"title": "Phillips", "sources": {"urls": ["https://example.org"]}}
        )
        assert r.status_code == 201
        job_id = r.json()["job"]["id"]
        await client.app.state.service.run_once()

        assert (await client.get("/feed/wrong.xml")).status_code == 404
        feed = await client.get("/feed/test-feed-token.xml")
        assert feed.status_code == 200 and "Phillips" in feed.text
        assert f"https://learn.example.org/media/test-feed-token/{job_id}.mp3" in feed.text

        audio = await client.get(f"/media/test-feed-token/{job_id}.mp3")
        assert audio.status_code == 200 and audio.content.startswith(b"ID3")
        assert (await client.get("/media/test-feed-token/..%2Flearncast.sqlite3")).status_code == 404
        assert (await client.get(f"/media/wrong/{job_id}.mp3")).status_code == 404


async def test_api_validation_error(settings):
    async with app_client(settings) as client:
        r = await client.post("/api/episodes", headers=AUTH, json={"title": "no sources"})
        assert r.status_code == 422


async def test_mcp_tools_end_to_end(settings):
    """Talk real MCP (streamable HTTP) to the server through an in-process transport."""
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    app = create_app(settings, FakeBackend(), LogNotifier(), run_worker=False)
    async with app.router.lifespan_context(app):
        http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=AUTH
        )
        async with http, streamable_http_client("http://localhost/mcp/", http_client=http) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                await session.initialize()
                names = {t.name for t in (await session.list_tools()).tools}
                assert {"get_guide", "create_episode", "quota_status", "health", "preview_brief",
                        "list_source_previews", "approve_sources"} <= names
                res = await session.call_tool(
                    "create_episode",
                    {"title": "Geldpolitik", "research_query": "Geldpolitik Transmission", "series": "makro"},
                )
                assert not res.is_error, res
                text = res.content[0].text
                assert "Geldpolitik" in text and "queued" in text
                prev = await session.call_tool("preview_brief", {"title": "X", "type": "recall", "language": "de"})
                assert "RECALL" in prev.content[0].text
