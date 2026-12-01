"""Stage 5: the email. Code writes every fact (ID, link, title, agency, date, actions); the only words from Claude
are each entry's "what it does" sentence, which arrives already checked. Passing mentions and code fallbacks are
in the full list only. See HOUSE_STYLE.md for the rules; each
one has a test in tests/test_render.py. The footer line comes from topic-mail (topic_mail.footer).

    **Top item**

    The Bureau of Water Quality issued [SR-2026-0101](link) this week. It requires ...      <- the lead

    **What else happened this week**

    [SR-2026-0102](link) · Proposed Maximum Contaminant Levels for Four Additional PFAS Compounds
    Office of Drinking Water · Nov 18 · Proposed; comments due Jan 20, 2027
    Proposes enforceable limits for four more PFAS compounds in public water systems.

    This email shows 4 of the 5 items on this topic this week.     <- only when a limit cut the list

    ---
    Written with Claude. [How this is made](link) · [Code](link)
"""
from __future__ import annotations

import datetime as dt
import re

from topic_mail import footer

from . import actions, config
from .names import readable


def text(key: str) -> str:
    """Fixed reader wording, from the text: section of config/topic.yaml."""
    return config.load()["text"][key]


TITLE_MAX = 90
LEAD_MIN_RANK = 2   # an item whose biggest step ranks lower (paperwork, meetings, procedural lines) can't lead
CENTRAL = {"main": 0, "substantial": 1, "passing": 2}
# Boilerplate the source puts in front of the real title.
BOILERPLATE = re.compile(r"^(?:Agency Information Collection Activities; (?:Submission for (?:OMB )?Review; )?|"
                         r"Notice of Request for (?:Approval|Extension)[^;]*; )", re.I)
# Official descriptive titles ("A bill to ...", "To amend ...") say what the item does, badly: show none.
DESCRIPTIVE = re.compile(r"^(?:A bill|An act|A joint resolution|A resolution|To) ", re.I)
NO_LLM_BANNER = text("no_llm_banner")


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
    return text("lead").format(who=f"{who[0].upper()}{who[1:]}", link=link(it), what=f"{why[0].lower()}{why[1:]}")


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
    more = actions.cut(it.get("actions"))   # a limit left actions out: say how many
    if more:
        facts.append(text("more_actions_one") if more == 1 else text("more_actions").format(n=more))
    return "  \n".join([first, " · ".join(x for x in facts if x), p["why"]])


def standing_lines(now: dict, before: dict) -> list[str]:
    """Standing facts (coverage notes and the like) appear only in the edition where they change."""
    return [v for k, v in now.items() if before.get(k) != v]


def emailed(entries: list[dict], no_llm: bool = False) -> list[dict]:
    """The entries that get a place in the email. Passing mentions and entries without a checked sentence go to the
    full list only: there is no "also mentioned" section. A no-LLM test build shows every keyword match."""
    return entries if no_llm else [e for e in entries if e["pick"].get("centrality") != "passing" and e["pick"].get("why")]


def lead_entry(entries: list[dict], no_llm: bool = False) -> dict | None:
    """The email's top item: the most significant entry that can lead, or None (a no-LLM test build has none)."""
    return None if no_llm else next((e for e in sorted(emailed(entries, no_llm), key=key) if can_lead(e)), None)


def top_card(entry: dict | None) -> str | None:
    """The top item as the email shows it, field by field: what the subject is written from and checked against."""
    if entry is None:
        return None
    it, p = entry["item"], entry["pick"]
    return "\n".join(x for x in (f"ID: {it['id']}", f"Agency: {readable(it.get('agency') or '')}",
                                 f"Title: {display_title(it.get('title'))}" if display_title(it.get("title")) else "",
                                 f"What it does: {p['why']}") if x)


def body(entries: list[dict], *, any_claude: bool, methods_url: str, slug: str, code_url: str = "",
         show_labels: bool = False, no_llm: bool = False, standing: list[str] | None = None,
         cut: tuple[int, int] | None = None) -> str:
    """The email. cut = (shown, total) when a limit (patterns.EMAIL_MAX_EXPLORED) left items out: the email then
    says so with those plain counts. Nothing is said when nothing was cut."""
    full = sorted(emailed(entries, no_llm), key=key)
    out = [NO_LLM_BANNER] if no_llm else []
    lead = lead_entry(entries, no_llm)
    if lead:
        out += [f"**{text('top_section')}**", lead_md(lead)]
    out.extend(standing or [])
    rest = [e for e in full if e is not lead]
    if lead and rest:
        out.append(f"**{text('rest_section')}**")
    with_label = labels_shown(rest, show_labels)
    out.extend(entry_md(e, with_label) for e in rest)
    if cut and cut[1] > cut[0]:
        out.append(text("cut_note").format(shown=cut[0], total=cut[1]))
    # topic-mail's footer line (its words are in topic-mail's text.yaml), after a --- rule of this template's own
    out.append("---\n" + footer(methods_url, code_url, claude=any_claude, slug=slug))
    return "\n\n".join(out) + "\n"


def period(start: dt.date) -> str:
    """The week an edition covers, 'Week of Nov 16–Nov 22': the post's `period` front matter. Never in a subject."""
    end = start + dt.timedelta(days=6)
    return text("period").format(start=f"{start:%b} {start.day}", end=f"{end:%b} {end.day}")
