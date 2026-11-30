# 02 — Architecture

## Key decision: learncast is a *tool*, not an agent

Earlier drafts put an LLM inside learncast. Better: **learncast does the deterministic
work (NotebookLM, sources, queue, feed, schedule) and exposes it as an MCP server.
The intelligence (planning, writing the brief, curating sources) comes from whatever
agent the user already runs.**

Why:
- **No API keys in the project, ever.** learncast never talks to an LLM provider itself.
- Jannis already has **Hermes on Telegram, signed in with ChatGPT**, and Hermes supports
  MCP tool servers ([Hermes docs](https://hermes-agent.nousresearch.com/docs/llms.txt)).
  Hermes becomes the conversational front-end and planner with nothing new to log into.
- Open-source users can plug in any MCP-capable agent (Hermes, Claude Desktop/Code,
  Codex, Gemini CLI, …) — "bring your own agent" instead of "bring your own key".
- For users without an agent, learncast ships a small **built-in Telegram bot** (standalone
  mode) that works *without an LLM* (form-style commands + presets). It can *optionally*
  call a first-party agent CLI they've logged into themselves (`codex exec`, `claude -p`,
  …) for smarter planning. Still no keys in the project.

```
             ┌──────────── your agent (Hermes / Claude / Codex …) ───────────┐
 Telegram ──►│ understands request, asks 1 question, writes EpisodeSpec+brief │
             └───────────────────────────┬────────────────────────────────────┘
                                         │ MCP (HTTP, internal network)
                    ┌────────────────────▼─────────────────────┐
                    │              learncast server            │
                    │  MCP tools · job queue · scheduler        │
                    │  NotebookLM backend · sources · feed      │
                    └───┬──────────────┬───────────────┬────────┘
                        │              │               │
                 NotebookLM      Google Drive     RSS feed + MP3s ──► podcast app
              (bot account)    (shared folders)   Telegram notify ──► you
```

## Pipeline (unchanged in spirit)

1. **Plan** (agent): request → `EpisodeSpec` + brief, using the templates and presets that
   learncast serves via MCP (`get_brief_template`, `list_presets`, `list_courses`).
2. **Gather** (learncast): NotebookLM Fast/Deep Research, Drive files, URLs, (later) vault notes.
3. **Curate** (agent, optional): `list_sources` → `remove_sources` → maybe `add_research` again.
4. **Produce** (learncast): Audio Overview with format/length/language/brief; optional quiz,
   flashcards, mind map for the companion message.
5. **Deliver** (learncast): MP3 → private feed, Telegram notification with companion text
   (docs/05 R10), record spec + sources.
6. **Schedule** (learncast): queue Recall/Exam-drill follow-ups for the series (docs/05 §4).

### MCP tool surface (draft)
| Tool | Purpose |
|---|---|
| `list_presets`, `get_brief_template` | Episode types + learning-design brief template (docs/03, 05) |
| `list_courses` | Courses from config with Drive folders, language, audience |
| `create_episode(spec)` | Queue a job; returns job id + quota/ETA |
| `job_status(id)`, `list_jobs` | Progress, errors, notebook link |
| `list_sources(job)`, `remove_sources`, `add_research` | Curation loop |
| `plan_series(course, topics, exam_date)` | Creates Core + spaced Recall + Exam drill jobs |
| `quota` | Remaining audio overviews today / next reset |
| `health` | NotebookLM auth status ("re-login needed") |

Plus a plain **HTTP API + CLI** with the same operations for scripts and non-MCP users.

### EpisodeSpec
```yaml
title: "Makro II – IS-LM (Core)"
type: core                # primer | core | recall | exam_drill | critique | explainer
language: de
audience: "BSc Wirtschaft, kennt Einführung Makro, schwach bei mathematischer Intuition"
format: deep-dive
length: default
series: makro-2
sources:
  drive: [course:makro-2/kapitel-4]
  urls: []
  research: { mode: fast, query: "IS-LM Modell Intuition" }
brief: |                  # written by the agent from the template, in the target language
  ...
```

## Two worlds: open-source core vs. Jannis' full deployment

| | **Open-source repo (`learncast`)** | **Jannis' deployment** |
|---|---|---|
| Lives in | this repo (public later) | `second-brain-infra` → new `learncast/` service dir (staging + audit trail), runtime on the VPS at `/opt/second-brain/learncast/` |
| Contains | code, Dockerfile, `compose.example.yaml`, `.env.example`, `config.example.yaml`, docs, MCP server, built-in bot | `compose.yaml`, real `config.yaml` (courses, Drive folder IDs), Hermes MCP wiring, Caddy route for the feed, runbook. **Secrets only on the VPS**, as with the other services. |
| Image | built by CI, published to GHCR with version tags | pins a released image tag; upgrades are a reviewed change |
| Agent | user's choice; or built-in bot | Hermes (Telegram + ChatGPT) via MCP over `hermes-internal` |
| Personal adapters | none built in; adapter interface only | Obsidian/second-brain adapter as an **optional plugin** enabled by config (e.g. via livesync-mcp, read-only first) |

Rules that keep this clean:
- **No personal data or IDs in the public repo.** Everything personal is config + env on the VPS.
- The public repo never deploys anywhere. CI only builds/tests/publishes the image.
  Others run `compose.example.yaml` on their own machine/VPS.
- Feature flags are config, not forks: `agent: mcp | builtin-bot`, `delivery: [rss, telegram]`,
  `plugins: [obsidian]`. The "full version" is just the core with everything enabled.
- The personal plugin can live in the public repo as a generic "Markdown vault" adapter
  (useful to other Obsidian users); only the *configuration* is personal.

### Fitting into the existing second-brain VPS (proposal, needs approval later)
- New Compose project `learncast`, own directory, joins `hermes-internal` so Hermes can
  reach `http://learncast:8080/mcp`. **No docker socket, no host access for Hermes** — it
  only gets an MCP URL.
- Caddy serves `/feed/<secret-token>.xml` and the MP3s (or the container serves them and
  Caddy proxies). Feed URL contains an unguessable token; optional basic auth.
- Volumes: `data/` (SQLite, MP3s, notebook state), `secrets/` (NotebookLM auth file),
  backed up by the existing backup job (MP3s can be excluded; they're regenerable-ish).
- Telegram: notifications and MP3s go out **through Hermes** (it already owns the bot); see below.

### Telegram delivery via Hermes (researched from Hermes docs, Nov 2026)
Hermes can do everything needed, so learncast needs **no bot token of its own** in the
Hermes setup:
- **Sending files:** the Hermes gateway turns a `MEDIA:/path/file.mp3` tag in an agent reply
  into a native Telegram attachment (audio: mp3, m4a, ogg, …). The path must be readable
  **by the gateway process**, i.e. inside the Hermes container.
  ([telegram.md](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/messaging/telegram.md))
- **Proactive messages:** Hermes has a **webhook adapter** (`platforms.webhook`, default port
  8644, HMAC-signed POSTs). A route can run an agent turn with a prompt template and
  `deliver: telegram` (defaults to the home channel set with `/sethome`), or skip the agent
  with `deliver_only: true` (zero LLM cost, plain text). Routes can scope `toolsets` and set
  `mirror_to_session: true` so that a reply ("make a follow-up on X") has context.
  ([webhooks.md](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/messaging/webhooks.md))
- **MCP over HTTP** is supported (`url` + `headers` with `${VAR}` secrets), same pattern as
  the existing livesync-mcp service.

Flow:
```
learncast job done
  └─► POST http://hermes:8644/webhooks/learncast-done   (HMAC, internal network only)
        payload: {title, type, series, key_points, quiz, audio_path:"/learncast-out/<id>.mp3", feed_url}
  └─► Hermes route (agent mode, toolsets: [] / minimal, mirror_to_session: true)
        prompt template → Hermes replies with companion text + "MEDIA:/learncast-out/<id>.mp3"
  └─► Telegram: audio file + key points + self-test questions
```
Requirements on the Hermes side (a VPS change → needs approval later):
1. Enable the webhook adapter and add a route + secret in Hermes `data/config.yaml` / `.env`.
   Port stays internal (not published, not routed by Caddy).
2. Mount learncast's output directory **read-only** into the Hermes container
   (e.g. `/opt/second-brain/learncast/data/out:/learncast-out:ro`). That's a narrow data mount,
   not host or docker-socket access.
3. Register learncast as an HTTP MCP server for Hermes.

Open details to test: whether `deliver_only` routes also convert `MEDIA:` tags (would save
the LLM turn); Telegram's bot upload ceiling (50 MB on the public Bot API is ~50 min at
128 kbit/s; fine for 12–25 min segments; the feed stays the main player anyway).

Open-source users without Hermes: learncast's **built-in notifier** (own bot token via
`sendAudio`, or ntfy) does the same job. The notifier is an interface: `hermes-webhook | telegram | ntfy | none`.

## Google: separate bot account + Drive

- learncast drives NotebookLM as a **dedicated Google account** that has Google AI Plus.
  Note: AI Plus is per account, so it has to be on the bot account, or you use your main
  account and accept the full-account credential on the VPS. **Decide before Phase 0.**
- Share the uni course folders **read-only** with the bot account.
- Unclear whether NotebookLM's Drive picker shows "Shared with me" files. Reports suggest
  Drive search finds them, and `notebooklm-py` adds Drive sources by file ID, which should
  work whenever the account has access. Fallback: add shortcuts to the shared folders into
  the bot account's My Drive. **First thing to test in Phase 0.**
- NotebookLM now syncs imported Docs/Slides with Drive automatically
  ([Workspace update, May 2026](https://workspaceupdates.googleblog.com/2026/05/keep-your-sources-up-to-date-with-automatic-Drive-syncing-in-NotebookLM.html)).
  → Option: one **persistent notebook per course** (all course files), and each episode
  selects a subset of sources, instead of a fresh notebook per episode. Fewer
  uploads, and the course notebook doubles as a normal study notebook in the app.
- Quota with AI Plus: ~100 sources/notebook, ~6 audio overviews/day (**verify**; Google may
  have switched to a compute budget).
  ([fast.io limits](https://fast.io/resources/notebooklm-audio-overview-limit/),
  [Gemini Notebook limits](https://geminiomniprompts.org/blog/notebooklm-limits/))

## Failure modes
- Auth expired / login challenge → `health` reports it, Hermes tells you on Telegram with a
  one-step re-login runbook; jobs stay queued.
- Quota exhausted → job waits for reset; the scheduler prioritises ad-hoc requests over reviews.
- Generation fails → retry once, then report with the notebook link for a manual "Generate".
- Upstream API change → pinned `notebooklm-py`, weekly contract test in CI against a test
  account (optional), manual-mode fallback that sends you the brief to paste.
