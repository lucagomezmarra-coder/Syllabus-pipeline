#!/usr/bin/env python3
"""Step 4: combine reviewed extractions, overrides and (optional) scores into the dashboard's data files.

usage: build.py cache/cis105.json:private/cis105.txt cache/eng105.json:private/eng105.txt \\
               --overrides overrides.json [--scores scores.csv] [--as-of 2026-11-28] [-o output]

Writes assignments.json, weights.json, scales.json, courses.json and flags.json.
scores.csv columns: course,title,score_pct   (percent earned; blank or missing rows stay ungraded)
"""
import argparse, csv, json, re
from datetime import date, timedelta
from pathlib import Path

from validate import validate

DAYS = {d: i for i, d in enumerate(["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"])}


def iso(s):
    y, m, d = map(int, s.split("-"))
    return date(y, m, d)


def kind_of(title, group):
    t = title.lower()
    for pat, k in [(r"final (draft|exam)", "Final draft" if "draft" in t else "Exam"), (r"^exam", "Exam"), (r"assessment", "Assessment"),
                   (r"aewp", "AEWP"), (r"power draft|mystery genre|submit materials", "Power draft"), (r"knowledge check", "Knowledge check"),
                   (r"quiz|lesson|video|read:|prepar|peer", "Lesson / prep"), (r"lab|practice", "Lab practice")]:
        if re.search(pat, t):
            return k
    return "Item"


def due_for_week(week, start, rule):
    m = re.search(r"(monday|tuesday|wednesday|thursday|friday|saturday|sunday)", (rule or {}).get("value", "") or "", re.I)
    offset = (DAYS[m.group(1).lower()] - start.weekday()) % 7 if m else 6
    return start + timedelta(days=7 * (week - 1) + offset)


def resolve_course(ex, text, ov, scores, as_of):
    course = ex["course"]
    o = ov.get(course, {})
    # term dates: the override wins and is recorded
    start = o.get("term", {}).get("start") or ex["term"]["start"]["value"]
    last = o.get("term", {}).get("last_day") or ex["term"]["last_day"]["value"]
    start_d = iso(start) if start else None
    term_year = start_d.year if start_d else None
    flags = validate(ex, text, term_year)
    rows = []
    for it in ex["items"]:
        d, basis = it["due"]["value"], it["due"]["basis"]
        if basis == "week":
            if not start_d:
                continue
            d = due_for_week(it["week"], start_d, ex.get("due_rule")).isoformat()
            label = "derived: week number + term start"
        else:
            label = "syllabus" if basis == "stated" else "derived: syllabus rule" if basis == "rule" else "missing"
        if d:
            rows.append(dict(course=course, group=it["group"], title=it["title"], kind=kind_of(it["title"], it["group"]),
                             due=d, points=it["points"]["value"] or o.get("default_points", 100), date_basis=label))
    for add in o.get("add_items", []):
        if "repeat" in add:
            r = add["repeat"]
            for w in range(r["weeks"][0], r["weeks"][1] + 1):
                rows.append(dict(course=course, group=r["group"], title=r["title"].format(w=w), kind=r["kind"],
                                 due=due_for_week(w, start_d, ex.get("due_rule")).isoformat(),
                                 points=o.get("default_points", 100), date_basis="assumed: " + r["assumption"]))
        else:
            rows.append(dict(course=course, group=add["group"], title=add["title"], kind=add["kind"], due=add["due"],
                             points=o.get("default_points", 100), date_basis="assumed: " + add["assumption"]))
    rows.sort(key=lambda r: (r["due"], r["title"]))
    for i, r in enumerate(rows, 1):
        r["id"] = f"{course.split()[0].lower()}-{i:03d}"
        pct = scores.get((course, r["title"]))
        r["score"] = None if pct is None else round(pct * r["points"] / 100, 2)
        r["status"] = "graded" if pct is not None else ("upcoming" if r["due"] >= as_of else "ungraded")
    for f in flags:
        res = next((x["text"] for x in o.get("resolutions", []) if x["match"].lower() in (f["issue"] + " " + f["detail"]).lower()), None)
        f["assumption"] = res or "Not resolved. " + f["action"]
        f.pop("action")
    return dict(rows=rows, flags=flags,
                weights=[dict(course=course, group=w["group"], weight=w["weight"]) for w in ex["weights"]],
                scales=[dict(course=course, letter=c["letter"], min=c["min"]) for c in ex["scale"]["cutoffs"]],
                info=dict(course=course, title=ex.get("title", course), term_start=start, last_day=last, as_of=as_of,
                          due_rule=(ex.get("due_rule") or {}).get("value") or "Per the syllabus schedule"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pairs", nargs="+", help="extraction.json:syllabus.txt")
    ap.add_argument("--overrides", default="overrides.json")
    ap.add_argument("--scores")
    ap.add_argument("--as-of", default=date.today().isoformat())
    ap.add_argument("-o", "--out", default="output")
    a = ap.parse_args()
    ov = json.load(open(a.overrides))
    scores = {}
    if a.scores:
        for r in csv.DictReader(open(a.scores)):
            if r.get("score_pct", "").strip():
                scores[(r["course"], r["title"])] = float(r["score_pct"])
    out = dict(assignments=[], weights=[], scales=[], courses=[], flags=[])
    for pair in a.pairs:
        ex_path, txt_path = pair.split(":")
        r = resolve_course(json.load(open(ex_path)), Path(txt_path).read_text(encoding="utf-8"), ov, scores, a.as_of)
        out["assignments"] += r["rows"]; out["weights"] += r["weights"]; out["scales"] += r["scales"]
        out["courses"].append(r["info"]); out["flags"] += r["flags"]
    for i, f in enumerate(out["flags"], 1):
        f["id"] = f"f{i:02d}"
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for k, v in out.items():
        json.dump(v, open(f"{a.out}/{k}.json", "w"), indent=1)
    unmatched = set(scores) - {(r["course"], r["title"]) for r in out["assignments"]}
    print({k: len(v) for k, v in out.items()}, "| unmatched score rows:", len(unmatched))
    for u in sorted(unmatched):
        print("  no item for score row:", u)


if __name__ == "__main__":
    main()
