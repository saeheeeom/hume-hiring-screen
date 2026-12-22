# Spoken-English hiring screen on Hume's Audio Decision API

**App:** https://saeheeeom.github.io/hume-hiring-screen/ · **Video:** [OneDrive link](https://gtvault-my.sharepoint.com/:v:/g/personal/seom35_gatech_edu/IQDHg1SUKZhLRZ5YvEcebt-xAacIy6V5oM5VnQijfYYlppI?e=2JpHyW)

## The buyer and the decision

**Buyer:** talent acquisition leaders at BPOs and customer-support teams who hire phone agents in the Philippines, India and Latin America for US callers.

**Decision:** who moves past the spoken-English screen to an interview. Today a recruiter listens to every recording.

**Why a transcript can't make it:** every applicant reads the same passage, so the words are known in advance. Speech-to-text also writes the correct word when it was mispronounced. What matters is how the passage sounds.

The screen judges how easy someone is to understand, not how strong their accent is. The two are partly independent (Munro & Derwing, 1995), and under EEOC guidance an accent may count in hiring only if it materially interferes with communication.

## Questions

All five questions go to Hume in one request per recording, in this order. The context says: *a job applicant for a phone customer-support role serving US callers reads a passage aloud for a spoken English screening; one speaker*, followed by the passage.

| # | Question | Answer options | Why |
|---|---|---|---|
| 1 | How easy is it to understand what the speaker is saying? | Score: Not at all, 2, 3, 4, Extremely | The decision itself, and the line the EEOC draws. |
| 2 | Does the speaker mispronounce a word in the passage? | Yes or no, as the share of listeners. Yes: at least one word is pronounced wrongly (a sound replaced, dropped or added). No: every word is recognizably correct; an accent alone does not count. | Catches errors a transcript hides. |
| 3 | How strong is the speaker's accent, compared with General American English? | Score: No accent, Slight, Moderate, Strong, Very strong | Monitoring only, to check the decision doesn't track accent. Never used to decide. |
| 4 | How fluently does the speaker read the passage? | Score: Not at all, 2, 3, 4, Extremely | A second view of delivery, compared with my labels. |
| 5 | Does the speaker hesitate or pause in the middle of a sentence? | Yes or no, as the share of listeners | Tells the recruiter what to listen for. |

Score answers come back as a level from 0 to 4. This README and the app show them as 1 to 5.

## Business rule

```
advance automatically if  easy_to_understand >= 3.3 / 5  AND  P(mispronounced) < 0.65
otherwise                 recruiter review
```

Nothing is rejected automatically, and accent is not part of the rule. The rule is in [triage/saa_agreement.py](triage/saa_agreement.py) (`decide`, on the API's 0–4 scale: 2.3).

The two mistakes cost different amounts:

- **False positive:** advancing someone callers can't follow wastes an interview slot, and later costs a bad hire and repeat calls. The rule is set to block this.
- **Miss:** holding back someone good loses a hire, and is a legal risk if it tracks accent. Below the line a recruiter listens, so a miss costs about 90 seconds of listening.

## Data and labels

- 34 speakers from the [Speech Accent Archive](https://accent.gmu.edu) (George Mason University), all reading the same "Please call Stella" passage.
- The set includes native English speakers with different accents, speakers from countries that staff US support (Philippines, India, Latin America, Nigeria), and other second-language speakers. See [triage/saa_build.py](triage/saa_build.py).
- I labeled every recording blind before any Hume run, using [labeler/](labeler/): audio and passage only, no country, language or model output. For each recording I gave how easy it is to understand (1–5), accent strength (1–5) and whether I'd advance.
- The labels in [data/labels/saa/saehee.json](data/labels/saa/saehee.json) were committed before the first API call. I would not advance 4 of the 34.

## Results: model vs. my labels

The full table, one row per applicant, is [data/results/saa_table.csv](data/results/saa_table.csv). The summary is [data/results/saa_agreement.json](data/results/saa_agreement.json).

**The rule against my decisions (n = 34)**

| | I'd advance (30) | I wouldn't (4) |
|---|---|---|
| Screen advanced automatically (26) | 26 | **0** |
| Screen sent to a recruiter (8) | 4 | 4 |

- No one I'd turn away was advanced.
- 26 of 34 applicants needed no recruiter time.
- The 4 disagreements are Applicants 1, 13, 24 and 33: I'd advance them, and the screen sent them to review.

**Each signal against my labels**

| Signal | Rank correlation with my "easy to understand" (95% CI) | AUC for my "advance" |
|---|---|---|
| Hume: easy to understand | 0.69 (0.42–0.84) | 0.95 |
| Hume: mispronounced a word (reversed) | 0.60 (0.29–0.80) | 0.97 |
| Hume: fluency | 0.65 (0.36–0.84) | 0.97 |
| Hume: pauses mid-sentence (reversed) | 0.62 (0.35–0.81) | 0.93 |
| Whisper large-v3 word error rate (reversed) | 0.48 (0.15–0.74) | 0.80 |
| Whisper base.en word error rate (reversed) | 0.66 (0.42–0.84) | 0.91 |

95% intervals come from 2,000 bootstrap resamples.

**Win, Applicant 16** (Marathi, India).
- A clear accent, but easy to follow.
- Hume scored them 3.4 / 5, just above the line, and they were advanced. I rated them 4 / 5.
- Transcripts can't separate the 4 applicants I wouldn't advance: Whisper large-v3's word error rates for them are 0%, 7%, 9% and 25%. Catching all four by word errors would send all 34 to review (12 with base.en). Hume's rule sends 8.

**Miss, Applicants 21 and 13.** Both got 3.0 / 5.
- **Applicant 21** (Igbo, Nigeria) has mispronunciations and unclear words. I rated them 2 / 5 and wouldn't advance.
- **Applicant 13** (Hindi, India) has a strong accent but is much easier to follow. I rated them 4 / 5 and would advance.
- **Why it missed:** Hume's "easy to understand" leans on accent more than my ratings do.
  - Hume's score and its accent answer move together at ρ = −0.85; my two ratings at −0.76.
  - Hume's accent answer alone predicts my "advance" almost as well (AUC 0.95).
- **Rewording didn't fix it.** A second run asked "setting the accent itself aside…" and told the model that an accent alone is not a problem ([results](data/results/saa_v2/)). Its scores barely moved: Applicant 13 went from 3.00 to 3.08.
- Both applicants land in recruiter review, so this miss costs listening time, not a hire.

**Timestamps.** I also tried Hume's `span` question ("when does the speaker say a word that is hard to understand or pronounced wrongly?") on the 8 applicants in review ([results](data/results/saa_span/)). It marked a moment in only 2 of them, and one of those spans was 30 seconds long. So the queue doesn't point recruiters to a moment yet.

**Limits.**
- One rater: me.
- The line was set on the same 34 recordings it is measured on.
- Read-aloud speech only.
- Week one with a customer would reset the line on their recruiters' ratings and check the score against post-hire call quality.

## The app

Three views:

1. **Applicants (decision queue).** Recruiter review first, ranked by the rule. Each row shows the score, the line and what to listen for (mispronounced words, pauses). Advance and Reject buttons are on every row.
2. **Add applicant (upload & ask).** Record or upload a file and get every answer's probabilities.
3. **Accuracy (agreement).** My labels next to the model's, with the disagreements listed first.

Everything except a live upload is served from the cached responses in `data/results/`, so the app keeps working after the API key is disabled. Without a key, Add applicant still records or uploads, but shows random demo numbers under a banner that says so; the stored results for the 34 applicants are real.

The hosted app is a static copy of the same page on GitHub Pages, built by [scripts/build_static.py](scripts/build_static.py): it writes `index.html` and the API's answers as files in `data/app/`. Live scoring needs the server below and a key.

## Running it

```bash
uv sync
cp .env.example .env          # optional: add HUME_API_KEY for live uploads
uv run uvicorn app.server:app --port 8000
```

Reproduce the results from the cached responses (no API key needed):

```bash
uv run python -m triage.saa_agreement      # writes saa_agreement.json and saa_table.csv
```

Re-run Hume (needs a key; skips recordings that already have a cached response):

```bash
uv run python -m triage.saa_run v1         # the five questions above
uv run python -m triage.saa_run v2         # the accent-aside rewording
uv run python -m triage.saa_run span       # timestamps, review applicants only
```

## Layout

| Path | What |
|---|---|
| `app/` | The app: FastAPI server and one HTML page |
| `index.html`, `data/app/` | Static copy for GitHub Pages (generated) |
| `triage/saa_run.py` | Questions, context and the Hume calls |
| `triage/saa_agreement.py` | Business rule, agreement metrics, results table |
| `triage/saa_build.py` | How the 34 speakers were picked from the archive |
| `labeler/` | Blind labeling page |
| `data/clips/saa/` | The 34 recordings and their metadata |
| `data/labels/saa/` | My blind labels |
| `data/results/` | Raw Hume responses with run IDs, Whisper transcripts, summary and table |

Cost: about 2,800 tokens per recording, about $0.0013 per applicant for all five questions.

## Data license

Recordings are from the Speech Accent Archive: Weinberger, S. H. (2015), *Speech Accent Archive*, George Mason University, https://accent.gmu.edu. They are licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) and included here unchanged for non-commercial use.
