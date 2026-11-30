# 04 — Decisions, open questions & roadmap

## Decided (Nov 30, 2026)
- **Google:** separate bot account for NotebookLM; Google AI Plus.
- **Host (personal):** Jannis' second-brain VPS. **Host (others):** self-deploy from the
  public repo; the public project never runs on Jannis' VPS.
- **Front-end:** Telegram, preferably through the existing Hermes bot.
- **No API keys in the project.** learncast is an MCP tool server; intelligence comes from
  the user's own agent (docs/02).
- **Learning design** is evidence-based and series-oriented (docs/05).

- **Telegram delivery:** learncast sends via the Telegram Bot API with Hermes' bot, into the same chat (docs/02).
- **Google account:** dedicated account in the AI Plus family group, with uni folders shared to it.
- **Status (v0.1.0):** core, MCP server, API, feed, worker, spaced reviews, Telegram notifier, Docker image built and tested.

## Account choice: main account vs. separate account
The VPS will store a NotebookLM web session (cookies, or a long-lived "master token").
Either one is effectively a **key to the whole Google account** (Drive, Photos, Gmail,
"Sign in with Google" logins), not just NotebookLM.

| Risk | Main account | Separate account |
|---|---|---|
| VPS compromise (Hermes is internet-facing and reads untrusted content) | Attacker can take over your main Google identity | Attacker gets NotebookLM + read-only uni folders |
| Google flags automated, unofficial use / suspicious datacenter sign-in | Lockout or suspension hits your main account | Only the bot account is affected |
| Setup friction | None; Drive and AI Plus are already there | Share folders; AI Plus via family sharing (verify NotebookLM is a shareable benefit) or start on free tier |

Verdict: **not "highly insecure", but the biggest avoidable risk in the design.** Preferred:
separate account + AI Plus family sharing. If the main account is used anyway, minimum
mitigations: browser-cookie auth (revocable sessions) instead of the master token; the
credential lives only in the learncast container (never Hermes); file readable only by
the container user; strong 2FA (passkey) on the account; a REVOKE runbook ("sign out of all
sessions" in Google Account security); watch Google security alerts.

## Still open
1. **Account:** main (with mitigations) vs. separate + family sharing. Check in Google One
   whether NotebookLM higher limits are a shareable AI Plus benefit.
2. **Do shared Drive files work for a separate account in NotebookLM?** Test in Phase 0
   (by file ID via `notebooklm-py`; fallback: shortcuts in its My Drive). Moot with the main account.
3. **Persistent per-course notebooks vs. a notebook per episode.**
4. **Hermes config check (read-only):** is the webhook adapter already enabled? Is a home
   channel set? `data/config.yaml` lives only on the VPS, not in second-brain-infra.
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
