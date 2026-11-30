# 04 — Open questions & roadmap

## Decisions for Jannis
1. **Name** — "learncast" is a placeholder (avoid "NotebookLM" in the name: trademark).
2. **Which Google account drives NotebookLM?** Main account (direct Drive access, but the
   unattended credential is a full-account key) vs. a dedicated account with uni folders
   shared to it (safer; recommended).
3. **Free or Google AI Pro?** Free = 3 audio overviews/day. Check student offers.
4. **Where does it run for you?** Second-brain VPS (separate container, *not* inside Hermes),
   home PC, or GitHub Actions. VPS fits best (always on, serves the feed) but is a new
   service → needs a proper proposal per the infra rules.
5. **Primary phone inbox:** Telegram bot vs. share-sheet webhook vs. PWA.
6. **Default LLM adapter for you:** `codex exec` (ChatGPT plan) is the natural fit since
   Codex CLI is already your daily tool.
7. **Licence** for the open-source repo (MIT/Apache-2.0) and when to make it public.
8. Default language(s): German, English, both per topic?

## Risks (honest list)
- The whole free path rests on an **unofficial** NotebookLM client. It can break, and
  automated use of a consumer account may violate Google's ToS → README must say this
  clearly; design must keep the manual fallback.
- Storing a Google master token on a server = full-account credential on a server.
- Quotas change silently (Google changed consumer tiers in May 2026).

## Phased roadmap
- **Phase 0 — spike (1 evening):** local `notebooklm-py`: create notebook, add 3 URLs + 1
  Drive doc, generate German deep-dive with a hand-written brief, download MP3. Validates
  the core bet.
- **Phase 1 — CLI MVP:** `learncast make "topic" --lang de --goal exam_prep`; agent-CLI LLM
  adapter (codex), NotebookLM research, brief template, MP3 + local RSS file.
- **Phase 2 — background service:** Docker image, SQLite queue with quota awareness,
  RSS served over HTTPS, ntfy/Telegram notification, `courses.yaml` for Drive.
- **Phase 3 — phone inbox:** Telegram bot (text, voice, shared links).
- **Phase 4 — open-source polish:** docs, setup wizard, more LLM adapters, enterprise-API
  backend, contract tests.
- **Phase 5 — personal:** second-brain adapter, Hermes front-end, series/continuity,
  quizzes/flashcards alongside episodes.
