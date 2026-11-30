# 01 — Research: what exists (as of late Nov 2026)

Sources are linked inline. Several facts come from third-party pages and move
fast; items marked **(verify)** must be re-checked before building on them.

## 1. Talking to NotebookLM programmatically

Note: Google rebranded NotebookLM to **"Gemini Notebook"** in mid-2026; the
service and the internal APIs are the same. This doc keeps saying NotebookLM.

| Route | Cost | Works with personal Google account? | Verdict |
|---|---|---|---|
| **Official NotebookLM Enterprise API** (Google Cloud, `v1alpha`) | Needs Google Cloud project + Gemini Enterprise / NotebookLM Enterprise license (paid) **(verify pricing)** | No — enterprise notebooks only | Clean and stable, but breaks the "no paid features" rule. Keep as an optional backend for orgs/universities that have it. |
| **Standalone Podcast API** (also Google Cloud) | Paid, Cloud billing | No notebook needed | Same: optional backend only. |
| **`notebooklm-py`** (unofficial, open source) | Free | **Yes** | Only realistic free route. Core of the MVP. |
| Playwright UI automation (e.g. `notebooklm-podcast-automator`) | Free | Yes | More brittle than `notebooklm-py`. Fallback only. |
| Manual: user does the NotebookLM step | Free | Yes | Always-works fallback ("copy this brief, paste in Studio"). |

### Official Enterprise API (for reference)
- `notebooks.audioOverviews.create` with body `{ sourceIds, episodeFocus, languageCode }` —
  `episodeFocus` is literally "what the hosts should focus on"; `languageCode` is BCP-47 (`de`, `en`, …).
- Only one audio overview per notebook; create fails if one already exists.
- Source: [Manage audio overview (API)](https://docs.cloud.google.com/gemini/enterprise/notebooklm-enterprise/docs/api-audio-overview),
  [REST reference](https://docs.cloud.google.com/gemini/enterprise/docs/reference/rest/v1alpha/projects.locations.notebooks.audioOverviews).

### `notebooklm-py` — [GitHub](https://github.com/teng-lin/notebooklm-py), [PyPI](https://pypi.org/project/notebooklm-py/)
What it covers (from its README):
- **Sources:** URLs, YouTube, files (PDF, Word, EPUB, Markdown, audio, video, images), **Google Drive**, pasted text.
- **Research:** `source add-research "topic" --mode fast|deep` — drives NotebookLM's *own*
  web/Drive research agent and auto-imports the found sources.
- **Audio Overview:** 4 formats (deep-dive, brief, critique, debate), 3 lengths,
  50+ languages, free-text instructions, wait-for-completion, **MP3 download**.
- Also: video overviews, quizzes, flashcards, slide decks, mind maps (nice later add-ons for uni).
- Interfaces: Python API, CLI, MCP server, experimental REST server.
- **Auth (the hard part):** browser cookies. Options: interactive Playwright login,
  import cookies from a signed-in Chrome, or a long-lived *master token* for unattended
  servers. The README itself calls the master token "a powerful full-account credential"
  and recommends a dedicated Google account.
- **Risks:** undocumented APIs, can break without notice, throttling, account-level ToS risk.

### Quotas (snapshot from `notebooklm-py` docs, July 2026 — **verify**)
| Tier | Audio overviews/day | Sources/notebook | Deep Research |
|---|---|---|---|
| Free | **3** | 50 | 10 / month |
| Google AI Pro | 20 | 300 | 20 / day |
| Ultra | 200 | 600 | 200 / day |

→ On a free account you get ~3 episodes/day. That is enough for a personal learning
habit, and it shapes the design: **queue jobs, don't fire them all at once.**
Students: check for Google AI Pro student offers — it lifts this to 20/day.

## 2. NotebookLM can now research by itself

NotebookLM has **Deep Research** (full sourced briefing, runs in background) and
**Fast Research** (the old "Discover sources") built in, and the mobile app has the
full Studio tab with Audio Overview generation.
([Google blog](https://blog.google/innovation-and-ai/models-and-research/google-labs/notebooklm-deep-research-file-types),
[Android Central](https://www.androidcentral.com/apps-software/notebooklm-now-automates-your-tedious-research-so-you-can-focus-on-big-ideas))

**Consequence for our design — big one:** we may not need an external LLM to *find*
sources at all. The external LLM's real value is:
1. Turning a sloppy voice-note request into a precise research query + episode brief.
2. Quality control: filtering junk sources, enforcing source diversity / credibility.
3. Personalisation: knowing your courses, prior knowledge, past episodes (memory).
4. Orchestration and scheduling.

So the LLM is a **planner and editor**, NotebookLM is the **researcher and producer**.

## 3. Free LLM options (superseded: learncast is now LLM-free, see 02)

| Option | Free? | Status / caveat |
|---|---|---|
| **ChatGPT subscription via Codex OAuth** ("Sign in with ChatGPT") | Uses your existing ChatGPT plan (Free/Plus) | Officially for **Codex** (CLI/IDE). Third-party tools reusing the Codex token is *not officially sanctioned*; a 3rd-party "Sign in with ChatGPT" program reportedly exists only as a limited partner preview. **(verify)** ([OpenAI auth docs](https://learn.chatgpt.com/docs/auth), [analysis](https://github.com/ivan-magda/swift-claw/blob/main/docs/research/chatgpt-subscription-auth-provider-abstraction-2026-07-05.md), [ProxyLLM explainer](https://proxyllm.ai/blog/sign-in-with-chatgpt-explained)) |
| **Claude subscription** | — | Anthropic prohibits subscription OAuth tokens in third-party tools (since Feb 2026). Running the official `claude` CLI yourself is fine; embedding the token in our app is not. |
| **Gemini CLI with Google login** | Was free (1,000 req/day) | **Ended June 18, 2026** for unpaid/Google One users (moved to Antigravity CLI). ([geminicli.com quota page](https://geminicli.com/docs/resources/quota-and-pricing)) |
| **Gemini API free key** (AI Studio) | Free, small quota | Works; Flash models only on free tier; Google Search grounding is reportedly **not** in the 3.x free tier. ([forum](https://discuss.ai.google.dev/t/gemini-3-x-search-grounding-free-usage-not-included-anymore/167664)) |
| **Local model** (Ollama etc.) | Free | Fine for planning/brief-writing, which is a small task. |
| **Any API key** (OpenAI, Anthropic, Gemini, OpenRouter) | Paid | Optional. |

### The clean answer: "agent CLI adapter"
Instead of our app *holding* anyone's subscription token, it **shells out to the
first-party CLI the user already installed and logged into**:

```
codex exec --json "…plan this episode…"     # ChatGPT plan, official CLI
claude -p "…"                                # Claude plan, official CLI
gemini -p "…"  /  antigravity …              # Google, official CLI
ollama run …                                 # local
```

This is how the user's existing setup already works (Codex CLI on Windows), it keeps
us out of ToS grey zones (we never touch the OAuth token), and it is trivial for
open-source users: "install any one of these CLIs and log in". An HTTP provider
(OpenAI-compatible endpoint / LiteLLM) covers API keys and Ollama.

Because the LLM's job is small (plan + brief + filter, maybe 3–5 calls per
episode), even tight free quotas are enough.

## 4. Getting the audio to your ears

- **Option A — do nothing:** episodes live in the NotebookLM app (offline download,
  playback). Zero infrastructure. Weak: no queue/playlist across notebooks, clutter.
- **Option B — private podcast RSS feed:** download MP3 via `notebooklm-py`, publish into a
  feed consumed by any podcast app (AntennaPod, Pocket Casts, Apple Podcasts). Best for
  running: queue, speed control, auto-download over Wi‑Fi, watch integration.
  Many tiny generators exist (e.g. [podcastify](https://hub.docker.com/r/fnayou/podcastify),
  [dir2cast](https://github.com/ben-xo/dir2cast), [gen_feed.py](https://github.com/wshanks/gen_feed.py));
  we'd just write the feed XML ourselves — it's ~80 lines.
- **Option C — push to chat** (Telegram bot sends the MP3). Nice notification, poor player.

Recommendation: **B as the primary output, with a notification (Telegram / ntfy) when
an episode is ready**, A always available as a by-product.

## 5. Prior art worth studying
- [`notebooklm-podcast-automator`](https://github.com/israelbls/notebooklm-podcast-automator) — FastAPI + Playwright REST wrapper; shows the UI-automation approach.
- `notebooklm-py` MCP server — could let *any* agent (Codex, Claude, Hermes) drive NotebookLM directly.
- Podcastfy-style projects (LLM script + open TTS) — a possible **fallback producer** if
  NotebookLM access breaks. Lower quality, but fully under our control.
