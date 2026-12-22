"""Build the static copy of the app for GitHub Pages.

Writes index.html (the app page, reading data files instead of the API) and
data/app/*.json (what the API would return). Live scoring is off in this copy.

Run:  uv run python -m scripts.build_static
"""
import json
import os
from pathlib import Path

os.environ.pop("HUME_API_KEY", None)
from app import server  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "app"


def write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, separators=(",", ":")))


def main():
    cfg = server.config()
    cfg["live"] = False
    write(OUT / "config.json", cfg)
    write(OUT / "queue.json", server.queue())
    write(OUT / "agreement.json", server.agreement())
    for cid in server.MANIFEST:
        write(OUT / "sample" / f"{cid}.json", server.sample(cid))
    page = (ROOT / "app" / "index.html").read_text()
    page = page.replace("<head>", '<head>\n<meta name="static-data" content="data/app/">', 1)
    (ROOT / "index.html").write_text(page)
    print(f"wrote index.html and {len(list(OUT.rglob('*.json')))} data files")


if __name__ == "__main__":
    main()
