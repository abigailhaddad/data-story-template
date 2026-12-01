"""The email subject (2026-12-01): the topic's name and a short version of the email's top item, with no date.

    Drinking water in the Sample Register: Utilities must replace lead service lines

- ask: one cheap call (models.subject) that sees only the top item as the email shows it (card()) and returns up
  to three options, longest first, without the "<topic>: " prefix. It goes through the run's ledger, so a reached
  dollar cap stops the run here like anywhere else;
- check: the problems with one option (empty list = fine): longer than subject.max_chars; a date, weekday or "week
  of"; a number the top item doesn't state; a name after the first word that isn't in the top item; a word from
  subject.needs_support the top item doesn't use ("passes", "final", "will"); "would require" turned into
  "requires" (subject.keep_modal); hype, "?" or "!"; quotation marks; an emoji;
- choose: the first option with no problems, and the ones turned down with why;
- fallback: when no option passes, the call fails, or the topic is code-only: the top item's own sentence, cut at a
  word (no ellipsis, no dangling small word);
- the topic's name alone when the email has no top item.

The prompt, the length limit and the word lists are in config/topic.yaml (subject:). The same rules as the Federal
Data Stories pipelines' subjects (congress-common's subject.py, which federal-register and congress-ai-weekly use).
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from . import config, llm
from .checks import names_in, norm, numbers

DATE = re.compile(r"\b(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|"
                  r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.? \d{1,2}\b|\b(?:19|20)\d\d\b|"
                  r"\b\d{1,2}/\d{1,2}\b")
# a date with what introduces it, for the fallback: " by Jan 20, 2027", " on Nov 18"
DATE_PHRASE = re.compile(r"(?:,?\s+(?:on|by|until|through|before|after|from|in))?,?\s+(?:" + DATE.pattern + r")(?:,? \d{4})?")
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
QUOTES = re.compile("[\"“”]")
# Words a cut subject should not end on ("... lead service lines within" reads as broken).
DANGLING = frozenset({"a", "an", "and", "or", "of", "the", "for", "on", "in", "to", "at", "by", "with", "under",
                      "after", "from", "as", "its", "their", "while", "amid", "up", "within", "that", "which", "who",
                      "is", "are", "was", "were", "be", "would", "due", "&"})


class Options(BaseModel):
    options: list[str]


def cfg() -> dict:
    return config.load()["subject"]


def max_chars() -> int:
    return int(cfg()["max_chars"])


def prefix(topic: str) -> str:
    """The subject up to the written part: 'Drinking water in the Sample Register: '."""
    return config.load()["text"]["subject"].format(topic=topic, top="")


def compose(topic: str, written: str | None) -> str:
    """'<topic>: <written>', or the topic's name alone."""
    return config.load()["text"]["subject"].format(topic=topic, top=written) if written else topic


def card(lines: list[str]) -> str:
    """What the model sees and what an option is checked against: the top item's fields as the email shows them."""
    return "\n".join(" ".join(x.split()) for x in lines if x and x.strip())


def finite_forms(verb: str) -> list[str]:
    """'require' -> requires, required; 'bar' -> bars, barred; 'study' -> studies, studied."""
    v = verb.lower()
    forms = {v + "s", v + "es", v + "d", v + "ed", v + v[-1:] + "ed"}
    if v.endswith("y"):
        forms |= {v[:-1] + "ies", v[:-1] + "ied"}
    return sorted(forms)


def check(text: str, top: str, n: int | None = None) -> list[str]:
    """Problems with one written subject (without the prefix) for the top item (card()). Empty list = fine."""
    n = max_chars() if n is None else n
    t = " ".join((text or "").split())
    if not t:
        return ["empty"]
    hay = norm(top)
    out = []
    if len(t) > n:
        out.append(f"longer than {n} characters ({len(t)})")
    if m := DATE.search(t):
        out.append(f"has a date: {m.group(0)!r}")
    if extra := sorted(numbers(t) - numbers(top)):
        out.append(f"numbers not in the top item: {extra}")
    first = re.match(r"[A-Za-z][\w.&'-]*", t)
    acronym = [first.group(0).rstrip(".'")] if first and sum(c.isupper() for c in first.group(0)) >= 2 else []
    missing = [w for w in acronym + names_in(t) if w not in cfg()["allowed_names"]
               and not re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", hay)]
    if missing:
        out.append(f"names not in the top item: {missing}")
    for pat in cfg()["needs_support"]:
        m = re.search(pat, t, re.I)
        if m and not re.search(pat, top, re.I):
            out.append(f"says {m.group(0)!r}, which the top item does not")
    for m in re.finditer(cfg()["keep_modal"], top, re.I):
        modal, verb = m.group(1).lower(), m.group(2).lower()
        if re.search(rf"\b{re.escape(modal)}\s+(?:not\s+)?{re.escape(verb)}\b", t, re.I):
            continue
        hit = next((f for f in finite_forms(verb) if re.search(rf"\b{f}\b", t, re.I)), None)
        if hit:
            out.append(f"says {hit!r} where the top item says {m.group(0)!r}")
    if m := re.search(cfg()["banned"], t, re.I):
        out.append(f"banned wording: {m.group(0)!r}")
    if QUOTES.search(t):
        out.append("quotation marks")
    if EMOJI.search(t):
        out.append("an emoji")
    return out


def choose(options, top: str, n: int | None = None) -> tuple[str | None, list[dict]]:
    """(the first option that passes check(), or None; the options turned down, with reasons)."""
    turned_down = []
    for o in options or []:
        o = " ".join(str(o or "").split()).rstrip(".")
        if not o:
            continue
        problems = check(o, top, n)
        if not problems:
            return o, turned_down
        turned_down.append({"value": o, "reason": "; ".join(problems)})
    return None, turned_down


def cut(s: str, n: int) -> str:
    """s without its dates and final period, cut at a word to at most n characters: no ellipsis, no dangling small
    word or punctuation at the end. Empty when not even one word fits."""
    s = DATE_PHRASE.sub("", " ".join((s or "").split())).strip().rstrip(".,;:")
    if len(s) <= n:
        return s
    words = s[:n + 1].split()
    if s[n:n + 1] not in ("", " ") and words:   # the last word was cut through: drop it
        words.pop()
    while words and (words[-1].lower().strip(",;:") in DANGLING or not re.search(r"\w", words[-1])):
        words.pop()
    return " ".join(words).rstrip(",;:—–-")


def ask(topic: str, top: str, ledger: llm.Ledger) -> list[str]:
    """One cheap call: up to three subjects without the prefix, longest first."""
    system = (cfg()["prompt"].replace("<<NAME>>", topic).replace("<<PREFIX>>", prefix(topic))
              .replace("<<MAX>>", str(max_chars())))
    r = llm.parse(llm.SUBJECT_MODEL, Options, system, "TOP ITEM\n" + top, ledger, "subject",
                  max_tokens=400, effort="low")
    out = []
    for o in (r.options if r else [])[:3]:
        o = " ".join(str(o or "").split())
        out.append(o[len(prefix(topic)):].strip() if o.startswith(prefix(topic)) else o)
    return out


def write(topic: str, top: str | None, sentence: str | None, ledger: llm.Ledger | None) -> tuple[str, dict]:
    """(the subject, a record of how it was written for the run's JSON). top: card() of the email's top item, or None
    when nothing leads; sentence: its checked "what it does" sentence (the fallback); ledger: None for no model call
    (a code-only topic or a run without Claude). llm.CapReached is not caught: it stops the run."""
    if not top:
        return compose(topic, None), {"how": "no top item: the topic's name alone"}
    rec: dict = {"top": top}
    written = None
    if ledger is not None:
        try:
            rec["options"] = ask(topic, top, ledger)
            written, rec["turned_down"] = choose(rec["options"], top)
        except llm.CapReached:
            raise
        except Exception as exc:  # noqa: BLE001 - any other failure falls back to the top item's own words
            rec["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    rec["how"] = "model option, checked" if written else "fallback: the top item's sentence, cut at a word"
    written = written or cut(sentence or "", max_chars()) or None
    rec["written"] = written
    return compose(topic, written), rec
