# 04 — Decisions, open questions & roadmap

## Decided (Nov 30, 2026)
- **Google:** separate bot account for NotebookLM; Google AI Plus.
- **Host (personal):** Jannis' second-brain VPS. **Host (others):** self-deploy from the
  public repo; the public project never runs on Jannis' VPS.
- **Front-end:** Telegram, preferably through the existing Hermes bot.
- **No API keys in the project.** learncast is an MCP tool server; intelligence comes from
  the user's own agent (docs/02).
- **Learning design** is evidence-based and series-oriented (docs/05).

## Still open
1. **AI Plus on which account?** The subscription is per account. Either move/buy it on
   the bot account, or drive NotebookLM with the main account (then the stored credential is
   a full-account key on the VPS). Check whether AI Plus family sharing covers the bot account.
2. **Do shared Drive files work for the bot account in NotebookLM?** Test in Phase 0
   (by file ID via `notebooklm-py`; fallback: shortcuts in the bot's My Drive).
3. **Persistent per-course notebooks vs. a notebook per episode.**
4. **Telegram delivery:** can Hermes push an MP3 + companion message on a job-done
   webhook, or does learncast need its own bot token for notifications?
5. **Name** ("learncast" is a placeholder; avoid "NotebookLM" in the name), **licence**
   (MIT vs Apache-2.0), when to go public.
6. Exact AI Plus quota (fixed daily count vs compute budget).

## Risks
- The free path depends on the **unofficial** `notebooklm-py`. It can break, and automated
  use of a consumer account may conflict with Google's ToS. A separate account limits the
  blast radius; the README must state this plainly.
- The NotebookLM credential on the VPS is a full credential for the bot account → keep the bot
  account empty except for NotebookLM + shared folders.
- Quotas change silently.

## Roadmap
- **Phase 0 — spike (local, 1 evening):** bot account logs into `notebooklm-py`; one notebook
  with 3 URLs + 1 *shared* Drive file; German Core episode from the docs/03 template; Recall
  episode; download MP3. Answers open questions 2, 6 and the prompt questions in docs/03.
- **Phase 1 — core + CLI:** EpisodeSpec, NotebookLM backend, presets/templates, SQLite queue
  with quota awareness, RSS feed writer. `learncast make spec.yaml`.
- **Phase 2 — MCP server + Docker image:** MCP/HTTP API, GHCR image via CI,
  `compose.example.yaml`. **Personal:** proposal for the VPS service in `second-brain-infra`
  (compose, Caddy route, Hermes MCP wiring, backup), applied after approval.
- **Phase 3 — learning loop:** series planner with spaced Recall/Exam drills, companion
  messages (key points, quiz), feedback buttons.
- **Phase 4 — open-source polish:** built-in Telegram bot (standalone mode, no LLM needed;
  optional agent-CLI planner), setup docs, test-account contract tests, optional
  enterprise-API backend.
- **Phase 5 — second brain:** generic Markdown-vault source adapter; personally wired to the
  vault (read-only first; any write-back follows the vault's AI-layer rules).
