#!/usr/bin/env python3
"""Step 1: turn a syllabus into structured JSON with the Claude API.

usage:
  python extract.py private/cis105.txt -o cache/cis105.json        # calls the API (needs ANTHROPIC_API_KEY)
  python extract.py private/cis105.txt -o cache/cis105.json --use-cached   # reuse an earlier output, no API call
  python extract.py private/cis105.txt --dry-run                    # print the prompt only

The model is told to quote the syllabus for every value and to return null for anything the syllabus
does not say. validate.py then re-checks every quote against the text, so a made-up value is caught.
"""
import argparse, json, os, re, sys
from pathlib import Path

MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
SCHEMA = (Path(__file__).parent / "schema.md").read_text()

PROMPT = """You are extracting structured data from a university course syllabus.

Return ONE JSON object in exactly the format below, and nothing else.

Rules:
1. Every "source" must be an exact, contiguous quote copied from the syllabus. Do not reword, merge or fix it.
2. If the syllabus does not say something, use null for the value and for its source. Never guess or fill a gap.
   Do not invent exam dates, quiz schedules or point values.
3. If the syllabus contains an apparent mistake (for example a last day of class in a past year), report it as written.
   Do not correct it.
4. due.basis is "stated" when a date is printed next to the item, "rule" when it follows from a stated rule
   plus a weekday or week range, "week" when only a week number is given (put the week number in the item's "week" field
   and set the date value to null), and "missing" when nothing is given.
5. Use the grade category names exactly as the grading section prints them.

Format:
{schema}

Syllabus:
<syllabus>
{text}
</syllabus>"""


def build_prompt(text):
    return PROMPT.format(schema=SCHEMA, text=text)


def parse_json(reply):
    """The model may wrap JSON in prose or a code fence. Take the outermost object."""
    m = re.search(r"\{.*\}", reply, flags=re.S)
    if not m:
        raise ValueError("no JSON object in the reply")
    return json.loads(m.group(0))


def extract(text, client, retries=1):
    prompt = build_prompt(text)
    last = None
    for _ in range(retries + 1):
        msg = client.messages.create(model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": prompt}])
        reply = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        try:
            return parse_json(reply)
        except ValueError as e:
            last = e
            prompt += "\n\nYour last reply was not valid JSON. Return only the JSON object."
    raise last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("syllabus")
    ap.add_argument("-o", "--out")
    ap.add_argument("--use-cached", action="store_true", help="copy the output already at --out instead of calling the API")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    text = Path(a.syllabus).read_text(encoding="utf-8")
    if a.dry_run:
        print(build_prompt(text)[:3000], "\n...")
        return
    if a.use_cached:
        if not (a.out and Path(a.out).exists()):
            sys.exit("--use-cached needs an existing --out file")
        print("using cached extraction:", a.out)
        return
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY, or run with --use-cached.")
    import anthropic
    ex = extract(text, anthropic.Anthropic())
    out = a.out or "extraction.json"
    Path(out).write_text(json.dumps(ex, indent=1))
    print("wrote", out, f"({len(ex.get('items', []))} items)")


if __name__ == "__main__":
    main()
