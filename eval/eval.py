#!/usr/bin/env python3
"""Score an extraction against hand-checked labels. usage: eval.py [--labels DIR] [--extractions DIR] [--syllabi DIR]   (run from the repo root; defaults score the demo)

Prints a table and writes eval/results.md. Run it on cached outputs for a sanity check,
and on a fresh extract.py run to measure the model.
"""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from validate import validate

def score(ex, text, lab):
    term_year = lab.get("term_year", 2026)
    out = []
    got = {w["group"]: w["weight"] for w in ex["weights"]}
    out.append(("Grade weights", sum(got.get(g) == w for g, w in lab["weights"].items()), len(lab["weights"])))
    cut = {c["letter"]: c["min"] for c in ex["scale"]["cutoffs"]}
    out.append(("Grade scale cutoffs", sum(cut.get(l) == m for l, m in lab["scale"].items()), len(lab["scale"])))
    t = ex["term"]
    ok = (t["start"]["value"] == lab["term_as_printed"]["start"]) + (t["last_day"]["value"] == lab["term_as_printed"]["last_day"])
    out.append(("Term dates as printed", ok, 2))
    items = {i["title"]: i for i in ex["items"]}
    if "week_of_item" in lab:
        n = sum(items.get(k, {}).get("week") == v for k, v in lab["week_of_item"].items())
        out.append(("Week numbers (sampled items)", n, len(lab["week_of_item"])))
    if "date_of_item" in lab:
        n = sum(items.get(k, {}).get("due", {}).get("value") == v for k, v in lab["date_of_item"].items())
        out.append(("Due dates (sampled items)", n, len(lab["date_of_item"])))
    flags = validate(ex, text, term_year)
    blob = [(f["issue"] + " " + f["detail"]).lower() for f in flags]
    found, missed = [], []
    for p in lab["problems"]:
        (found if any(p["match"].lower() in b for b in blob) else missed).append(p["name"])
    out.append(("Known problems flagged", len(found), len(lab["problems"])))
    quotes_bad = [f for f in flags if f["issue"].startswith("Quote not found")]
    out.append(("Quotes verbatim in syllabus", 1 if not quotes_bad else 0, 1))
    return out, missed

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--labels", default="eval/labels")
    ap.add_argument("--extractions", default="samples")
    ap.add_argument("--syllabi", default="samples")
    ap.add_argument("--results", default="eval/results.md")
    a = ap.parse_args()
    root = Path.cwd()
    lines = ["| Course | Check | Score |", "|---|---|---|"]
    misses = []
    for lf in sorted((root / a.labels).glob("*.json")):
        lab = json.load(open(lf))
        ex = json.load(open(root / a.extractions / lf.name))
        text = (root / a.syllabi / (lf.stem + ".txt")).read_text(encoding="utf-8")
        rows, missed = score(ex, text, lab)
        for name, k, n in rows:
            lines.append(f"| {lab['course']} | {name} | {k}/{n} |")
        misses += [(lab["course"], m) for m in missed]
    lines += ["", "Problems the validator did not flag (a person has to catch these):", ""]
    lines += [f"- {c}: {m}" for c, m in misses] or ["- none"]
    res = "\n".join(lines)
    print(res)
    (root / a.results).write_text(res + "\n")

if __name__ == "__main__":
    main()
