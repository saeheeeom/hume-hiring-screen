"""Blind labeling for the hiring-screen set (Speech Accent Archive clips).

Shows audio and the paragraph only: never native language, country or model output.
Run:  uv run uvicorn labeler.saa_server:app --port 8767
Open: http://localhost:8767/?rater=saehee
"""
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
CLIPS = ROOT / "data" / "clips" / "saa"
LABELS = ROOT / "data" / "labels" / "saa"
LABELS.mkdir(parents=True, exist_ok=True)
MANIFEST = {m["id"]: m for m in json.loads((CLIPS / "manifest.json").read_text())}
RATER_RE = re.compile(r"^[a-z0-9_-]{1,32}$")

app = FastAPI()


def _path(r: str) -> Path:
    if not RATER_RE.match(r):
        raise HTTPException(400, "rater must be lowercase letters, digits, - or _")
    return LABELS / f"{r}.json"


def _load(r: str) -> dict:
    p = _path(r)
    return json.loads(p.read_text()) if p.exists() else {}


@app.get("/", response_class=HTMLResponse)
def index():
    return (Path(__file__).parent / "saa_index.html").read_text()


@app.get("/api/clips")
def clips(rater: str):
    ids = sorted(MANIFEST)
    random.Random(f"saa-{rater}").shuffle(ids)
    done = _load(rater)
    return [{"n": i + 1, "id": cid, "script": MANIFEST[cid]["script"], "label": done.get(cid)}
            for i, cid in enumerate(ids)]


@app.get("/audio/{cid}")
def audio(cid: str):
    if cid not in MANIFEST:
        raise HTTPException(404)
    return FileResponse(CLIPS / f"{cid}.mp3", media_type="audio/mpeg")


class Label(BaseModel):
    rater: str
    id: str
    comprehensibility: int
    accent: int
    advance: bool
    note: str = ""


@app.post("/api/label")
def save(lbl: Label):
    if lbl.id not in MANIFEST:
        raise HTTPException(404)
    if not all(1 <= v <= 5 for v in (lbl.comprehensibility, lbl.accent)):
        raise HTTPException(400, "scales are 1-5")
    data = _load(lbl.rater)
    rec = lbl.model_dump(exclude={"rater"})
    rec["labeled_at"] = datetime.now(timezone.utc).isoformat()
    data[lbl.id] = rec
    _path(lbl.rater).write_text(json.dumps(data, indent=1))
    return {"saved": len(data), "total": len(MANIFEST)}
