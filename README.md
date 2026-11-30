# learncast (working title)

> Turn "I want to understand X" into a high-quality NotebookLM podcast in your
> pocket — researched, sourced, in the right language, tuned to your goal.

**Status: brainstorm / research phase. Nothing is built yet.**

## The idea in one paragraph

You give a topic and a goal ("Exam prep for Macroeconomics II, chapter 4–6, in
German, I already know the basics"). An LLM turns that into a research plan and
a carefully written *episode brief*. Sources are collected (web research,
your own Google Drive course folders, later your Obsidian second brain), added
to a NotebookLM notebook, and NotebookLM generates an Audio Overview steered by
that brief. The finished episode lands where you listen — the NotebookLM app or
a private podcast feed — ready for your next run.

## Documents

| Doc | What's in it |
|---|---|
| [docs/01-research.md](docs/01-research.md) | State of the world (Nov 2026): NotebookLM access routes, free LLM options, quotas, risks |
| [docs/02-architecture.md](docs/02-architecture.md) | Proposed pipeline, components, where it runs, mobile story |
| [docs/03-prompting.md](docs/03-prompting.md) | How to write the episode brief that steers the podcast |
| [docs/04-open-questions.md](docs/04-open-questions.md) | Decisions needed before building, plus a phased roadmap |

## Design principles

1. **Zero paid APIs by default.** Everything must work with free accounts; paid
   tiers only raise quotas.
2. **Bring your own LLM.** Open-source users plug in whatever they already have.
3. **Links over files.** Pass URLs / Drive references; never download-and-reupload
   unless unavoidable. This is what makes phone use painless.
4. **Fire and forget.** Submitting a request from the phone takes < 15 seconds;
   everything else happens in the background.
5. **Fail loud, degrade gracefully.** The NotebookLM integration is unofficial
   and *will* break sometimes — detect it, tell the user, keep the job queued.
