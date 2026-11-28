"""The Actions workflows keep their promises: sends gated, secrets never printed, commits only after real sends."""
import re
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def load(name):
    w = yaml.safe_load((WF / name).read_text())
    w["on"] = w.pop(True, w.get("on"))   # YAML reads the key `on` as True
    return w


def all_run_text(w):
    return "\n".join(s.get("run", "") for j in w["jobs"].values() for s in j.get("steps", []))


def test_weekly_triggers_and_inputs():
    w = load("weekly.yml")
    assert w["on"]["schedule"]
    assert set(w["on"]["workflow_dispatch"]["inputs"]) == {"week", "mode", "example", "publish_example_from_run"}
    assert w["on"]["workflow_dispatch"]["inputs"]["mode"]["options"] == ["dry-run", "draft", "send"]
    assert w["on"]["workflow_dispatch"]["inputs"]["mode"]["default"] == "dry-run"


def test_scheduled_runs_send_only_when_send_enabled_is_true():
    run = all_run_text(load("weekly.yml"))
    assert 'if [ "$SEND_ENABLED" = "true" ]; then RUN_MODE=send; else RUN_MODE=draft; fi' in run
    assert "--scheduled" in run   # missing secrets: a notice, not an error


def test_example_goes_only_to_preview_to():
    run = all_run_text(load("weekly.yml"))
    assert 'ARGS=(--example --preview-to "$PREVIEW_TO")' in run


def test_secrets_are_never_echoed():
    for f in WF.glob("*.yml"):
        text = f.read_text()
        for line in text.splitlines():
            for printed in re.split(r"\b(?:echo|printf)\b", line)[1:]:   # what each echo prints
                assert not re.search(r"secrets\.|\$\{?(BUTTONDOWN_API_KEY|ANTHROPIC_API_KEY|PREVIEW_TO|GITHUB_TOKEN)\b",
                                     printed.split(";")[0]), (f.name, line)
        assert "set -x" not in text and "ACTIONS_STEP_DEBUG" not in text


def test_inputs_reach_shell_through_env_not_inline():
    for f in WF.glob("*.yml"):
        assert not re.search(r"run:.*\$\{\{\s*(inputs|github\.event)\.", f.read_text()), f.name
        for j in load(f.name)["jobs"].values():
            for s in j.get("steps", []):
                assert "${{ inputs." not in s.get("run", ""), (f.name, s.get("name"))


def test_posts_and_lists_are_committed_only_after_a_send_or_published_example():
    w = load("weekly.yml")
    commit = next(s for s in w["jobs"]["week"]["steps"] if s.get("name", "").startswith("Commit"))
    assert "steps.build.outputs.sent == 'true'" in commit["if"]
    assert 'if [ "$SENT" = "true" ]; then for p in posts lists state' in commit["run"]
    assert commit["env"]["SENT"] == "${{ steps.build.outputs.sent == 'true' || steps.build.outputs.published == 'true' }}"


def test_pages_is_off_until_turned_on():
    w = load("pages.yml")
    assert w["jobs"]["build"]["if"] == "vars.PAGES_ENABLED == 'true'"


def test_tests_workflow_needs_no_secrets():
    assert "${{ secrets." not in (WF / "tests.yml").read_text()
