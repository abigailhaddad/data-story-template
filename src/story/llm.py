"""Claude calls with structured outputs and a hard per-run dollar cap.

Models, prices and the cap live in config/topic.yaml. Each call's worst case (an input estimate plus max_tokens of
output) is checked against the cap before it is made, and every call is priced from the usage the API returns and
added to the running tally. If the next call could pass the cap, or the tally has passed it, CapReached is raised and
the whole run stops: run.main exits CAP_EXIT before anything is drafted, sent or saved, so the run fails and the
notify job opens an issue. There is no partial email (2026-12-01). The cap is set at about three times the biggest
real run, so reaching it means something is wrong.
"""
from __future__ import annotations

import os

from .config import load

_C = load()
SCREEN_MODEL = _C["models"]["screen"]
PICK_MODEL = _C["models"]["pick"]
SUBJECT_MODEL = _C["models"].get("subject") or SCREEN_MODEL
PRICES = {m: (p["input"], p["output"]) for m, p in _C["prices_per_million_tokens"].items()}
WEEKLY_CAP = float(os.environ.get("STORY_WEEKLY_CAP_USD") or _C["weekly_cap_usd"])
# Server-side refusal fallback, sent only to models that accept it (the Sonnet and Opus lines, not Haiku).
FALLBACK = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


class CapReached(RuntimeError):
    """The run's dollar cap was reached, or the next call could pass it. Only run.main and evaluate.main catch it."""


class Ledger:
    def __init__(self, cap: float = WEEKLY_CAP):
        self.cap = cap
        self.spent = 0.0
        self.calls: list[dict] = []

    def worst_case(self, model: str, chars: int, max_tokens: int) -> float:
        pin, pout = PRICES[model]
        return (chars / 3.0) / 1e6 * pin + max_tokens / 1e6 * pout   # 3 chars a token overestimates input

    def check(self, model: str, chars: int, max_tokens: int) -> None:
        if self.spent + self.worst_case(model, chars, max_tokens) > self.cap:
            raise CapReached(f"spent ${self.spent:.3f} of ${self.cap:.2f}; the next {model} call could pass the cap")

    def add(self, model: str, usage, purpose: str) -> None:
        pin, pout = PRICES[model]
        inp = sum(getattr(usage, k, 0) or 0 for k in
                  ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        out = getattr(usage, "output_tokens", 0) or 0
        cost = inp / 1e6 * pin + out / 1e6 * pout
        self.spent += cost
        self.calls.append({"model": model, "purpose": purpose, "input_tokens": inp, "output_tokens": out,
                           "usd": round(cost, 5)})
        if self.spent > self.cap:   # the running tally: a call that cost more than its estimate still stops the run
            raise CapReached(f"spent ${self.spent:.3f}, over the ${self.cap:.2f} cap")

    def summary(self) -> dict:
        return {"cap_usd": self.cap, "spent_usd": round(self.spent, 4), "calls": len(self.calls)}


_client = None


def client():
    global _client
    if _client is None:
        import anthropic
        _client = anthropic.Anthropic()
    return _client


def parse(model: str, output_cls, system: str, user: str, ledger: Ledger, purpose: str,
          max_tokens: int, effort: str):
    """One structured-output call. Returns the parsed object, or None on a refusal or unusable answer. Raises
    CapReached before a call that could pass the cap, or after one that did."""
    ledger.check(model, len(system) + len(user), max_tokens)
    extra = FALLBACK if "haiku" not in model else {}
    r = client().beta.messages.parse(
        model=model, max_tokens=max_tokens, system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": effort}, output_format=output_cls, **extra)
    ledger.add(r.model if getattr(r, "model", None) in PRICES else model, r.usage, purpose)
    if r.stop_reason == "refusal" or r.parsed_output is None:
        return None
    return r.parsed_output
