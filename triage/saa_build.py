"""Pick a speaker set from the Speech Accent Archive (GMU, CC BY-NC-SA 4.0) for the
spoken-English hiring screen: everyone reads the same paragraph ("Please call Stella").

Groups: native English speakers with distinct accents; L1 groups that staff US
offshore/nearshore support (Philippines, India, Latin America, Nigeria); other L2s.
Within L2 groups, about half are late learners (onset >= 12, <= 3 years in an
English-speaking country) so comprehensibility spreads out.
Writes data/clips/saa/<id>.mp3 and manifest.json (no labels, no model output).
"""
import json
import random
import urllib.request
from pathlib import Path

import pandas as pd

RAW = Path("data/raw/saa")
OUT = Path("data/clips/saa")
SCRIPT = ("Please call Stella. Ask her to bring these things with her from the store: six spoons of fresh "
          "snow peas, five thick slabs of blue cheese, and maybe a snack for her brother Bob. We also need a "
          "small plastic snake and a big toy frog for the kids. She can scoop these things into three red bags, "
          "and we will go meet her Wednesday at the train station.")


def main():
    rng = random.Random(22)
    d = pd.read_excel(RAW / "speaker_information.xlsx")
    idx = json.loads((RAW / "mp3_index.json").read_text())
    d = d[d.speech_sample.isin(idx)].copy()
    picks = []

    def take(rows, n, group):
        rows = rows[~rows.speech_sample.isin([p["file"] for p in picks])]
        for _, r in rows.sample(n=min(n, len(rows)), random_state=rng.randint(0, 10**6)).iterrows():
            picks.append({"file": r.speech_sample, "group": group, "native_language": r.native_language,
                          "country": r.country, "city": r.city, "age": r.age, "gender": r.gender,
                          "onset_age": r.onset_age, "length_of_residence": r.length_of_residence})

    en = d[d.native_language == "english"]
    for country, city_like in [("jamaica", None), ("singapore", None), ("india", None), ("ireland", None),
                               ("south africa", None), ("new zealand", None), ("australia", None)]:
        take(en[en.country == country], 1, "native English")
    take(en[(en.country == "uk") & en.city.str.contains("glasgow|edinburgh|aberdeen|dundee", case=False, na=False)], 1, "native English")
    take(en[(en.country == "usa") & en.state_or_province.str.contains("alabama|mississippi|georgia|louisiana|tennessee|south carolina", case=False, na=False)], 1, "native English")
    take(en[(en.country == "usa") & en.state_or_province.str.contains("ohio|illinois|minnesota|wisconsin|michigan|iowa", case=False, na=False)], 1, "native English")

    def l2(langs, n, group, country=None):
        rows = d[d.native_language.isin(langs)]
        if country:
            rows = rows[rows.country.isin(country)]
        late = rows[(rows.onset_age >= 12) & (rows.length_of_residence <= 3)]
        take(late, n // 2, group)
        take(rows, n - n // 2, group)

    l2(["tagalog"], 4, "offshore/nearshore support")
    l2(["hindi", "telugu", "tamil", "bengali", "urdu", "marathi", "gujarati"], 5, "offshore/nearshore support")
    l2(["spanish"], 3, "offshore/nearshore support",
       ["mexico", "colombia", "guatemala", "honduras", "el salvador", "peru", "dominican republic", "costa rica", "nicaragua"])
    l2(["yoruba", "igbo", "hausa"], 2, "offshore/nearshore support", ["nigeria"])
    for langs in (["mandarin"], ["arabic"], ["vietnamese"], ["korean"], ["russian"], ["portuguese"]):
        l2(langs, 2, "other L2")

    OUT.mkdir(parents=True, exist_ok=True)
    man = []
    for i, p in enumerate(picks, 1):
        cid = f"cand_{i:02d}"
        dst = OUT / f"{cid}.mp3"
        if not dst.exists():
            urllib.request.urlretrieve(idx[p["file"]]["download"], dst)
        man.append({"id": cid, "script": SCRIPT, **{k: (None if pd.isna(v) else v) for k, v in p.items()}})
    rng.shuffle(man)  # labeling order carries no group information
    (OUT / "manifest.json").write_text(json.dumps(man, indent=1, default=str))
    print(len(man), "clips")


if __name__ == "__main__":
    main()
