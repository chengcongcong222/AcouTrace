"""Validate the committed review against disk, including URL/PNG and run IDs."""
import csv
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

base = Path(__file__).resolve().parents[1]
review = base / "review"
evidence = base / "evidence"
rc = evidence / "rc"
manifest = evidence / "manifest.csv"
source = json.loads((rc / "system.json").read_bytes())["build"]["source_revision"]
assert source == "cd9d58049f2320738018fd26a6c8d358df02898a"
for path in [base / "README.md", *review.glob("*.md")]:
    for target in re.findall(r'\]\(([^)#]+)', path.read_text()):
        if "://" not in target:
            assert (path.parent / target).exists(), (path.name, target)
with (review / "acceptance.csv").open(encoding="utf-8-sig") as stream:
    entries = list(csv.reader(stream))[1:]
assert len(entries) == 44
for n, row in enumerate(entries, 1):
    assert row[0] == f"A{n:02d}" and len(row) == 13 and all(row[7:])
    assert row[7] == ("BLOCKED" if n == 9 else "PASS") and row[11] == source
    for f in row[9].split(" | "):
        path = base / f
        assert path.exists() or (path == manifest and "--write" in sys.argv), path
pages = {v["name"]:v for v in map(json.loads,(rc / "pages.ndjson").read_text().splitlines())}
assert len(pages) == 20
for name, page in pages.items():
    v = page["viewport"]
    data = (rc / (name + ".png")).read_bytes()
    assert struct.unpack(">II",data[16:24]) == (v["width"],v["height"])
for name in ("delivery", "fusion-windows", "prediction"):
    data = (rc / (name + ".png")).read_bytes()
    assert struct.unpack(">I", data[16:20])[0] == 5953
    start = data.index(b"pHYs") + 4
    assert struct.unpack(">IIB",data[start:start+9]) == (35433,35433,1)
rows = [["path", "bytes", "sha256", "page_or_run"]]
for path in sorted(evidence.rglob("*")):
    if not path.is_file() or path == manifest:
        continue
    data = path.read_bytes()
    label = ""
    if path.parent == rc and path.suffix == ".png" and path.stem in pages:
        label = pages[path.stem]["url"]
    if path.parent == rc / "raw":
        label = path.name.split(".")[0]
    rows.append([path.relative_to(base).as_posix(), str(len(data)), hashlib.sha256(data).hexdigest(), label])
if "--write" in sys.argv:
    with manifest.open("w", newline="") as stream:
        csv.writer(stream, lineterminator="\n").writerows(rows)
with manifest.open() as stream:
    assert list(csv.reader(stream)) == rows
print(f"{len(rows)-1} evidence files, 44 entries, 20 native captures, 3 print panels, local review links verified")
