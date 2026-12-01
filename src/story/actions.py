"""Source wording -> plain English, with duplicates and procedural lines collapsed.

RULES maps a pattern on the source's action text to (plain wording, rank, procedural). Rank orders items for the
lead: a higher rank is a bigger step. Procedural actions ("received", "placed on calendar") are bookkeeping: they
are dropped when anything else happened, shown at most once otherwise, and an item whose only actions are
procedural can't lead. Edit RULES for your source; an action no rule matches is shown as written, cleaned up.
"""
from __future__ import annotations

import datetime as dt
import re

RULES: list[tuple[str, str, int, bool]] = [
    # pattern, plain wording ({date}: the action's date written out; without one, the part after ';' is dropped),
    # rank, procedural
    (r"final rule published\.?(?: effective (?P<date>\d{4}-\d{2}-\d{2}))?", "Final rule; takes effect {date}", 5, False),
    (r"proposed rule published;? comments due (?P<date>\d{4}-\d{2}-\d{2})", "Proposed; comments due {date}", 4, False),
    (r"request for information published;? comments due (?P<date>\d{4}-\d{2}-\d{2})", "Asks for information; comments due {date}", 3, False),
    (r"notice of funding availability published", "Funding offered", 4, False),
    (r"comment period extended to (?P<date>\d{4}-\d{2}-\d{2})", "Comment deadline moved to {date}", 2, False),
    (r"information collection submitted for review", "Paperwork renewal sent for review", 1, False),
    (r"meeting notice published", "Meeting announced", 1, False),
    (r"received in the", "Received", 0, True),
    (r"placed on (?:the )?calendar", "Placed on the calendar", 0, True),
    (r"notice published", "Published", 1, False),
]
_COMPILED = [(re.compile(p, re.I), w, r, proc) for p, w, r, proc in RULES]
MAX_SHOWN = 2


def day(iso: str, with_year: bool = True) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d:%b} {d.day}" + (f", {d.year}" if with_year else "")


def plain(action: dict) -> dict:
    """{'text', 'rank', 'procedural'} for one source action."""
    raw = " ".join((action.get("text") or "").split())
    for rx, words, rank, proc in _COMPILED:
        m = rx.search(raw)
        if m:
            date = (m.groupdict() or {}).get("date")
            text = words.format(date=day(date)) if date else words.split(";")[0]   # no date: drop the dated part
            return {"text": text, "rank": rank, "procedural": proc}
    text = re.sub(r"\s*\([^)]*\)", "", raw).rstrip(".")   # unknown: drop parenthetical citations
    return {"text": text, "rank": 1, "procedural": False}


def shown(actions: list[dict], limit: int | None = MAX_SHOWN) -> list[dict]:
    """The plain actions to show: duplicates collapsed, procedural lines dropped if anything else happened,
    biggest steps first, at most MAX_SHOWN (limit=None: all of them)."""
    seen, out = set(), []
    for a in actions or []:
        p = plain(a)
        if p["text"] in seen:
            continue
        seen.add(p["text"])
        out.append(p)
    real = [p for p in out if not p["procedural"]]
    out = real or out[:1]
    out.sort(key=lambda p: -p["rank"])
    return out if limit is None else out[:limit]


def cut(actions: list[dict]) -> int:
    """How many actions MAX_SHOWN left out (0 when all fit). Duplicates and dropped procedural lines don't count:
    they are the same step or bookkeeping, not actions left out. The email says this number (render.entry_md)."""
    return len(shown(actions, None)) - len(shown(actions))


def top_rank(actions: list[dict]) -> int:
    """The item's biggest step; -1 when every action is procedural (such an item can't lead)."""
    ps = [plain(a) for a in actions or []]
    real = [p["rank"] for p in ps if not p["procedural"]]
    return max(real) if real else -1
