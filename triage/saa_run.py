"""Run Hume on the 34 Speech Accent Archive clips (hiring-screen set).

Run only after the blind labels in data/labels/saa/saehee.json were locked.
Questions are asked in one request, in this fixed order. Raw responses (with
run_id) go to data/results/saa/<id>.json; cached files are never re-requested.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv
from hume_audio_decisions import (DecisionsClient, DecisionsRequest, NoulCriteria, Question_Noul, Question_Score,
                                  Question_Span)

load_dotenv(".env")
CLIPS = Path("data/clips/saa")
RESULTS = Path("data/results/saa")

AMOUNT = ["Not at all", "2", "3", "4", "Extremely"]
QUESTIONS = {
    "comprehensibility": Question_Score(
        instructions="How easy is it to understand what the speaker is saying?", criteria=AMOUNT),
    "accent": Question_Score(
        instructions="How strong is the speaker's accent, compared with General American English?",
        criteria=["No accent", "Slight", "Moderate", "Strong", "Very strong"]),
    "fluency": Question_Score(instructions="How fluently does the speaker read the passage?", criteria=AMOUNT),
    "mispronounced": Question_Noul(
        instructions="Does the speaker mispronounce a word in the passage?",
        criteria=NoulCriteria(
            true="At least one word is pronounced wrongly, such as a sound replaced, dropped or added.",
            false="Every word is pronounced recognizably correctly. An accent alone does not count.",
        ),
    ),
    "hesitation": Question_Noul(instructions="Does the speaker hesitate or pause in the middle of a sentence?"),
}


def context(script: str) -> str:
    return ("A job applicant for a phone customer-support role serving US callers reads a passage aloud "
            f"for a spoken English screening. One speaker.\nPassage: {script}")


# v2: same set, wording that asks listeners to set the accent aside
QUESTIONS_V2 = {
    "comprehensibility": Question_Score(
        instructions="Setting the accent itself aside, how easy is it to understand what the speaker is saying?",
        criteria=AMOUNT),
    "caller_understands": Question_Noul(
        instructions="Would a typical US caller understand this speaker without asking them to repeat anything?"),
    "accent": QUESTIONS["accent"],
}


def context_v2(script: str) -> str:
    return ("A job applicant for a phone customer-support role serving US callers reads a passage aloud "
            "for a spoken English screening. Many applicants speak English with the accent of their own "
            "country; an accent alone is not a problem. What matters is whether callers can follow them. "
            f"One speaker.\nPassage: {script}")


# span: where in the recording a word is hard to understand; asked only for applicants sent to review
QUESTIONS_SPAN = {
    "hard_word": Question_Span(
        instructions="When does the speaker say a word that is hard to understand or pronounced wrongly?"),
}

VARIANTS = {"v1": (QUESTIONS, context, RESULTS), "v2": (QUESTIONS_V2, context_v2, Path("data/results/saa_v2")),
            "span": (QUESTIONS_SPAN, context, Path("data/results/saa_span"))}


def review_ids() -> set[str]:
    from app.server import QUEUE
    return {it["id"] for it in QUEUE if it["decision"] == "REVIEW"}


def ask(client, c, variant="v1"):
    questions, ctx, results = VARIANTS[variant]
    f = results / f"{c['id']}.json"
    if f.exists():
        return json.loads(f.read_text())
    mp3 = CLIPS / f"{c['id']}.mp3"
    req = DecisionsRequest(context=ctx(c["script"]), questions=questions)
    with open(mp3, "rb") as a:
        resp = client.decisions.create(file=(mp3.name, a, "audio/mpeg"), request=req)
    rec = {**c, "context": req.context, "response": resp.model_dump(mode="json")}
    f.write_text(json.dumps(rec, indent=1))
    return rec


def main():
    import sys
    variant = sys.argv[1] if len(sys.argv) > 1 else "v1"
    VARIANTS[variant][2].mkdir(parents=True, exist_ok=True)
    clips = json.loads((CLIPS / "manifest.json").read_text())
    if variant == "span":
        keep = review_ids()
        clips = [c for c in clips if c["id"] in keep]
    client = DecisionsClient()
    with ThreadPoolExecutor(6) as ex:
        recs = list(ex.map(lambda c: ask(client, c, variant), clips))
    tok = sum(r["response"]["received"]["input_tokens"] for r in recs)
    print(f"items {len(recs)}; billed tokens {tok} (~${tok * 0.47 / 1e6:.3f})")


if __name__ == "__main__":
    main()
