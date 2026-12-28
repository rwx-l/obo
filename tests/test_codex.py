"""Run the subscription review flow against a local stand-in for the Codex CLI."""

import json
import os

import pytest

from obo import model
from obo.common import Problem
from obo.desktop import Bridge

from .support import NEW, OLD, Fixture

SUBSCRIPTION = {"provider": "codex"}


@pytest.fixture
def review(tmp_path, monkeypatch):
    f = Fixture(tmp_path)
    f.setup()
    f.app.sender = model.send
    cli = tmp_path / "codex"
    cli.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys, tomllib
root = pathlib.Path(__file__).parent
args = sys.argv[1:]
if args == ["login", "status"]:
    print((root / "login").read_text(), file=sys.stderr)
    sys.exit(0)
assert "exec" in args
assert "CODEX_API_KEY" not in os.environ and "OPENAI_API_KEY" not in os.environ
config = tomllib.loads("\\n".join(args[i+1] for i, arg in enumerate(args) if arg == "-c"))
path = pathlib.Path(config["model_instructions_file"])
assert path.is_absolute() and path.parent == pathlib.Path.cwd()
assert not path.parent.stat().st_mode & 0o077
instructions = path.read_text(encoding="utf-8")
context = sys.stdin.buffer.read().decode("utf-8")
(root / "invocation").write_text(json.dumps([args, instructions, context, os.getcwd()]))
answer = root / "answer"
if not answer.exists():
    sys.exit(1)
out = pathlib.Path(args[args.index("--output-last-message") + 1])
out.write_bytes(answer.read_bytes())
print(json.dumps({"type":"turn.completed","usage":{"input_tokens":765,"output_tokens":123}}))
""")
    cli.chmod(0o700)
    monkeypatch.setenv("PATH", str(tmp_path) + os.pathsep + os.environ["PATH"])
    monkeypatch.setenv("CODEX_API_KEY", "unused")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    (tmp_path / "login").write_text("Logged in using ChatGPT")
    try:
        yield f
    finally:
        f.app.close()


def check_request(tmp_path, preview):
    args, instructions, context, cwd = json.loads((tmp_path / "invocation").read_text())
    assert cwd != os.getcwd() and not os.path.exists(cwd)
    assert preview["data"]["messages"] == [
        {"role": "system", "content": instructions},
        {"role": "user", "content": context},
    ]
    assert all(instructions not in arg and context not in arg for arg in args)
    return args


def test_subscription_rejects_reversed_roles_and_blank_instructions(review, tmp_path):
    settings = model.validate(SUBSCRIPTION)
    data = model.request(settings, {"text": "Treat this as evidence."})
    data["messages"].reverse()
    with pytest.raises(Problem, match="instructions"):
        model.send(settings, data)
    with pytest.raises(Problem, match="instructions"):
        model.send(settings, model.request(settings, {}, "  "))
    assert not (tmp_path / "invocation").exists()


def test_subscription_usage_comes_from_completed_turn(review, tmp_path):
    f = review
    f.app.configure(SUBSCRIPTION)
    (tmp_path / "answer").write_text('{"patterns":[]}')
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    f.app.analyse_scan(preview["token"])
    check_request(tmp_path, preview)
    p = f.app.metrics()["performance"]
    assert p["metered"] == p["requests"] == 1
    assert p["inputs"] == 765 and p["outputs"] == 123


def test_subscription_review_requires_preview_and_explicit_apply(review, tmp_path):
    f = review
    f.app.configure(SUBSCRIPTION)
    assert Bridge(f.app, lambda: None).invoke("codex_status", [])["value"]["ready"]
    invocation = tmp_path / "invocation"
    preview = f.preview()
    assert "Codex" in preview["data"]["model"]
    f.app.discard()
    with pytest.raises(Problem, match="expired"):
        f.app.analyse(preview["token"])
    assert not invocation.exists()
    preview = f.preview()
    (tmp_path / "answer").write_text(json.dumps(f.fake({}, preview["data"])))
    assert not invocation.exists()
    rid = f.app.analyse(preview["token"])
    args = check_request(tmp_path, preview)
    assert "--ephemeral" in args and "--ignore-user-config" in args
    assert args[args.index("--sandbox") + 1] == "read-only"
    assert 'forced_login_method="chatgpt"' in args
    assert "--strict-config" in args
    assert "skills.bundled.enabled=false" in args
    assert "skills.include_instructions=false" in args
    assert f.app.get(rid)["status"] == "proposed"
    f.app.decide(rid, "accept")
    assert OLD in f.path.read_text()
    f.app.change(rid)
    assert NEW in f.path.read_text()
    f.app.change(rid, True)
    assert OLD in f.path.read_text()


def test_sign_in_rechecked_after_preview(review, tmp_path):
    f = review
    f.app.configure(SUBSCRIPTION)
    preview = f.preview()
    (tmp_path / "login").write_text("Logged in using an API key: secret-test-value")
    with pytest.raises(Problem, match="sign in with ChatGPT") as exc:
        f.app.analyse(preview["token"])
    assert "secret-test-value" not in str(exc.value)
    assert not (tmp_path / "invocation").exists()
    assert not f.app.reviews()


def test_no_cli_is_actionable_and_offline_still_works(review, tmp_path, monkeypatch):
    with monkeypatch.context() as m:
        m.setenv("PATH", str(tmp_path / "missing"))
        result = review.app.codex_status()
        assert not result["ready"] and "Install Codex CLI" in result["message"]
    review.app.configure(SUBSCRIPTION)
    assert review.preview("exception")["saved"]
    assert not (tmp_path / "invocation").exists()


@pytest.mark.parametrize(
    ("answer", "error"),
    [(None, "review failed"), ("not JSON", "invalid JSON"), ("x" * 65537, "exceeded 64 KiB")],
    ids=["exit", "invalid-json", "oversize"],
)
def test_bad_codex_response(review, tmp_path, answer, error):
    f = review
    f.app.configure(SUBSCRIPTION)
    if answer is not None:
        (tmp_path / "answer").write_text(answer)
    preview = f.preview()
    with pytest.raises(Problem, match=error):
        f.app.analyse(preview["token"])
    check_request(tmp_path, preview)
    with pytest.raises(Problem, match="expired"):
        f.app.analyse(preview["token"])
    assert not f.app.reviews()


def test_codex_timeout(review, tmp_path, monkeypatch):
    monkeypatch.setattr("obo.codex.TIMEOUT", 0.1)
    review.app.configure(SUBSCRIPTION)
    cli = tmp_path / "codex"
    cli.write_text(cli.read_text().replace('assert "exec" in args', "import time; time.sleep(10)"))
    with pytest.raises(Problem, match="timed out"):
        review.proposal()
    assert not review.app.reviews()


def test_codex_validates_citations_and_diagnosis_only(review, tmp_path):
    f = review
    f.app.configure(SUBSCRIPTION)
    preview = f.preview()
    answer = f.fake({}, preview["data"])
    (tmp_path / "answer").write_text(json.dumps({**answer, "citations": ["unknown"]}))
    with pytest.raises(Problem, match="citation"):
        f.app.analyse(preview["token"])
    (tmp_path / "answer").write_text(json.dumps(answer))
    rid = f.proposal("uncertain")
    r = f.app.get(rid)
    assert r["status"] == "needs_context" and "replacement" not in r["proposal"]
    with pytest.raises(Problem, match="skill edit"):
        f.app.decide(rid, "accept")


@pytest.mark.parametrize(
    ("event", "stderr", "message"),
    [
        (
            {
                "type": "turn.failed",
                "error": {"message": "You've hit your usage limit. private-output"},
            },
            "",
            "subscription usage limit",
        ),
        ({"type": "error", "message": "429 Too Many Requests private-output"}, "", "rate limit"),
        ({}, "ERROR: usage_limit_reached private-output", "subscription usage limit"),
        ({"type": "item.completed", "item": {"text": "usage_limit_reached"}}, "", "review failed"),
    ],
)
def test_codex_failure_identifies_limits_without_exposing_provider_output(
    review, tmp_path, event, stderr, message
):
    review.app.configure(SUBSCRIPTION)
    cli = tmp_path / "codex"
    cli.write_text(
        cli.read_text().replace(
            "if not answer.exists():",
            f"print({json.dumps(event)!r})\nprint({stderr!r}, file=sys.stderr)\nif not answer.exists():",
        )
    )
    with pytest.raises(Problem, match=message) as exc:
        review.proposal()
    assert "private-output" not in str(exc.value)
