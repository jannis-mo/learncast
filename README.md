# learncast (working title)

> Turn "I want to understand X" into a high-quality NotebookLM podcast in your
> pocket — researched, sourced, in the right language, tuned to your goal.

**Status: brainstorm / research phase. Nothing is built yet.**

## The idea in one paragraph

You message your agent on Telegram: "Exam prep for Macroeconomics II, chapters 4–6,
in German, I already know the basics". Your agent (Hermes, Claude, Codex, … — *your*
LLM, not ours) plans the episode and writes a learning-optimised brief. It then calls
learncast's MCP tools. learncast collects sources (NotebookLM research, your shared Google
Drive course folders, links), has NotebookLM generate the Audio Overview, publishes it to
your private podcast feed, and schedules spaced review episodes so it actually sticks.

learncast itself contains **no LLM and no API keys**. It is a self-hosted tool server; you
deploy your own instance.

## Documents

| Doc | What's in it |
|---|---|
| [docs/01-research.md](docs/01-research.md) | State of the world (Nov 2026): NotebookLM access routes, free LLM options, quotas, risks |
| [docs/02-architecture.md](docs/02-architecture.md) | Proposed pipeline, components, where it runs, mobile story |
| [docs/03-prompting.md](docs/03-prompting.md) | How to write the episode brief that steers the podcast |
| [docs/04-open-questions.md](docs/04-open-questions.md) | Decisions made / still open, risks, phased roadmap |
| [docs/05-learning-design.md](docs/05-learning-design.md) | Learning science → episode types, brief rules, spaced series |

## Design principles

1. **Zero paid APIs by default.** Everything must work with free accounts; paid
   tiers only raise quotas.
2. **Bring your own agent, not your own key.** learncast exposes MCP tools; any
   MCP-capable agent drives it. No API keys anywhere in the project.
3. **Links over files.** Pass URLs / Drive references; never download-and-reupload
   unless unavoidable. This is what makes phone use painless.
4. **Fire and forget.** Submitting a request from the phone takes < 15 seconds;
   everything else happens in the background.
5. **Fail loud, degrade gracefully.** The NotebookLM integration is unofficial
   and *will* break sometimes — detect it, tell the user, keep the job queued.
6. **Learning, not just listening.** Retrieval prompts, spacing, segmenting — see docs/05.
7. **Self-hosted.** The repo never deploys anywhere; everyone runs their own instance.
