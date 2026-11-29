# Syllabus Pipeline

Turns a messy course syllabus into a checked, reviewable semester plan: due dates, grade weights, and a running grade.

Syllabi are inconsistent. One gives dates, another gives only week numbers, and some print last year's date or leave out the exams. A language model can read them quickly, but it can also quietly fill a gap with a guess. This project uses the model for reading and plain code for checking, and it keeps a person in the loop for every judgment call.

## How it works

```
syllabus.txt
   |  1. extract.py     Claude reads it and returns JSON. Every value carries the exact quote it came from,
   |                    and anything the syllabus does not say is null.
   v
extraction.json
   |  2. validate.py    Plain code, no AI. Re-checks every quote against the syllabus and re-checks the numbers.
   v
flags
   |  3. overrides.json A person decides what to do about each flag. Each decision is stored and shown as an assumption.
   v
   |  4. build.py       Resolves week numbers to dates, applies overrides and optional scores, and writes the data files
   v                    for the dashboard (assignments, weights, scales, courses, flags).
dashboard data
   |  5. eval/eval.py   Scores the extraction against hand-checked labels.
```

### What the validator checks

- every quoted source appears in the syllabus text (catches invented or reworded values)
- grade weights add to 100, every weighted category has items, and every item belongs to a weighted category
- the grade scale is ordered, has no repeats, and reaches 0
- the last class day is not in a different year than the term, including when the extractor silently corrects it
- due dates fall inside the term, and no week of the term is empty
- items dated only by week number when the syllabus never says when week 1 starts
- a "midterm", "final exam" or "final reflection" mentioned in the text but missing from the schedule
- missing point values and duplicate items

## Try it on the demo

```bash
python -m unittest discover -s tests -v          # 14 tests, no API key needed
python validate.py samples/demo.json samples/demo.txt
python eval/eval.py
python build.py samples/demo.json:samples/demo.txt \
    --overrides samples/overrides_demo.json --scores samples/scores_demo.csv \
    --as-of 2027-02-20 -o output/demo
```

`samples/demo.txt` is a fictional syllabus with deliberate problems: last class day printed with the wrong year, a midterm with a weight but no date, an empty week, and a late-work policy that contradicts itself.

## Use it on a real syllabus

```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...                        # keep it out of git; .env is ignored
python extract.py private/mycourse.txt -o cache/mycourse.json
python validate.py cache/mycourse.json private/mycourse.txt --term-year 2026
# review the flags, record decisions in private/overrides.json
python build.py cache/mycourse.json:private/mycourse.txt --overrides private/overrides.json -o output/
```

`private/`, `cache/` and `output/` are git-ignored on purpose. Course materials usually cannot be posted publicly.
`extract.py --use-cached` skips the API call and reuses an earlier output.

## Results

**Fault injection (tests/test_pipeline.py).** The tests start from a clean extraction, break one thing at a time (wrong weights, an invented quote, last year's date, a gap in the scale, a duplicate, an out-of-term date) and check that the right flag appears.

**Demo evaluation (eval/results.md).** The validator flags 3 of the 4 labeled problems in the demo syllabus. It misses the contradictory late-work policy, because spotting a contradiction between two sentences needs reading comprehension, not arithmetic.

**Two real syllabi (not included).** Run on two real first-year course syllabi, the validator raised 9 flags. They included a last class day printed with last year's date, exam and quiz schedules that were never given, a required final reflection that was never scheduled, and a week with nothing listed. Two real problems still needed a person: contradictory attendance limits, and a draft name reused across two projects. These numbers are measured against labels drafted by the project author, so treat them as a sanity check, not a benchmark.

## Where AI helped, and where it did not

- **Helped:** reading two differently formatted syllabi into one structure, including weekly lab lists and a schedule written as prose.
- **Needed a guard:** a model can fill gaps and fix mistakes it should have reported. Requiring a quote for every value, and re-checking quotes in code, makes those cases visible instead of silent.
- **Does not help:** deciding what to do about a gap. Whether to assume one quiz per week, or when week 1 starts, is a judgment call, so it lives in `overrides.json` where it is written down and shown on the dashboard.

## Limits and status

- Cached extractions for the two real syllabi were produced in a Claude chat session, not through the API. `extract.py` is tested against a stand-in client but has not yet been run against the live API, so the first real API run may need prompt adjustments.
- Item point values are rarely in syllabi. Items count equally inside their category unless overridden.
- The grade calculator is only as good as the weights and scale the syllabus states. It does not model drop-lowest rules.
- Text syllabi only. PDFs need a text-extraction step first.

## What I would change next

- Run `extract.py` across several syllabi and compare it to the cached outputs, then report a real error rate.
- Add a check for contradictory policy numbers (attendance limits, late penalties).
- Pull scores from an LMS export instead of a CSV.
