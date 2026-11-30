# 03 — Steering the podcast: the episode brief

NotebookLM's hosts follow a free-text instruction (UI: "Customize"; API: `episodeFocus` /
`instructions`). It's our main quality lever. learncast serves this template via MCP;
the user's agent fills it **in the target language** (a German brief helps a German episode
stay German and use correct terminology). Learning rules R1–R11 come from
[05-learning-design.md](05-learning-design.md).

## Base template (Core episode)

```
AUDIENCE: {who, prior knowledge, what they find hard}
GOAL: After this episode the listener can {explain / apply / compare} {…}.
SETTING: Audio only, often while running. Never refer to figures, slides or page numbers.
  Say formulas in words and give the intuition first.

OPENING (first 2 minutes):
- {series: Ask the listener to recall {last episode's key points}; pause; then briefly answer.}
- Why this matters (one sentence), then a roadmap: "Today, three ideas: …".
- Define these key terms simply: {3–6 terms}.

BODY — cover in this order:
1. {concept} — one concrete example, one "why does this work?", one common misconception.
2. …
After each section: a 2-sentence recap.
Two or three times, pose a question to the listener ("Try to answer this before we go on"),
leave a short gap with a hint, then answer it.

CLOSING:
- Recap as a short checklist of the key ideas.
- Three self-test questions. Give the answers after a pause.

STYLE: Conversational but precise. No filler, no generic praise of the sources.
LANGUAGE: {Deutsch | English | …}; use the course terminology: {terms}.
AVOID: {user-specified}
```

## Type-specific deltas
| Type | Change to base |
|---|---|
| Primer | Short. Only OPENING + key terms + "the big question this topic answers". |
| Recall | Mostly questions. "Quiz the listener on {topics}; for each: ask, pause, answer, one-line why." Mix topics (interleave). Little new content. |
| Exam drill | "Work through exam-style questions on {topics}; highlight typical mistakes; compare and contrast {A vs B}." |
| Critique / Debate | Use NotebookLM's critique/debate format; "steel-man both sides, say where evidence is weak". |
| Explainer | Base template, a single self-test question, more story. |

## Open questions to test empirically
- Maximum instruction length NotebookLM honours; which parts get dropped first.
- Whether it really leaves a gap after "try to answer"; the hint phrasing is our workaround.
- Length control per type (Recall should be ≤ 8 min).
- Language drift with English sources and German output.
Plan: a small eval set (5 topics × 2 languages × 2 brief variants), judged by listening and
a 5-question recall test the next day.
