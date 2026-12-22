"""Spoken-English hiring screen: Upload & ask, Decision queue, Agreement.

Everything except a live upload is served from cached results in data/, so the
app keeps working after the Hume API key is disabled.

Run:  uv run uvicorn app.server:app --port 8000
"""
import json
import os
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

from hume_audio_decisions import DecisionsClient, DecisionsRequest  # noqa: E402

from triage.saa_agreement import ADVANCE_AT, MISPRONOUNCED_MAX, decide  # noqa: E402
from triage.saa_run import QUESTIONS, context  # noqa: E402

DATA = ROOT / "data"
CLIPS = DATA / "clips" / "saa"
MANIFEST = {m["id"]: m for m in json.loads((CLIPS / "manifest.json").read_text())}
LABELS = json.loads((DATA / "labels" / "saa" / "saehee.json").read_text())
AGREE = json.loads((DATA / "results" / "saa_agreement.json").read_text())
JOBS = DATA / "results" / "whisper"
LIVE_LIMIT_PER_HOUR = 20
MAX_BYTES = 25 * 1024 * 1024

app = FastAPI(title="Spoken-English hiring screen")
_calls = defaultdict(list)


def _signals(answers: dict) -> dict:
    return {q: round(float(a["noul"] if a["type"] == "noul" else a["score"]), 3) for q, a in answers.items()}


def _decide(s: dict) -> str:
    """Never an automatic reject: below the line a recruiter listens."""
    return "ADVANCE" if decide(s["comprehensibility"], s["mispronounced"]) else "REVIEW"


def _load(folder: str, cid: str) -> dict:
    return json.loads((DATA / "results" / folder / f"{cid}.json").read_text())


def _cached(cid: str) -> dict:
    r = _load("saa", cid)
    s = _signals(r["response"]["answers"])
    m = MANIFEST[cid]
    return {"id": cid, "duration_s": m["duration_s"], "script": m["script"], "signals": s, "decision": _decide(s),
            "run_ids": [r["response"]["run_id"]], "answers": r["response"]["answers"]}


# recruiter review first, closest to the line first (most likely fine); then advanced, strongest first
QUEUE = sorted((_cached(c) for c in MANIFEST),
               key=lambda it: (it["decision"] != "REVIEW", -it["signals"]["comprehensibility"]))


@app.get("/", response_class=HTMLResponse)
def index():
    return (Path(__file__).parent / "index.html").read_text()


@app.get("/api/config")
def config():
    return {"live": bool(os.getenv("HUME_API_KEY")), "advance_at": ADVANCE_AT, "mispronounced_max": MISPRONOUNCED_MAX,
            "questions": [{"key": k, "type": v.type, "instructions": v.instructions} for k, v in QUESTIONS.items()],
            "context_template": context("<passage>")}


@app.get("/api/queue")
def queue():
    return [{k: v for k, v in it.items() if k != "answers"} for it in QUEUE]


@app.get("/api/sample/{cid}")
def sample(cid: str):
    for it in QUEUE:
        if it["id"] == cid:
            return {**it, "source": "cached"}
    raise HTTPException(404)


@app.get("/audio/{cid}")
def audio(cid: str):
    if cid not in MANIFEST:
        raise HTTPException(404)
    return FileResponse(CLIPS / f"{cid}.mp3", media_type="audio/mpeg")


@app.post("/api/ask")
async def ask(request: Request, file: UploadFile = File(...), script: str = Form("")):
    if not os.getenv("HUME_API_KEY"):
        raise HTTPException(503, "Live analysis is off (the Hume API key for this demo has been disabled). "
                                 "Pick a candidate from the sample batch to see saved results.")
    ip = request.client.host if request.client else "?"
    now = time.time()
    _calls[ip] = [t for t in _calls[ip] if now - t < 3600]
    if len(_calls[ip]) >= LIVE_LIMIT_PER_HOUR:
        raise HTTPException(429, "Live limit reached for this hour; try a sample candidate.")
    name = (file.filename or "upload").lower()
    if not name.endswith((".wav", ".mp3")):
        raise HTTPException(400, "Upload a WAV or MP3 file.")
    body = await file.read()
    if len(body) > MAX_BYTES:
        raise HTTPException(400, "File is over 25 MB.")
    _calls[ip].append(now)
    script = script.strip()[:800]
    ctx = context(script) if script else ("A job applicant for a phone customer-support role serving US callers "
                                          "speaks for a spoken English screening. One speaker.")
    mime = "audio/mpeg" if name.endswith(".mp3") else "audio/wav"
    with tempfile.NamedTemporaryFile(suffix=Path(name).suffix) as tmp:
        tmp.write(body)
        tmp.flush()
        try:
            with open(tmp.name, "rb") as a:
                out = DecisionsClient().decisions.create(file=(Path(name).name, a, mime),
                                                         request=DecisionsRequest(context=ctx, questions=QUESTIONS))
        except Exception as e:  # surface API errors (length limits, bad audio) to the user
            raise HTTPException(502, f"Hume API error: {e}") from e
    r = out.model_dump(mode="json")
    s = _signals(r["answers"])
    return {"id": None, "source": "live", "script": script, "signals": s, "decision": _decide(s),
            "run_ids": [r["run_id"]], "answers": r["answers"]}


def _wer():
    from triage.text import wer
    out = {}
    for m in ("whisper-large-v3", "whisper-base.en"):
        p = JOBS / f"saa_asr_{m}.json"
        if p.exists():
            t = json.loads(p.read_text())["text"]
            out[m] = {c: wer(MANIFEST[c]["script"], t[c]) for c in MANIFEST if c in t}
    return out


@app.get("/api/agreement")
def agreement():
    wer = _wer()
    rows = []
    for it in QUEUE:
        c, m, lab = it["id"], MANIFEST[it["id"]], LABELS[it["id"]]
        v2 = _signals(_load("saa_v2", c)["response"]["answers"])
        rows.append({"id": c, "group": m["group"], "native_language": m["native_language"], "country": m["country"],
                     "hume": it["signals"], "hume_v2": v2, "decision": it["decision"],
                     "me": {k: lab[k] for k in ("comprehensibility", "accent", "advance", "note")},
                     "wer": {k: round(v[c], 3) for k, v in wer.items() if c in v}})
    return {"summary": AGREE, "rows": rows}
