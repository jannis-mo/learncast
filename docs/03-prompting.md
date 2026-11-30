# 03 — Steering the podcast: the episode brief

NotebookLM's hosts follow a free-text instruction (UI: "Customize"; API: `episodeFocus` /
`instructions`). That instruction is our main quality lever. The LLM's job in the Plan
stage is to fill this template, **written in the target language** (writing the brief in
German noticeably helps a German episode stay German and use correct terminology).

## Template (draft)

```
AUDIENCE: {who is listening, prior knowledge, what they find hard}
GOAL: {what the listener should be able to do/explain afterwards}
CONTEXT: listened to while running — audio only; never refer to figures, slides,
  page numbers or "as you can see". Spell out formulas in words and give intuition first.

MUST COVER (in this order if possible):
1. ...
2. ...

STRUCTURE:
- Open with a 30-second "why this matters" hook and a roadmap.
- One concrete example per core concept; for exam topics, a typical exam-style question.
- Explicitly name common misconceptions and correct them.
- Recap the key points every ~8 minutes and at the end as a short checklist.
- {exam_prep: end with 3 self-test questions, pause, then answers}

STYLE: {conversational but precise | debate both sides | critical review}
LANGUAGE: {Deutsch (Schweiz/Standard), use the course's terminology: ...}
AVOID: filler, generic praise of the sources, off-topic tangents, {user-specified}
SERIES: {previous episode covered X; don't repeat, build on it}
```

## Goal presets

| Goal | Format | Length | Brief emphasis |
|---|---|---|---|
| exam_prep | deep-dive | long | definitions, mechanisms, misconceptions, self-test |
| overview | brief / deep-dive | short–default | big picture, why it matters, where to go next |
| deep_dive | deep-dive | long | nuance, evidence, open questions |
| news | brief | short | what happened, why, what to watch |
| debate | debate | default | strongest form of each side, where evidence is weak |

## Things to validate empirically
- How much of a long brief NotebookLM actually honours (instruction length limit?).
- Whether "self-test questions with pause" works in audio.
- Language drift with English sources + German output.
- Length control: does `long` + many sources give 25–40 min? Running-length matching
  ("I run 45 min") may need two episodes.
Plan: build a small eval set (5 topics × 2 languages) and A/B brief variants by listening.
