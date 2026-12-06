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
    """No GitHub schedule (2026-12-01): only a dispatch starts the run; the scheduled one comes from the Worker."""
    w = load("weekly.yml")
    assert list(w["on"]) == ["workflow_dispatch"]
    assert set(w["on"]["workflow_dispatch"]["inputs"]) == {"week", "mode", "example", "publish_example_from_run", "scheduled"}
    assert w["on"]["workflow_dispatch"]["inputs"]["mode"]["options"] == ["dry-run", "draft", "send"]
    assert w["on"]["workflow_dispatch"]["inputs"]["mode"]["default"] == "dry-run"


PIN = "@15335284bae4b61bf3212f8d4fb349de39259eed"   # topic-mail's commit, the same as in pyproject.toml


def step(w, id_):
    return next(s for s in w["jobs"]["week"]["steps"] if s.get("id") == id_)


def test_send_mode_comes_from_topic_mail_at_the_pinned_commit():
    w = load("weekly.yml")
    mode = step(w, "mode")
    assert mode["uses"] == "abigailhaddad/topic-mail/.github/actions/send-mode" + PIN
    assert PIN in (WF.parents[1] / "pyproject.toml").read_text()
    assert w["jobs"]["notify"]["uses"] == "abigailhaddad/topic-mail/.github/workflows/notify.yml" + PIN


def test_scheduled_runs_send_only_when_send_enabled_is_true():
    """send-mode: a schedule run gets --mode send only when SEND_ENABLED is "true", else --mode draft (its default
    send-args and draft-args, left as they are), then scheduled-args."""
    w = load("weekly.yml")
    mode = step(w, "mode")["with"]
    assert mode["send-enabled"] == "${{ vars.SEND_ENABLED }}"
    assert "send-args" not in mode and "draft-args" not in mode and "automatic-events" not in mode
    assert mode["scheduled-args"] == "--scheduled --log-exploration --open-issues"   # --scheduled: missing secrets, a notice
    assert mode["scheduled"] == "${{ inputs.scheduled }}"   # the only way a run becomes automatic: no schedule: trigger


def test_example_goes_only_to_preview_to():
    """send-mode adds --preview-to "$PREVIEW_TO" to example-args, and fails without PREVIEW_TO (preview-required)."""
    mode = step(load("weekly.yml"), "mode")["with"]
    assert mode["example-args"] == "--example" and mode["example"] == "${{ inputs.example }}"
    assert "preview-required" not in mode and "default-mode" not in mode   # defaults: required; dry-run


def test_story_runs_with_send_modes_arguments_and_a_held_send_fails_the_run():
    w = load("weekly.yml")
    build = step(w, "build")
    assert build["env"]["ARGS_FILE"] == "${{ steps.mode.outputs.args_file }}"
    assert 'story --out out "${ARGS[@]}" || rc=$?' in build["run"]
    assert 'if [ "$rc" = 3 ]; then' in build["run"] and 'echo "held=true" >> "$GITHUB_OUTPUT"' in build["run"]
    last = w["jobs"]["week"]["steps"][-1]
    assert last["if"] == "steps.build.outputs.held == 'true'" and "exit 1" in last["run"]
    for id_ in ("mode", "build"):
        assert step(w, id_)["if"] == "inputs.publish_example_from_run == ''"
    assert step(w, "publish")["if"] == "inputs.publish_example_from_run != ''"


def test_notify_opens_an_issue_except_for_test_dispatches():
    n = load("weekly.yml")["jobs"]["notify"]
    assert n["needs"] == "week" and n["if"] == "always()" and n["permissions"] == {"issues": "write"}
    assert n["with"] == {"result": "${{ needs.week.result }}", "title": "Weekly email run failed",
                         "example": "${{ inputs.example == true }}", "mode": "${{ inputs.mode || '' }}",
                         "test": "${{ inputs.publish_example_from_run != '' }}",
                         "scheduled": "${{ inputs.scheduled == true }}"}


def test_a_scheduled_dispatch_acts_as_the_scheduled_run():
    """The newsletter-cron Worker (topic-mail cron-trigger/) starts scheduled runs with a dispatch, scheduled: true,
    because GitHub's schedule fires hours late or not at all: send-mode gives it the scheduled run's arguments and
    notify treats it as a real run. Nothing else in the workflow tests the event."""
    w = load("weekly.yml")
    assert w["on"]["workflow_dispatch"]["inputs"]["scheduled"] == {
        "description": "Act as the scheduled run (used by the newsletter-cron Worker)", "type": "boolean", "default": False}
    assert step(w, "mode")["with"]["scheduled"] == "${{ inputs.scheduled }}"
    text = (WF / "weekly.yml").read_text()
    assert "event_name" not in text and "github.event.schedule" not in text


def test_no_workflow_has_a_github_schedule():
    """GitHub's schedule fires hours late or not at all; the newsletter-cron Worker dispatches instead."""
    for f in WF.glob("*.yml"):
        assert "schedule" not in load(f.name)["on"], f.name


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
    assert commit["env"]["SENT"] == "${{ steps.build.outputs.sent == 'true' || steps.publish.outputs.published == 'true' }}"
    assert "steps.publish.outputs.published == 'true'" in commit["if"]


def test_pages_is_off_until_turned_on():
    w = load("pages.yml")
    assert w["jobs"]["build"]["if"] == "vars.PAGES_ENABLED == 'true'"


def test_tests_workflow_needs_no_secrets():
    assert "${{ secrets." not in (WF / "tests.yml").read_text()
