"""Run from the repo root:  python -m unittest discover -s tests -v

The validator is tested by fault injection: start from a clean extraction of the demo syllabus, break one thing,
and check that the matching flag appears.
"""
import copy, json, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import extract, validate, build  # noqa: E402

TEXT = (ROOT / "samples/demo.txt").read_text()
TEXT_CLEAN = TEXT.replace("April 29, 2026", "April 29, 2027")  # the same syllabus with its printed-year mistake fixed
BASE = json.loads((ROOT / "samples/demo.json").read_text())


def clean():
    """The demo extraction with its known syllabus problems fixed, so each test breaks exactly one thing."""
    ex = copy.deepcopy(BASE)
    ex["term"]["last_day"] = {"value": "2027-04-29", "source": None}
    ex["items"].append({"title": "Midterm Exam", "group": "Midterm Exam",
                        "due": {"value": "2027-03-05", "basis": "stated", "source": None},
                        "points": {"value": None, "basis": "missing", "source": None}})
    return ex


def issues(ex, text=None):
    return [f["issue"] for f in validate.validate(ex, text or TEXT_CLEAN, 2027)]


class ValidatorFaults(unittest.TestCase):
    def test_clean_has_no_serious_flags(self):
        serious = [f for f in validate.validate(clean(), TEXT_CLEAN, 2027) if f["severity"] in ("high", "medium")]
        self.assertEqual(serious, [])

    def test_weights_not_100(self):
        ex = clean(); ex["weights"][0]["weight"] = 30
        self.assertIn("Grade weights do not add to 100", issues(ex))

    def test_invented_quote_is_caught(self):
        ex = clean(); ex["weights"][1]["source"] = "Case Memos (35%)"
        self.assertIn("Quote not found in syllabus", issues(ex))

    def test_last_year_date(self):
        ex = clean(); ex["term"]["last_day"]["value"] = "2026-04-29"
        self.assertIn("Last class day is in a different year", issues(ex))

    def test_silent_year_correction(self):
        """The extractor 'fixes' the syllabus's printed 2026 to 2027. The validator still notices."""
        ex = clean()  # last_day is 2027 in the extraction, but the syllabus text prints 2026
        self.assertIn("Syllabus text shows last year's date", issues(ex, text=TEXT))

    def test_missing_category(self):
        ex = clean(); ex["items"] = [i for i in ex["items"] if i["group"] != "Case Memos"]
        self.assertTrue(any("no items" in i for i in issues(ex)))

    def test_gap_in_grade_scale(self):
        ex = clean(); ex["scale"]["cutoffs"] = [c for c in ex["scale"]["cutoffs"] if c["letter"] != "E"]
        self.assertIn("Grade scale has a gap at the bottom", issues(ex))

    def test_due_date_outside_term(self):
        ex = clean(); ex["items"][0]["due"]["value"] = "2027-09-01"
        self.assertIn("Due date outside the term", issues(ex))

    def test_duplicate_item(self):
        ex = clean(); ex["items"].append(copy.deepcopy(ex["items"][0]))
        self.assertIn("Duplicate item", issues(ex))

    def test_empty_week(self):
        ex = clean()
        self.assertTrue(any("no work listed" in i for i in issues(ex)))  # week 5 of the demo is empty


class Extract(unittest.TestCase):
    def test_parse_json_inside_prose(self):
        self.assertEqual(extract.parse_json('Sure!\n```json\n{"a": 1}\n```'), {"a": 1})

    def test_retry_after_bad_reply(self):
        class Msg:  # minimal stand-in for the API client
            def __init__(self, t): self.content = [type("B", (), {"type": "text", "text": t})()]
        replies = iter(["I could not read it.", json.dumps(BASE)])
        client = type("C", (), {"messages": type("M", (), {"create": lambda self, **k: Msg(next(replies))})()})()
        self.assertEqual(extract.extract(TEXT, client)["course"], "BUS 210")

    def test_prompt_demands_quotes_and_nulls(self):
        p = extract.build_prompt("x")
        self.assertIn("exact, contiguous quote", p); self.assertIn("Never guess", p)


class Build(unittest.TestCase):
    def test_build_demo(self):
        ov = json.loads((ROOT / "samples/overrides_demo.json").read_text())
        r = build.resolve_course(copy.deepcopy(BASE), TEXT, ov, {("BUS 210", "Problem Set 1"): 92.0}, "2027-02-20")
        rows = {x["title"]: x for x in r["rows"]}
        self.assertEqual(rows["Problem Set 1"]["status"], "graded")
        self.assertEqual(rows["Problem Set 1"]["score"], 92.0)
        self.assertEqual(rows["Midterm Exam"]["date_basis"][:7], "assumed")   # a person's override is labeled as an assumption
        self.assertEqual(r["info"]["last_day"], "2027-04-29")              # the override replaced the stale printed year
        self.assertTrue(all(f["assumption"] for f in r["flags"]))


if __name__ == "__main__":
    unittest.main()
