"""Agency names as people say them, not as APIs list them."""
from __future__ import annotations

from .config import load

# APIs often invert names ("Labor Statistics Bureau"). Exact overrides go in config/topic.yaml under agency_names.
INVERTED = ("Bureau", "Office", "Department")


def readable(name: str) -> str:
    """'Water Quality Bureau' -> 'Bureau of Water Quality'; 'Commerce Department' -> 'Department of Commerce'."""
    name = " ".join((name or "").split())
    overrides = load().get("agency_names") or {}
    if name in overrides:
        return overrides[name]
    for word in INVERTED:
        if name.endswith(" " + word) and not name.startswith(word):
            return f"{word} of {name[: -len(word) - 1]}"
    return name
