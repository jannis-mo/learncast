# Self-hosting learncast

learncast never runs anywhere on your behalf. You deploy your own instance and connect
your own agent. It contains no LLM and no API keys.

## What you need
- A machine with Docker that stays on (VPS, home server, NAS).
- A **dedicated Google account** for NotebookLM (recommended; see "Security").
- A reverse proxy with TLS if you want the podcast feed on your phone.
- Optional: an MCP-capable agent (Hermes, Claude Desktop/Code, Codex, ...) and a Telegram bot.

## 1. Log in to NotebookLM (on a computer with a browser)
The NotebookLM session is created once on your own computer, then copied to the server.
```bash
pipx install "notebooklm-py[browser]"      # or: uv tool install "notebooklm-py[browser]"
notebooklm login                             # sign in with the DEDICATED account
notebooklm auth check --test
```
This writes `storage_state.json` (by default under `~/.notebooklm/`). Copy it to the
server's `secrets/` directory with mode `600`. It is a login session for that Google
account; treat it like a password.

Sessions expire eventually. learncast then pauses jobs (`needs_auth`) and notifies you.
Repeat this step and call the `health` tool (or restart). Jobs resume.

## 2. Configure
```bash
cp config.example.yaml config.yaml          # edit: public_base_url, expected_account, limits, courses
cp .env.example .env && chmod 600 .env      # fill tokens: openssl rand -hex 32
mkdir -p data secrets && cp ~/.notebooklm/storage_state.json secrets/ && chmod 600 secrets/*
```
- `expected_account` makes learncast refuse to run if the session belongs to another
  Google account. Set it.
- `daily_audio_limit`: stay a bit under your plan's limit.
- Courses: create one notebook per course in the NotebookLM app, add your Drive files there
  (they stay in sync), and put the notebook id (from its URL) into `courses`.

## 3. Run
```bash
docker compose -f compose.example.yaml up -d
docker compose -f compose.example.yaml exec learncast learncast doctor
docker compose -f compose.example.yaml exec learncast learncast doctor --drive-file <FILE_ID> --mime pdf
```
`doctor` checks the login and account and, optionally, whether a Drive file is readable.
It creates a temporary notebook and deletes it again.

## 4. Expose only the feed
Publicly reachable: `GET /feed/<LEARNCAST_FEED_TOKEN>.xml` and `GET /media/<token>/<file>`.
Keep `/mcp` and `/api` private (Docker network or VPN). Both require
`Authorization: Bearer <LEARNCAST_API_TOKEN>` anyway. Example Caddy site:
```
learn.example.com {
    @public path /feed/* /media/* /healthz
    handle @public {
        reverse_proxy learncast:8080
    }
    respond 404
}
```
Subscribe in your podcast app with `https://learn.example.com/feed/<LEARNCAST_FEED_TOKEN>.xml`.

## 5. Connect your agent
MCP endpoint: `http://learncast:8080/mcp/` (streamable HTTP), header
`Authorization: Bearer <LEARNCAST_API_TOKEN>`. Give your agent
[`integrations/hermes/SKILL.md`](../integrations/hermes/SKILL.md) as a skill or system note.

Hermes `config.yaml` example:
```yaml
mcp_servers:
  learncast:
    url: http://learncast:8080/mcp/
    headers:
      Authorization: "Bearer ${LEARNCAST_API_TOKEN}"
    enabled: true
```
No agent? Use the HTTP API (`POST /api/episodes` with an EpisodeSpec JSON) or the CLI
(`learncast make spec.yaml`).

## Notifications
`notify.kind: telegram` sends the audio file and the study card through the Telegram
Bot API (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`). This can be the same bot your agent
uses: sending does not interfere with the agent's polling. `ntfy` and `log` also exist.

## Security notes
- The NotebookLM session is a credential for the whole Google account. Use a dedicated
  account and share only the Drive folders it needs, read-only.
- learncast uses `notebooklm-py`, an **unofficial** client of undocumented Google APIs. It can
  break, and automated use of a consumer account may conflict with Google's terms. You run
  it at your own risk.
- Only learncast's container should ever see `secrets/`. Never mount it into your agent.
- Source titles and companion texts are web-derived; agents must treat them as data.
