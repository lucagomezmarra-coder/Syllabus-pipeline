#!/usr/bin/env python3
"""Check an extraction against its syllabus text. Plain code, no AI.

usage: validate.py extraction.json syllabus.txt [-o flags.json]

Exit code 0 even when flags are raised; the flags are the product. Exit code 2 means the file is malformed.
"""
import argparse, json, re, sys
from collections import Counter
from datetime import date

SEV = {"high": 0, "medium": 1, "low": 2}


def norm(s):
    """Lowercase, unify quotes and dashes, collapse whitespace so a quote can be matched to the source."""
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("‐", "-").replace("‑", "-").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def parse(d):
    try:
        y, m, dd = map(int, d.split("-"))
        return date(y, m, dd)
    except Exception:
        return None


def validate(ex, text, term_year=None):
    flags = []
    course = ex.get("course", "?")
    src = norm(text)

    def flag(sev, issue, detail, action):
        flags.append(dict(severity=sev, course=course, issue=issue, detail=detail, action=action))

    # 1. every quoted source must actually appear in the syllabus
    def check_quote(label, q):
        if q and norm(q) not in src:
            flag("high", "Quote not found in syllabus", f"{label}: \"{q[:90]}\"",
                 "The extractor may have invented or reworded this value. Treat it as unverified.")

    for k in ("start", "last_day"):
        t = ex.get("term", {}).get(k, {})
        check_quote(f"term.{k}", t.get("source"))
    for w in ex.get("weights", []):
        check_quote(f"weight {w['group']}", w.get("source"))
    check_quote("grade scale", ex.get("scale", {}).get("source"))
    check_quote("due rule", (ex.get("due_rule") or {}).get("source"))
    for it in ex.get("items", []):
        for f in ("due", "points"):
            check_quote(f"{it['title']} {f}", it.get(f, {}).get("source"))

    # 2. weights add to 100
    tot = sum(w["weight"] for w in ex.get("weights", []) if w.get("weight") is not None)
    if abs(tot - 100) > 0.01:
        flag("high", "Grade weights do not add to 100", f"They add to {tot:g}.", "Check the grading section by hand.")

    # 3. every item belongs to a weighted group
    groups = {w["group"] for w in ex.get("weights", [])}
    for g in sorted({it["group"] for it in ex.get("items", [])} - groups):
        flag("medium", "Item category has no weight", f"\"{g}\" appears on items but not in the grade weights.",
             "Add the category or fix the item.")
    for g in sorted(groups - {it["group"] for it in ex.get("items", [])}):
        flag("medium", "Weighted category has no items", f"\"{g}\" is {next(w['weight'] for w in ex['weights'] if w['group'] == g):g}% of the grade but no items were found.",
             "Ask the instructor how many and when.")

    # 4. grade scale: descending, covers 0, no repeats
    cuts = ex.get("scale", {}).get("cutoffs", [])
    mins = [c["min"] for c in cuts]
    if not cuts:
        flag("high", "No grade scale found", "", "Find the scale in the syllabus.")
    else:
        if min(mins) != 0:
            flag("medium", "Grade scale has a gap at the bottom", f"Lowest cutoff is {min(mins):g}, not 0.", "Check the lowest letter grade.")
        if len(set(mins)) != len(mins) or mins != sorted(mins, reverse=True):
            flag("medium", "Grade scale is out of order or repeats", str(mins), "Check the table.")

    # 5. dates
    t0 = parse(ex.get("term", {}).get("start", {}).get("value") or "")
    t1 = parse(ex.get("term", {}).get("last_day", {}).get("value") or "")
    if t0 and t1 and t1 < t0 and t1.year == t0.year:
        flag("high", "Last class day is before the start", f"{t1} < {t0}", "Fix the term dates.")
    ys = Counter(parse(it["due"]["value"]).year for it in ex.get("items", []) if it.get("due", {}).get("value") and parse(it["due"]["value"]))
    term_year = (term_year or (t0.year if t0 else None)
                 or (ys.most_common(1)[0][0] if ys else None) or date.today().year)
    year_flagged = False
    if t1 and t1.year != term_year:
        year_flagged = True
        flag("high", "Last class day is in a different year", f"The syllabus gives the last day as {t1}; the term is {term_year}.",
             "Probably a leftover from a prior term. Confirm in Canvas.")
    last_in_text = re.findall(r"(?:last official day|last day of class)[^.]{0,60}?(20\d\d)", text, flags=re.I)
    for y in last_in_text:
        if not year_flagged and int(y) != term_year:
            flag("high", "Syllabus text shows last year's date",
                 f"A last-day statement says {y}; the term is {term_year}, but the extraction shows a different year.",
                 "The extractor may have silently corrected a mistake in the syllabus. Confirm the real date.")
            break
    for it in ex.get("items", []):
        d = it.get("due", {}).get("value")
        if d is None:
            continue
        dd = parse(d)
        if dd is None:
            flag("medium", "Unreadable due date", f"{it['title']}: {d}", "Fix the date.")
        elif t0 and t1 and t1 >= t0 and not (t0 <= dd <= t1):  # skipped when the last day itself is already flagged
            flag("medium", "Due date outside the term", f"{it['title']} is due {d}.", "Check the date.")

    dated = [parse(it["due"]["value"]) for it in ex.get("items", []) if it.get("due", {}).get("value")]
    dated = [d for d in dated if d]
    if t0 and dated:
        end = t1 if (t1 and t1 >= t0) else max(dated)  # a bad last day cannot be used to size the term
        have = {(d - t0).days // 7 for d in dated}
        empty = [w for w in range((end - t0).days // 7 + 1) if w not in have]
        if empty:
            from datetime import timedelta
            names = [f"week {w + 1} ({(t0 + timedelta(days=7 * w)).strftime('%b %-d')})" for w in empty]
            flag("low", f"{len(empty)} week(s) have no work listed", ", ".join(names),
                 "Check Canvas for anything posted that the syllabus left out.")

    # 6. missing information
    by_week = [it for it in ex.get("items", []) if it.get("due", {}).get("basis") == "week"]
    if by_week and ex.get("term", {}).get("start", {}).get("value") is None:
        flag("high", f"{len(by_week)} items are dated only by week number",
             "The syllabus lists weeks but never says which calendar date week 1 starts.",
             "Confirm the first day of week 1, then set it in overrides.json.")
    for kw in ("final reflection", "final exam", "midterm"):
        if kw in src and not any(kw in norm(it["title"]) for it in ex.get("items", [])):
            flag("medium", f"The syllabus mentions a \"{kw}\" but no item was found",
                 "It has no date or weight in the extracted schedule.", "Ask the instructor when it is due and what it counts for.")
    missing_d = [it["title"] for it in ex.get("items", [])
                 if it.get("due", {}).get("value") is None and it.get("due", {}).get("basis") != "week"]
    if missing_d:
        flag("medium", f"{len(missing_d)} items have no due date", "; ".join(missing_d[:4]) + (" ..." if len(missing_d) > 4 else ""),
             "Ask the instructor or check Canvas.")
    missing_p = [it["title"] for it in ex.get("items", []) if it.get("points", {}).get("value") is None]
    if missing_p:
        flag("low", f"{len(missing_p)} items have no point value", "Items are weighted equally inside their category.",
             "Check Canvas for real point values.")
    inferred = [it["title"] for it in ex.get("items", []) if it.get("due", {}).get("basis") == "rule"]
    if inferred:
        flag("low", f"{len(inferred)} due dates come from a rule, not a stated date",
             "The date was worked out from a week range and weekday instead of being printed next to the item.",
             "Spot check a few against Canvas.")

    # 7. duplicates
    seen = Counter((it["title"], it.get("due", {}).get("value")) for it in ex.get("items", []))
    for (title, d), n in seen.items():
        if n > 1:
            flag("low", "Duplicate item", f"\"{title}\" appears {n} times for {d}.", "Remove the extra row.")

    flags.sort(key=lambda f: SEV[f["severity"]])
    for i, f in enumerate(flags, 1):
        f["id"] = f"f{i:02d}"
    return flags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("extraction")
    ap.add_argument("syllabus")
    ap.add_argument("-o", "--out")
    ap.add_argument("--term-year", type=int, help="year the term actually runs in; defaults to the term start or today's year")
    a = ap.parse_args()
    try:
        ex = json.load(open(a.extraction))
        text = open(a.syllabus, encoding="utf-8").read()
        flags = validate(ex, text, a.term_year)
    except (KeyError, TypeError, ValueError) as e:
        print("malformed extraction:", repr(e), file=sys.stderr)
        sys.exit(2)
    if a.out:
        json.dump(flags, open(a.out, "w"), indent=1)
    for f in flags:
        print(f"[{f['severity']:6}] {f['course']}: {f['issue']}")
    print(f"{len(flags)} flags")


if __name__ == "__main__":
    main()
