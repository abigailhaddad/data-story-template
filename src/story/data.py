"""Stage 1: load one week of items. REPLACE THIS FILE with your own source.

The toy source reads data/sample/<week>.json, a week of invented notices from a made-up "Sample Register". Any
other week is empty, so the scheduled run on this template finds nothing and sends nothing.

Whatever your source is, keep the function week(start) and return a list of dicts with these keys (the rest of
the pipeline relies on them):

    id        short identifier, used as the link text ("SR-2026-0101", "H.R. 3741")
    title     the source's title, as given
    agency    who issued it, as the source names it (render.py makes inverted names readable)
    date      ISO date
    url       link to the item at the source
    summary   the source's own one-line description, or "" (code-only topics use it as the sentence)
    text      the full text, or as much as you have (quotes and names are checked against it)
    actions   [{"date", "text"}] in the source's own wording, or [] (actions.py turns them into plain English)
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from .config import ROOT

SAMPLE = ROOT / "data" / "sample"
FIELDS = ("id", "title", "agency", "date", "url", "summary", "text", "actions")


def week(start: dt.date) -> list[dict]:
    path = SAMPLE / f"{start}.json"
    if not path.exists():
        print(f"toy source: no sample data for the week of {start}; nothing to send", file=sys.stderr)
        return []
    items = json.loads(path.read_text(encoding="utf-8"))["items"]
    for it in items:
        missing = [k for k in FIELDS if k not in it]
        if missing:
            raise ValueError(f"{it.get('id')}: missing {missing}")
    return items


# A week with nothing to send looks exactly like a source that failed or went stale. run.py ends a quiet week only
# after this returns no problems; any problem fails the run (and the notify job opens an issue).
# REPLACE the body for your source: return a list of plain-English problems, [] when the source is fine. Check
# freshness (is the source's newest item recent enough for a week that has ended?) and coverage (did the fetch return
# the usual number of rows, at least a minimum?). Then set FRESHNESS_PLACEHOLDER to False; tests/test_freshness.py
# fails in a topic's repo until you do.
FRESHNESS_PLACEHOLDER = True


def freshness_problems(start: dt.date) -> list[str]:
    """Placeholder for the toy source: its data is the sample files, so it only checks that they are there."""
    if not any(SAMPLE.glob("*.json")):
        return [f"no sample data files in {SAMPLE}"]
    return []
