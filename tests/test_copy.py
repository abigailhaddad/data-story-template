"""Every fixed word in the email and on the site lives in the text: section of the config, once (2026-11-28).
Fails if a text value is also typed into the code as a string, or if a text key is never used. Comments and
docstrings may quote the wording. The footer's words are topic-mail's (its text.yaml), not this config's.
The rules are topic_mail.checks', shared by every Federal Data Stories pipeline."""
from pathlib import Path

import pytest
from topic_mail import checks

from story import config

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = config.load_file(ROOT / "tests" / "fixtures" / "topic.yaml")["text"]
CODE = [*(ROOT / "src").rglob("*.py"), *(ROOT / "scripts").rglob("*.py")]


def test_every_text_key_is_used():
    assert not checks.unused_text_keys(FIXTURE, CODE)


def test_no_text_typed_into_code():
    assert not checks.text_in_code_problems(FIXTURE, CODE)


def test_the_copy_check_catches_text_typed_into_code(tmp_path):
    f = tmp_path / "pasted.py"
    f.write_text('BANNER = "**Test build without Claude: these are keyword matches, not picks. Not for sending.**"\n')
    assert checks.text_in_code_problems(FIXTURE, [f])
    assert checks.unused_text_keys({"never_used_key": "x y"}, CODE)


@pytest.mark.topic
def test_your_config_has_every_text_key():
    mine = config.load_file(config.REAL).get("text") or {}
    missing = sorted(set(FIXTURE) - set(mine))
    assert not missing, f"config/topic.yaml text: is missing {missing}; copy them from tests/fixtures/topic.yaml"
