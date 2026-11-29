"""methods/<slug>.md: one sentence on what's covered and from what source, then one bullet per step, each linking
to the file that does it. It links instead of describing, so it can't go stale: no model ids, dollar amounts,
counts or copied keyword lists."""
import re
from pathlib import Path

import pytest
from topic_mail import checks

from story import config, patterns

pytestmark = pytest.mark.topic   # reads this repo's own config and methods page, not the test fixtures
ROOT = Path(__file__).resolve().parents[1]
C = config.load_file(config.REAL)
PAGE = ROOT / "methods" / f"{C['slug']}.md"
TEXT = PAGE.read_text()
PROSE = re.sub(r"\]\([^)]*\)", "]", TEXT)   # link targets aside


def test_house_rules_for_methods_pages():
    """topic_mail.checks' shared rule (no model id, dollar amount or number outside link targets); the tests below
    are this template's stricter ones."""
    assert not checks.methods_problems(PAGE)


def test_no_model_ids_or_dollar_amounts():
    assert not re.search(r"claude-[a-z]+-\d|haiku|sonnet|opus|fable", PROSE, re.I)
    assert not re.search(r"\$\s*\d|dollar|cents?\b", PROSE, re.I)


def test_no_digits_in_prose():
    assert not re.search(r"\d", PROSE)


def words(p: str) -> str | None:
    """A pattern that is plain words once \\b and simple suffix groups are removed, lower-cased; else None."""
    q = re.sub(r"\\b|\(\?:[^)]*\)\??|s\?$|\[- \]", " ", p)
    q = " ".join(q.split())
    return q.lower() if re.fullmatch(r"[A-Za-z]+(?: [A-Za-z]+)*", q) and len(q) > 3 else None


def copied(prose: str) -> list[str]:
    pats = [p for ps in patterns.GROUPS.values() for p in ps] + list(patterns.EXPLORE.values())
    plain = {w for w in map(words, pats) if w}
    return sorted(w for w in plain if " " in w and re.search(rf"\b{re.escape(w)}\b", prose.lower()))


def test_no_strings_copied_from_the_screen():
    """One shared phrase is usually the topic's own name; two or more is a pasted term list."""
    found = copied(PROSE)
    assert len(found) < 2, f"methods page copies screen patterns; link to patterns.py instead: {found}"
    pats = [p for ps in patterns.GROUPS.values() for p in ps]
    assert not any(p in TEXT for p in pats if "\\" in p or "(" in p), "a raw regex is pasted into the page"


def test_the_copy_check_catches_a_pasted_list():
    pats = [w for w in map(words, [p for ps in patterns.GROUPS.values() for p in ps]) if w and " " in w]
    assert len(pats) >= 2, "patterns.py needs two multi-word patterns for this test to mean anything"
    assert len(copied("We search for " + ", ".join(pats) + ".")) >= 2


def test_one_sentence_then_one_bullet_per_step():
    paras = TEXT.strip().split("\n\n")
    assert len(paras) == 2, "one sentence, a blank line, then the bullets"
    assert paras[0].count(". ") == 0 and paras[0].endswith(".") and "\n" not in paras[0]
    steps = ["- Data", "- Screen", "- Claude", "- Checks", "- Full lists"]
    if not C["llm"]:
        steps.remove("- Claude")
    bullets = paras[1].split("\n")
    got = [b.split(":")[0] for b in bullets]
    if not C["llm"] and "- Claude" in got:
        pytest.fail("config/topic.yaml has llm: false, but the methods page still has a Claude bullet; delete it")
    if not C["llm"] and re.search(r"\bClaude\b", PROSE):
        pytest.fail("config/topic.yaml has llm: false, but the methods page still mentions Claude; reword it")
    assert got == steps
    assert all(re.search(r"\]\([^)]+\)", b) for b in bullets)


def test_every_link_points_at_a_file_in_this_repo():
    """Relative links (they work on GitHub and on the Pages site) or github.com/<this repo>/blob|tree/main/..."""
    for target in re.findall(r"\]\(([^)]+)\)", TEXT):
        m = re.match(r"https://github\.com/[^/]+/[^/]+/(?:blob|tree)/main/(.+)", target)
        rel = m.group(1) if m else target
        assert not rel.startswith("http"), f"link outside the repo: {target}"
        path = (PAGE.parent / rel).resolve() if not m else ROOT / rel
        assert path.exists(), f"methods link to a missing file: {target}"


def test_links_cover_the_screen_checks_lists_and_claude_settings():
    for f in ("src/story/patterns.py", "src/story/checks.py", "lists") + (("config/topic.yaml",) if C["llm"] else ()):
        assert f in TEXT
