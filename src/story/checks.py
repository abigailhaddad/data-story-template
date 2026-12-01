"""Code checks on every "what it does" sentence and quote, whoever wrote them (Claude or the source).

- the quote appears word for word in the source (case, curly quotes, dashes, whitespace and line-break hyphens
  normalized);
- every name (capitalized word after the first) and every number in the sentence appears in the source;
- the sentence says what the item does instead of restating its title;
- at most MAX_WORDS words;
- it doesn't open with the issuing agency, address the reader, or hype.
"""
from __future__ import annotations

import re

from .names import readable

MAX_WORDS = 25
SHORTER = 18          # what a sentence that failed only on length is asked for: well under MAX_WORDS
TOO_LONG = "sentence has"   # the start of the length problem (classify.only_too_long)
MIN_QUOTE_WORDS = 6
ALLOWED_NAMES = {"U.S.", "US", "United States"}
MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"}
BANNED = re.compile(
    r"\b(?:excerpt|provided text|the text (?:says|does)|not specified|unclear|"
    r"you should|readers should|worth (?:watching|reading)|keep an eye|"
    r"groundbreaking|landmark|sweeping|game[- ]chang\w*|crucial|pivotal|historic)\b", re.I)


def norm(s: str) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("­", "").replace("&nbsp;", " ")
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)   # a word hyphenated across a line break
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in(quote: str, source: str, min_words: int = MIN_QUOTE_WORDS) -> bool:
    q = norm(quote).strip(' ."\'…;:,')
    return len(q.split()) >= min_words and q in norm(source)


def numbers(s: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", s or "")}


def names_in(sentence: str) -> list[str]:
    """Capitalized words and acronyms after the first word: the names a sentence asserts."""
    out = []
    for w in re.findall(r"[A-Za-z][\w.&'-]*", sentence)[1:]:
        w = w.rstrip(".'").removesuffix("'s")
        if w[:1].isupper() and w not in MONTHS and len(w) > 1:
            out.append(w)
    return out


def content_words(s: str) -> set[str]:
    stop = {"that", "this", "with", "from", "into", "under", "about", "their", "which", "would", "will", "other",
            "such", "than", "them", "they", "have", "been", "also", "more", "notice", "rule"}
    return {w for w in re.findall(r"[a-z][a-z-]{3,}", (s or "").lower()) if w not in stop}


def restates_title(sentence: str, title: str) -> bool:
    w, t = content_words(sentence), content_words(title)
    return bool(w) and len(w & t) / len(w) >= 0.8


def check_sentence(sentence: str, item: dict) -> list[str]:
    """Problems with a "what it does" sentence for this item; [] means it passes."""
    problems = []
    source = "\n".join([item.get("text") or "", item.get("summary") or "", item.get("title") or ""])
    n = len(sentence.split())
    if n == 0:
        return ["empty sentence"]
    if n > MAX_WORDS:
        problems.append(f"{TOO_LONG} {n} words; the limit is {MAX_WORDS}")
    missing = [x for x in names_in(sentence) if x not in ALLOWED_NAMES and x.lower() not in source.lower()]
    if missing:
        problems.append(f"names not in the source: {missing}")
    extra = numbers(sentence) - numbers(source)
    if extra:
        problems.append(f"numbers not in the source: {sorted(extra)}")
    if restates_title(sentence, item.get("title") or ""):
        problems.append("restates the title instead of saying what the item does")
    opening = " ".join(sentence.lower().split()[:6])
    agency = item.get("agency") or ""
    if agency and any(a.lower() in opening for a in {agency, readable(agency)}):
        problems.append("starts with the issuing agency; start with a verb")
    b = BANNED.search(sentence)
    if b:
        problems.append(f"banned phrasing: '{b.group(0)}'")
    return problems


def check_quote(quote: str, item: dict) -> list[str]:
    source = "\n".join([item.get("text") or "", item.get("summary") or "", item.get("title") or ""])
    if not quote_in(quote, source):
        return ["quote not found word for word in the source"]
    if len(quote.split()) > 45:
        return ["quote longer than 45 words"]
    return []
