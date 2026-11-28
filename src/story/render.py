"""Stage 5: the email. Code writes every fact (ID, link, title, agency, date, actions); the only words from Claude
are each entry's "what it does" sentence, which arrives already checked. See HOUSE_STYLE.md for the rules; each
one has a test in tests/test_render.py.

    The Bureau of Water Quality issued [SR-2026-0101](link) this week. It requires ...      <- the lead

    [SR-2026-0102](link) · Proposed Maximum Contaminant Levels for Four Additional PFAS Compounds
    Office of Drinking Water · Nov 18 · Proposed; comments due Jan 20, 2027
    Proposes enforceable limits for four more PFAS compounds in public water systems.

    ---
    Written with Claude. [How this is made](link)
"""
from __future__ import annotations

import datetime as dt
import re

from . import actions
from .names import readable

TITLE_MAX = 90
LEAD_MIN_RANK = 2   # an item whose biggest step ranks lower (paperwork, meetings, procedural lines) can't lead
CENTRAL = {"main": 0, "substantial": 1, "passing": 2}
# Boilerplate the source puts in front of the real title.
BOILERPLATE = re.compile(r"^(?:Agency Information Collection Activities; (?:Submission for (?:OMB )?Review; )?|"
                         r"Notice of Request for (?:Approval|Extension)[^;]*; )", re.I)
# Official descriptive titles ("A bill to ...", "To amend ...") say what the item does, badly: show none.
DESCRIPTIVE = re.compile(r"^(?:A bill|An act|A joint resolution|A resolution|To) ", re.I)
NO_LLM_BANNER = "**Test build without Claude: these are keyword matches, not picks. Not for sending.**"


def esc(s: str) -> str:
    return re.sub(r"([\[\]])", r"\\\1", " ".join((s or "").split()))


def display_title(title: str) -> str | None:
    """A short or proper title, shown plain (never as a link); None when there isn't one. A long or descriptive
    official title is dropped, not cut: truncated, it only repeats the sentence."""
    t = BOILERPLATE.sub("", " ".join((title or "").split())).strip()
    if not t or DESCRIPTIVE.match(t) or len(t) > TITLE_MAX:
        return None
    return t


def link(item: dict) -> str:
    return f"[{esc(item['id'])}]({item['url']})"


def key(entry: dict):
    it, p = entry["item"], entry["pick"]
    return (CENTRAL.get(p.get("centrality"), 1), -p.get("consequence", 1), -actions.top_rank(it.get("actions")),
            it.get("date") or "", it["id"])


def can_lead(entry: dict) -> bool:
    p = entry["pick"]
    return (entry.get("tier", "main") == "main" and p.get("centrality") in ("main", "substantial") and bool(p.get("why"))
            and actions.top_rank(entry["item"].get("actions")) >= LEAD_MIN_RANK)


def lead_md(entry: dict) -> str:
    it, why = entry["item"], entry["pick"]["why"]
    who = readable(it.get("agency") or "")
    who = who if who.lower().startswith("the ") else f"the {who}"
    return f"{who[0].upper()}{who[1:]} issued {link(it)} this week. It {why[0].lower()}{why[1:]}"


def labels_shown(entries: list[dict], show: bool) -> bool:
    """Labels only when the config turns them on and every item in this email has one."""
    return show and bool(entries) and all(e["pick"].get("label") for e in entries)


def entry_md(entry: dict, with_label: bool) -> str:
    it, p = entry["item"], entry["pick"]
    title = display_title(it.get("title"))
    first = link(it) + (f" · {esc(title)}" if title else "")
    facts = ([f"*{p['label']}*"] if with_label else []) + [readable(it.get("agency") or ""),
                                                        actions.day(it["date"], with_year=False)]
    facts += [a["text"] for a in actions.shown(it.get("actions"))]
    return "  \n".join([first, " · ".join(x for x in facts if x), p["why"]])


def also_md(entry: dict) -> str:
    it, p = entry["item"], entry["pick"]
    title = display_title(it.get("title")) or readable(it.get("agency") or "")
    return f"- {link(it)} · {esc(title)}" + (f": {p['why']}" if p.get("why") else "")


def standing_lines(now: dict, before: dict) -> list[str]:
    """Standing facts (coverage notes and the like) appear only in the edition where they change."""
    return [v for k, v in now.items() if before.get(k) != v]


def footer(any_claude: bool, methods_url: str, slug: str) -> str:
    how = f"[How this is made]({methods_url})" if methods_url else f"How this is made: methods/{slug}.md"
    return "---\n" + ("Written with Claude. " if any_claude else "") + how


def body(entries: list[dict], *, any_claude: bool, methods_url: str, slug: str, show_labels: bool = False,
         no_llm: bool = False, standing: list[str] | None = None) -> str:
    full = sorted([e for e in entries if e["pick"].get("centrality") != "passing" and e["pick"].get("why")], key=key)
    passing = sorted([e for e in entries if e not in full], key=key)
    out = [NO_LLM_BANNER] if no_llm else []
    lead = next((e for e in full if can_lead(e)), None)
    if lead:
        out.append(lead_md(lead))
    out.extend(standing or [])
    rest = [e for e in full if e is not lead]
    with_label = labels_shown(rest, show_labels)
    out.extend(entry_md(e, with_label) for e in rest)
    if passing:
        out.append("**Also this week**")
        out.append("\n".join(also_md(e) for e in passing))
    out.append(footer(any_claude, methods_url, slug))
    return "\n\n".join(out) + "\n"


def week_label(start: dt.date) -> str:
    return f"{start:%b} {start.day}"


def subject(topic: str, start: dt.date) -> str:
    return f"{topic}: week of {week_label(start)}"
