"""Run the keyword screen in patterns.py over one item."""
from __future__ import annotations

import re

from . import patterns

COMPILED = {g: [re.compile(p, re.I) for p in ps] for g, ps in patterns.GROUPS.items()}


def fields(item: dict) -> dict[str, str]:
    return {"title": item.get("title") or "", "summary": item.get("summary") or "", "agency": item.get("agency") or ""}


def screen(item: dict) -> list[dict]:
    """Every pattern hit in the item's fields, then its full text: [{'group', 'field', 'match', 'context'}]."""
    hits = []
    for field, text in list(fields(item).items()) + [("text", item.get("text") or "")]:
        for group, rxs in COMPILED.items():
            for rx in rxs:
                m = rx.search(text)
                if m:
                    a, b = max(0, m.start() - 120), min(len(text), m.end() + 120)
                    hits.append({"group": group, "field": field, "match": m.group(0), "context": text[a:b]})
    return hits


def passes(item: dict) -> bool:
    return bool(screen(item))
