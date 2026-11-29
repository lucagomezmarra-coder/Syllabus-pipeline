# Extraction format

Every extracted value carries the exact syllabus text it came from. If the syllabus does not say, the
value is `null` and the source is `null`. The extractor must never fill a gap with a guess.

```json
{
  "course": "BUS 210",
  "title": "Introduction to Entrepreneurship",
  "term": {
    "start":    {"value": "2027-01-11", "source": "exact quote or null"},
    "last_day": {"value": "2027-04-29", "source": "exact quote or null"}
  },
  "weights": [
    {"group": "Problem Sets", "weight": 25, "source": "Problem Sets (25%)"}
  ],
  "due_rule": {"value": "Friday 17:00", "source": "quote of the rule, or null if there is none"},
  "scale": {
    "source": "quote of the grade table",
    "cutoffs": [{"letter": "A", "min": 93}]
  },
  "items": [
    {
      "title": "Problem Set 2",
      "group": "Problem Sets",
      "week": null,
      "due": {"value": "2027-01-22", "basis": "stated | rule | week | missing", "source": "quote or null"},
      "points": {"value": null, "basis": "stated | missing", "source": "quote or null"}
    }
  ]
}
```

`basis` says how a date or point value was obtained:

- `stated`: the syllabus gives it directly.
- `rule`: it follows from a stated rule (for example "all deliverables are due Friday" plus the week range).
- `week`: only a week number is given. Put the number in `week` and set `value` to `null`. A later step turns it into a date once
  someone confirms when week 1 starts.
- `missing`: the syllabus does not say. `value` is `null`.

The validator never trusts the extractor. It re-checks every quote against the syllabus text and every
number against the other numbers.
