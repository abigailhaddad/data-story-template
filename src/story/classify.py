"""Stage 3: who writes each entry's sentence.

- Claude (llm: true and ANTHROPIC_API_KEY set): the screen model drops items plainly outside the scope; the pick
  model decides, labels, writes the "what it does" sentence and returns a supporting quote. Code checks both
  (checks.py); an answer that fails is sent back once or twice with the problems, then kept off the email.
- Code only (llm: false): the sentence is the source's own summary, under the same checks. If it fails, the item
  goes in the one-line list without a sentence.
- No-LLM test mode (llm: true but no key): every screen hit is listed with a code-written reason. Never sent.

Prompts, scope, labels and field descriptions are in config/topic.yaml.
"""
from __future__ import annotations

import sys
from typing import Literal

from pydantic import BaseModel, Field

from . import checks, llm
from .config import load

_C = load()
LABELS = tuple(_C["labels"])
_F, _S = _C["pick_fields"], _C["screen_fields"]


class Screen(BaseModel):
    relevant: bool = Field(description=_S["relevant"])
    reason: str = Field(description=_S["reason"])


class Pick(BaseModel):
    include: bool
    label: Literal[LABELS] = Field(description=_F["label"])  # type: ignore[valid-type]
    centrality: Literal["main", "substantial", "passing"] = Field(description=_F["centrality"])
    what_it_does: str = Field(description=_F["what_it_does"])
    quote: str = Field(description=_F["quote"])
    consequence: int = Field(ge=1, le=3, description=_F["consequence"])


def header(item: dict) -> str:
    return "\n".join([f"ID: {item['id']}", f"Agency: {item.get('agency')}", f"Title: {item.get('title')}",
                      f"Date: {item.get('date')}",
                      "Actions: " + "; ".join(a["text"] for a in item.get("actions") or [])])


def body(item: dict, chars: int) -> str:
    return (item.get("text") or item.get("summary") or "")[:chars]


def screen_item(item: dict, ledger: llm.Ledger) -> dict:
    user = header(item) + "\n\nStart of the text:\n" + body(item, 2500)
    try:
        r = llm.parse(llm.SCREEN_MODEL, Screen, _C["screen_system"], user, ledger, f"screen {item['id']}",
                      max_tokens=1500, effort="low")
    except llm.CapReached as exc:
        return {"status": "cap", "relevant": True, "reason": str(exc)}
    if r is None:
        return {"status": "refused", "relevant": True, "reason": "screen model declined; passed on"}
    return {"status": "ok", "relevant": r.relevant, "reason": r.reason}


def pick_item(item: dict, hits: list[dict], ledger: llm.Ledger) -> dict:
    base = header(item) + "\n\nText:\n" + body(item, 18000)
    user, problems, last = base, [], ""
    for attempt in range(3):
        try:
            p = llm.parse(llm.PICK_MODEL, Pick, _C["pick_system"], user, ledger, f"pick {item['id']}",
                          max_tokens=4000, effort="medium")
        except llm.CapReached as exc:
            return fallback(item, hits, "cap", [str(exc)])
        if p is None:
            return fallback(item, hits, "refused", ["model declined"])
        if not p.include:
            return {"source": "claude", "include": False, "label": p.label, "centrality": p.centrality,
                    "why": p.what_it_does, "quote": p.quote, "consequence": p.consequence, "problems": []}
        last = p.what_it_does
        problems = checks.check_sentence(p.what_it_does, item) + checks.check_quote(p.quote, item)
        if not problems:
            return {"source": "claude", "include": True, "label": p.label, "centrality": p.centrality,
                    "why": p.what_it_does.strip(), "quote": p.quote.strip(), "consequence": p.consequence,
                    "problems": []}
        print(f"{item['id']}: attempt {attempt + 1} failed checks: {'; '.join(problems)}", file=sys.stderr)
        user = base + "\n\nYour previous answer failed these checks: " + "; ".join(problems) + ". Answer again."
    out = fallback(item, hits, "failed checks", problems)
    out["full_list_only"] = True   # Claude's answer failed the checks: in the full list, not the email
    out["rejected"] = last
    return out


def fallback(item: dict, hits: list[dict], status: str, problems: list[str]) -> dict:
    """Code-written reason: which pattern matched, with the matched passage as the quote."""
    h = hits[0] if hits else None
    why = f"Matched the screen for {h['group'].replace('_', ' ')} ('{h['match']}')." if h else "Passed the screen."
    words = (h.get("context") or "").split() if h else []
    quote = " ".join(words[1:-1]) if len(words) > 6 else " ".join(words)   # drop words the window cut in half
    return {"source": "code", "status": status, "include": True, "label": None, "centrality": "passing",
            "why": why, "quote": quote, "consequence": 1, "problems": problems}


def code_only(item: dict) -> dict:
    """A code-only topic's entry: the source's own summary, if it passes the checks."""
    why = " ".join((item.get("summary") or "").split())
    problems = checks.check_sentence(why, item) if why else ["no summary in the source"]
    return {"source": "code", "include": True, "label": None,
            "centrality": "substantial" if not problems else "passing",
            "why": why if not problems else "", "quote": "", "consequence": 2, "problems": problems}
