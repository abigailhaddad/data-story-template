"""Every fixed word in the email and on the site lives in the text: section of the config, once (2026-11-28).
Fails if a text value is also typed into the code as a string, or if a text key is never used. Comments and
docstrings may quote the wording."""
import ast
import re
from pathlib import Path

import pytest

from story import config

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = config.load_file(ROOT / "tests" / "fixtures" / "topic.yaml")["text"]
PY = {p: p.read_text(encoding="utf-8") for p in [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]}


def _strings(src: str) -> list[str]:
    """Every string literal in the code (f-string pieces included), docstrings left out."""
    tree = ast.parse(src)
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


def test_every_text_key_is_used():
    code = "\n".join(PY.values())
    for k in FIXTURE:
        assert re.search(rf"""text\(["']{k}["']\)""", code), f"text.{k} is never used"


def test_no_text_typed_into_code():
    for k, v in FIXTURE.items():
        head = v.split("{")[0].strip()[:40]   # the words before the first placeholder
        if len(head) < 4:
            continue
        for p, src in PY.items():
            for s in _strings(src):
                # long text inside any string; a short label ("Editions") only as link or heading text
                hit = head in s if len(head) >= 15 else (f">{head}<" in s or f"[{head}]" in s)
                assert not hit, f"{p.name} repeats text.{k}: {head!r}"


@pytest.mark.topic
def test_your_config_has_every_text_key():
    mine = config.load_file(config.REAL).get("text") or {}
    missing = sorted(set(FIXTURE) - set(mine))
    assert not missing, f"config/topic.yaml text: is missing {missing}; copy them from tests/fixtures/topic.yaml"
