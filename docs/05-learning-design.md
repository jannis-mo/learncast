# 05 — Learning design: structuring podcasts for efficient learning

Goal: an episode should not just be *interesting*, it should leave something in long-term
memory. This doc turns learning-science evidence into concrete rules for the episode brief,
the episode types, and the scheduling of a series.

Evidence strength legend: **[strong]** many replicated studies · **[moderate]** solid but
narrower · **[weak]** plausible, little direct evidence · **[heuristic]** our design choice.

## 1. What the evidence says

### Audio as a learning medium
- **Listening ≈ reading for comprehension — if pacing is controlled.** A meta-analysis of
  46 studies (Clinton-Lisell, 2022) found no reliable difference overall; reading wins when
  it is self-paced and listening is not. **[moderate]**
  → Tell users to use pause/rewind and 1.0–1.25× for new material, not 2×.
- **Listening invites mind wandering** — more than reading silently or aloud
  ([Varao Sousa et al.](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3842750/)). **[moderate]**
  → Every few minutes the listener needs something to *do*: a question, a prediction, a recap.
- **Podcasts vs. textbook:** a small study with medical trainees found podcast learning
  (seated *or* on a treadmill) at least equal to textbook reading for attention, immediate
  learning and retention ([PMC9733582](https://pmc.ncbi.nlm.nih.gov/articles/PMC9733582)). **[weak–moderate]**
- **AI-generated revision podcasts:** a 2026 multicentre study with medical students found they
  increased study time; **long-term retention favoured distributed over massed listening**,
  and students asked for **key-point summaries and embedded self-check questions**
  ([BMC Med Educ 2026](https://link.springer.com/article/10.1186/s12909-026-10080-6)). **[moderate]**
- **NotebookLM specifically:** randomized evidence is still at protocol stage
  ([PMC12743238](https://pmc.ncbi.nlm.nih.gov/articles/PMC12743238/)); early quasi-experiments
  report higher engagement. Don't oversell the hosts' banter — structure is what we control.

### The general learning strategies
- **Retrieval practice and spaced practice** are the two best-supported study strategies
  ([Learning Scientists](https://www.learningscientists.org/learning-scientists-podcast/2018/3/21/episode-15-how-students-can-use-interleaving-elaboration-dual-coding-and-concrete-examples);
  Dunlosky et al. 2013). **[strong]**
- **Elaboration** (asking *how/why*), **concrete examples**, **interleaving** (mixing related
  topics in practice) — **[moderate]**.
- **Mayer's multimedia principles** that transfer to audio
  ([summary PDF](https://www.unh.edu/teaching-learning-resource-hub/sites/default/files/media/2023-06/itow-research-based-principles-for-designing-multimedia-instruction-mayer.pdf)):
  - *Segmenting* — learner-paced chunks beat one continuous stream. **[moderate]**
  - *Pre-training* — knowing key terms beforehand helps. **[moderate]**
  - *Signaling* — explicitly flag what matters. **[moderate]**
  - *Personalization* — conversational style beats formal style. **[moderate]**
    NotebookLM's two-host conversation already gives us this for free.
  - *Dual coding* is not possible in audio → pair with a mind map/flashcards in the
    Telegram message.

### Learning while running
- Light-to-moderate exercise *during* encoding improved memory for **simple material**
  (vocabulary) in several small studies
  ([Frontiers 2020](https://www.frontiersin.org/article/10.3389/fpsyg.2020.00684/full),
  [PubMed 23700461](https://pubmed.ncbi.nlm.nih.gov/23700461/)). **[weak–moderate]**
- No good evidence for **complex** material during hard efforts; high intensity competes for
  attention. **[weak]**
- → **Run mode rule [heuristic]:** easy runs/walks for *new* material; intervals and hard runs
  only for *review* episodes (recap, quiz, vocab), which need less working memory.

## 2. Design rules (what the system does with this)

| # | Rule | Implementation |
|---|---|---|
| R1 | **Build retrieval into the audio** | Hosts ask a question, say "pause and answer it in your head", wait a beat, then answer. 2–4 per episode. End with a 3-question self-test. |
| R2 | **Space it** | A topic is a *series*, not one episode: Core → Recall after ~1 day → Recall after ~4–7 days → Exam drill before the exam. The scheduler queues these automatically. |
| R3 | **Open with retrieval of last time** | Every episode in a series starts with 60 s "what do you remember from last time?" (cold-open recall) before new content. |
| R4 | **Segment** | Core episodes 12–25 min. A 60-min run = playlist of segments, not one long episode. |
| R5 | **Pre-train** | Hosts define 3–6 key terms in the first two minutes, or a short Primer episode for heavy topics. |
| R6 | **Signal** | Roadmap at the start ("three ideas today…"), verbal section headers, recap at each section end. |
| R7 | **Elaborate with examples** | One concrete example and one "why does this work?" per core concept. Name common misconceptions explicitly. |
| R8 | **Audio-only friendly** | No "as shown in figure 3"; formulas spoken as words with intuition first. |
| R9 | **Interleave in review** | Recall and exam-drill episodes mix 2–3 earlier topics from the same course. |
| R10 | **Companion text** | Telegram message with the episode: 5 key points, glossary, self-test questions (+ optional NotebookLM flashcards/quiz). Gives a second, visual retrieval chance. |
| R11 | **Listener controls pace** | Tip in onboarding: 1.0–1.25× for new material; faster is fine for review. |

## 3. Episode types

| Type | Purpose | NotebookLM format / length | Brief emphasis |
|---|---|---|---|
| **Primer** | Pre-training for heavy topics | brief / short | 5 key terms, the big question, why it matters |
| **Core** | First exposure | deep-dive / default–long | R1, R5–R8; 2–3 pause questions; self-test at end |
| **Recall** | Spaced retrieval (day 1, day 4–7) | brief / short | Mostly questions → answers; little new content; interleave |
| **Exam drill** | Before exams | debate or deep-dive / default | Exam-style questions, typical mistakes, compare/contrast |
| **Critique / Debate** | Deeper understanding, non-exam topics | critique / debate | Strongest arguments on each side, weak evidence |
| **Explainer** | General curiosity ("across the board") | deep-dive / default | Story + examples; one self-test question is enough |

## 4. Series scheduling (spacing meets quota)

```
Day 0  Core: topic A           (+ companion text)
Day 1  Recall: A
Day 2  Core: topic B
Day 3  Recall: B + A (interleaved)
Day 7  Recall: A + B
Exam-3 Exam drill: A, B, C
```
- With Google AI Plus (~6 audio overviews/day, **verify**: Google may have moved to a
  compute budget), a course series uses 1–2 slots/day, leaving room for ad-hoc requests.
- Spacing is not required to be precise. The scheduler fills free quota with the oldest
  overdue review.
- Feedback loop (later): a Telegram button "too easy / just right / too hard" after each
  episode adjusts the audience description, and "I forgot X" queues a targeted Recall.

## 5. To validate (Phase 0/1 listening tests)
- Does NotebookLM actually pause/wait after "pause and think"? If not, use phrasing like
  "before we reveal it, here's a hint…" to create the gap.
- Does it follow a numbered structure and timed recaps?
- Do Recall episodes stay short and question-heavy, or drift back into lecture?
- German output quality from English sources; Swiss vs. Standard German terminology.
