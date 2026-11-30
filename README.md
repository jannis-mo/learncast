# learncast

> Turn "I want to understand X" into a NotebookLM podcast in your pocket: researched,
> sourced, in your language, built for learning, with spaced review episodes.

You message your agent ("Exam prep for Macroeconomics II, chapter 4, German, I know the
basics"). Your agent (Hermes, Claude, Codex, … *your* LLM) plans the episode and calls
learncast's MCP tools. learncast:

1. collects sources by reference: NotebookLM web research, your course notebooks
   (synced from Google Drive), links. Research results are **ranked by source quality**
   (`academic` / `balanced` / `popular`, content farms dropped), with an optional
   **source preview** you approve in chat;
2. has NotebookLM generate an Audio Overview steered by a **learning-design brief**
   (retrieval prompts, signaling, segmenting, audio-only rules, self-test);
3. publishes it to your **private podcast feed** and sends it (plus a study card) to Telegram;
4. schedules **spaced recall episodes** (+1 and +5 days) and an exam drill before your exam.

learncast contains **no LLM and no API keys**. It is a self-hosted tool server; everyone
deploys their own instance → [docs/deploy.md](docs/deploy.md).

> ⚠️ learncast relies on [`notebooklm-py`](https://github.com/teng-lin/notebooklm-py), an
> unofficial client of undocumented Google APIs. It may break, and automated use of a
> consumer account may conflict with Google's terms. Use a dedicated Google account.

## Quick look
```bash
pip install -e '.[dev]'
LEARNCAST_BACKEND=fake learncast brief examples/core-research.yaml    # see the brief it sends
learncast doctor                                                      # check NotebookLM login
learncast make examples/core-research.yaml                            # one episode, foreground
LEARNCAST_API_TOKEN=… LEARNCAST_FEED_TOKEN=… learncast serve          # MCP + API + feed + worker
```

## Interfaces
| Interface | Path | Auth |
|---|---|---|
| MCP (streamable HTTP) | `/mcp/` | `Bearer LEARNCAST_API_TOKEN` |
| JSON API | `/api/episodes`, `/api/quota` | `Bearer LEARNCAST_API_TOKEN` |
| Podcast feed | `/feed/<LEARNCAST_FEED_TOKEN>.xml` | secret URL |
| Audio | `/media/<token>/<file>` | secret URL |

MCP tools: `get_guide`, `preview_brief`, `create_episode`, `list_episodes`, `get_episode`,
`cancel_episode`, `retry_episode`, `list_source_previews`, `approve_sources`, `quota_status`, `health`.
Agent instructions: [integrations/hermes/SKILL.md](integrations/hermes/SKILL.md).

## Design docs
| Doc | What's in it |
|---|---|
| [docs/01-research.md](docs/01-research.md) | NotebookLM access routes, LLM options, quotas, risks |
| [docs/02-architecture.md](docs/02-architecture.md) | Tool-server design, pipeline, public core vs. personal deployment |
| [docs/03-prompting.md](docs/03-prompting.md) | The episode brief that steers the hosts |
| [docs/04-open-questions.md](docs/04-open-questions.md) | Decisions, risks, roadmap |
| [docs/05-learning-design.md](docs/05-learning-design.md) | Learning science → episode types and rules |
| [docs/deploy.md](docs/deploy.md) | Self-hosting guide |

## Design principles
1. **Zero paid APIs by default.** Free accounts work; paid tiers only raise quotas.
2. **Bring your own agent, not your own key.** No API keys anywhere in the project.
3. **Links over files.** Sources by reference: phone use stays painless.
4. **Fire and forget.** A request takes seconds; everything else runs in the background.
5. **Fail loud, degrade gracefully.** Expired login or quota → jobs wait, you get told.
6. **Learning, not just listening.** Retrieval prompts, spacing, segmenting (docs/05).
7. **Self-hosted.** The repo never deploys anywhere; everyone runs their own instance.

## Development
```bash
python -m venv .venv && . .venv/bin/activate && pip install -e '.[dev]' && pytest -q
```
The `fake` backend (`LEARNCAST_BACKEND=fake`) runs the whole system without a Google account.
