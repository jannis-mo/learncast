# 02 — Architecture brainstorm

## Pipeline

```
 request ──► 1 PLAN ──► 2 GATHER ──► 3 CURATE ──► 4 PRODUCE ──► 5 DELIVER
 (phone,      (LLM)      (NotebookLM   (LLM)        (NotebookLM    (RSS feed,
  CLI,                    research,                  Audio          notify,
  schedule)               Drive, URLs,               Overview)      archive)
                          vault)
```

1. **Plan** (LLM): request → structured `EpisodeSpec` (see below). Asks *at most one*
   clarifying question, otherwise applies defaults. Detects language, audience level,
   goal type (exam prep / overview / deep dive / news / debate).
2. **Gather** — all *by reference* where possible:
   - NotebookLM's own Fast/Deep Research for web topics (no download needed).
   - Google Drive folders/files mapped to courses (`courses.yaml`: "Macro II" → folder IDs).
   - Explicit URLs / YouTube links the user shares.
   - Later: Obsidian notes (pasted as text sources) from the second brain.
3. **Curate** (LLM): look at the imported source list (titles, URLs, snippets), drop
   junk/SEO spam/duplicates, check coverage against the plan, optionally run one more
   targeted research round. Stay under source limits (50 on free tier).
4. **Produce:** generate the Audio Overview with format + length + language + the
   **episode brief** (docs/03). Poll until done. Optionally also generate a quiz /
   flashcards for uni topics.
5. **Deliver:** download MP3 → write into feed → notify. Store the spec, source list and
   brief next to the episode (reproducibility, "make a follow-up episode").

### EpisodeSpec (the contract between stages)
```yaml
title: "Macro II – IS-LM & Phillips curve (exam prep)"
language: de            # BCP-47, drives languageCode and the brief's language
goal: exam_prep         # exam_prep | overview | deep_dive | news | debate
audience: "BSc econ student, knows intro macro, weak on math intuition"
format: deep-dive       # deep-dive | brief | critique | debate
length: long            # short | default | long
sources:
  drive: [course:macro-2/chapter-4, course:macro-2/chapter-5]
  urls: []
  research: { mode: fast, query: "IS-LM model intuition Phillips curve critique" }
must_cover: [...]
avoid: [...]
series: macro-2          # for continuity ("last episode covered…")
```
A spec can also be written by hand (YAML file, issue, form) — the LLM is optional.

## Components

| Component | Responsibility | Notes |
|---|---|---|
| `core` (Python) | EpisodeSpec, pipeline, job state machine | Python because `notebooklm-py` is Python. |
| `llm` adapters | `agent-cli` (codex/claude/gemini), `openai-compatible` (API keys, Ollama), `none` | Small interface: `complete(prompt, schema) -> json`. |
| `notebook` backends | `notebooklm-py` (default), `enterprise-api` (optional), `manual` (prints instructions) | Backend interface makes the unofficial dependency swappable. |
| `sources` | Drive mapping, URL normaliser, research, (later) Obsidian | |
| `queue` | SQLite job table; respects daily audio quota; retries with backoff | 3/day on free accounts → queue matters. |
| `delivery` | RSS feed writer, static file serving, ntfy/Telegram notification | |
| `inbox` | How requests arrive (see Mobile) | |

## Where does it run?

Something has to run the pipeline unattended. Options:

| Host | Pros | Cons |
|---|---|---|
| **Own VPS** (e.g. Docker container) | Always on, can serve the RSS feed, can host an inbox endpoint | Needs Google cookies/master token stored on a server |
| **Home PC** (Task Scheduler) | Cookies from your real browser, simplest auth | Only runs when PC is on — bad for "request from phone while out" |
| **GitHub Actions** (cron or `workflow_dispatch`) | Free, zero infra, open-source-friendly, can be triggered from phone via the GitHub app/API | Google cookies as repo secrets; datacenter IPs may trigger Google login challenges; no persistent feed host (could use GitHub Pages/Releases — but then audio is public-ish) |

Proposal: design it as **one Docker image + a CLI**. Self-hosters run the container
(VPS/home server/NAS); casual users run the CLI locally. GitHub Actions as an
"advanced, try at your own risk" recipe, not the default.

## The mobile story

Key realisation: **the phone never handles files.** It only sends a *request*
(text + optional links). Everything else happens server-side, by reference.

Inbox options, cheapest first:
1. **Telegram bot** — text or voice message ("Podcast über X, Deutsch, 20 min fürs Laufen"),
   share links into it from any app via the share sheet. Bot replies with the plan,
   later with the episode. Works identically on Android/iOS, great for open-source users.
2. **Share-sheet shortcut** → HTTP webhook (Android: HTTP Shortcuts app; iOS: Shortcuts).
3. **Tiny PWA form** served by the container (topic, goal, language, course dropdown).
4. **Email-in / GitHub issue** — zero UI, works anywhere.
5. Later: the **Hermes agent** on the second-brain VPS as a conversational front-end.

Output on the phone: podcast app subscribed to the private feed URL (token in URL),
plus a notification when ready.

## Google Drive (uni courses)

- NotebookLM ingests Drive files natively (Docs, Slides, PDFs) — **pass references,
  don't download**.
- Gotcha: the Google account that owns the NotebookLM session must have access to the
  Drive files. If we use a dedicated "bot" Google account (safer for the master token),
  share the course folders with it read-only.
- `courses.yaml` maps course names to folder IDs + default language + audience
  description, so "Macro, chapter 5" just works.
- Sources must be listed per file; a folder → file expansion step needs Drive read access
  (via `notebooklm-py`'s Drive research, or the Drive API with a read-only OAuth scope).

## Second brain (later, personal use)

- Read-only adapter: pick notes by tag/folder (e.g. `#learn` or a "Podcast queue" note),
  send their text as pasted-text sources.
- The vault could also be a **request inbox**: a note with a checklist of topics →
  episodes appear, item ticked, link written back (write-back must follow the vault's
  AI-layer rules — design that together with you later).
- Stays a plugin outside the open-source core, so the public repo has no personal coupling.

## Failure modes to design for
- Cookies expire / login challenge → health check (`auth check`) before each job, notify
  the user with a one-step re-login instruction, keep jobs queued.
- Daily audio quota hit → job waits until next day.
- Generation fails or times out → retry once, then mark failed with the notebook link so
  the user can press "Generate" in the app manually.
- Undocumented API changes → pin `notebooklm-py` version, contract test run weekly.
- Bad sources → curate step + "sources used" list in episode notes.
