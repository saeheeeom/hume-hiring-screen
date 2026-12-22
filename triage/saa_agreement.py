"""Hiring screen: Hume vs Saehee's blind labels on the 34 Speech Accent Archive clips.

Writes data/results/saa_agreement.json (summary) and data/results/saa_table.csv
(one row per candidate). Whisper word error rates come from transcripts in
data/results/whisper/ (whisper-large-v3 and whisper-base.en, run on a GPU).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from triage.text import wer

LABELS = Path("data/labels/saa/saehee.json")
JOBS = Path("data/results/whisper")
OUT = Path("data/results")
# Business rule: advance automatically only if Hume's "easy to understand" >= ADVANCE_AT (0-4 scale; 3.3 of 5)
# AND fewer than MISPRONOUNCED_MAX of listeners would hear a mispronounced word. Everyone else goes to a
# recruiter; nothing is rejected automatically. Accent is never part of the rule.
ADVANCE_AT = 2.3
MISPRONOUNCED_MAX = 0.65


def decide(comprehensibility: float, mispronounced: float) -> bool:
    return comprehensibility >= ADVANCE_AT and mispronounced < MISPRONOUNCED_MAX
RNG = np.random.default_rng(0)


def answers(folder, prefix):
    rows = {}
    for f in sorted(Path(folder).glob("*.json")):
        r = json.loads(f.read_text())
        rows[r["id"]] = {prefix + k: v["score"] if v["type"] == "score" else v["noul"]
                         for k, v in r["response"]["answers"].items()}
        rows[r["id"]].update({k: r[k] for k in ("group", "native_language", "country", "script")})
    return pd.DataFrame(rows).T


def spearman(a, b):
    return float(pd.Series(a).rank().corr(pd.Series(b).rank()))


def ci(a, b, n=2000):
    a, b = np.asarray(a, float), np.asarray(b, float)
    bs = [spearman(a[i], b[i]) for i in (RNG.integers(0, len(a), len(a)) for _ in range(n))]
    return [round(float(x), 2) for x in np.nanpercentile(bs, [2.5, 97.5])]


def auc(y, s):
    y, r = np.asarray(y, bool), pd.Series(np.asarray(s, float)).rank().values
    p, n = y.sum(), (~y).sum()
    return float((r[y].sum() - p * (p + 1) / 2) / (p * n))


def main():
    lab = json.loads(LABELS.read_text())
    v1 = answers("data/results/saa", "hume_")
    v2 = answers("data/results/saa_v2", "hume_v2_").drop(columns=["group", "native_language", "country", "script"])
    df = v1.join(v2)
    for k in ("comprehensibility", "accent", "advance"):
        df["saehee_" + k] = [lab[i][k] for i in df.index]
    df["saehee_note"] = [lab[i]["note"] for i in df.index]
    for m in ("whisper-large-v3", "whisper-base.en"):
        p = JOBS / f"saa_asr_{m}.json"
        if p.exists():
            t = json.loads(p.read_text())["text"]
            df[f"wer_{m}"] = [wer(df.at[i, "script"], t[i]) for i in df.index]
    num = [c for c in df.columns if c.startswith(("hume_", "wer_", "saehee_comp", "saehee_acc"))]
    df[num] = df[num].astype(float)
    df["decision"] = ["advance" if decide(c, m) else "recruiter review"
                      for c, m in zip(df.hume_comprehensibility, df.hume_mispronounced)]

    y = df.saehee_advance.astype(bool)
    signals = {"hume_comprehensibility": 1, "hume_v2_comprehensibility": 1, "hume_v2_caller_understands": 1,
               "hume_fluency": 1, "hume_mispronounced": -1, "hume_hesitation": -1, "hume_accent": -1}
    signals.update({c: -1 for c in df.columns if c.startswith("wer_")})
    summary = {
        "n": len(df),
        "saehee_comprehensibility_vs_accent": round(spearman(df.saehee_comprehensibility, df.saehee_accent), 2),
        "hume_comprehensibility_vs_accent": round(spearman(df.hume_comprehensibility, df.hume_accent), 2),
        "spearman_with_saehee_comprehensibility": {
            c: {"rho": round(s * spearman(df[c], df.saehee_comprehensibility), 2),
                "ci95": sorted(s * x for x in ci(df[c], df.saehee_comprehensibility))} for c, s in signals.items()},
        "spearman_hume_accent_vs_saehee_accent": round(spearman(df.hume_accent, df.saehee_accent), 2),
        "auc_saehee_advance": {c: round(auc(y, s * df[c]), 2) for c, s in signals.items()},
        "rule": {"advance_at": ADVANCE_AT, "mispronounced_max": MISPRONOUNCED_MAX,
                 "advance": int((df.decision == "advance").sum()),
                 "recruiter_review": int((df.decision != "advance").sum()),
                 "advanced_but_saehee_would_not": df.index[(df.decision == "advance") & ~y].tolist(),
                 "reviewed_but_saehee_would_advance": df.index[(df.decision != "advance") & y].tolist()},
    }
    OUT.joinpath("saa_agreement.json").write_text(json.dumps(summary, indent=1))
    # Results table: Hume score answers moved from the API's 0-4 level index to 1-5, like my labels.
    t = df.sort_values("hume_comprehensibility", ascending=False).copy()
    t.index = ["Applicant " + i.split("_")[1].lstrip("0") for i in t.index]
    table = pd.DataFrame({
        "native_language": t.native_language, "country": t.country,
        "my_easy_to_understand_1to5": t.saehee_comprehensibility, "my_accent_1to5": t.saehee_accent,
        "my_decision": t.saehee_advance.map({True: "advance", False: "do not advance"}),
        "hume_easy_to_understand_1to5": t.hume_comprehensibility + 1,
        "hume_p_mispronounced": t.hume_mispronounced,
        "screen_decision": t.decision,
        "agrees_with_me": [(d == "advance") == bool(a) for d, a in zip(t.decision, t.saehee_advance)],
        "hume_accent_1to5": t.hume_accent + 1, "hume_fluency_1to5": t.hume_fluency + 1,
        "hume_p_hesitation": t.hume_hesitation,
        "hume_v2_easy_to_understand_1to5": t.hume_v2_comprehensibility + 1,
        "hume_v2_p_caller_understands": t.hume_v2_caller_understands,
        **{f"wer_{c[4:]}": t[c] for c in t.columns if c.startswith("wer_")},
        "my_note": t.saehee_note})
    table.round(2).to_csv(OUT / "saa_table.csv", index_label="applicant")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
