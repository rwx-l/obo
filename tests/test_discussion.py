import json

import pytest

from obo.app import App
from obo.common import Problem

from .support import CONNECTION, PACKAGE_ASSESSMENT, Fixture, conversation, package_pattern


class DiscussionFixture(Fixture):
    pattern: str
    examples: list[str]


@pytest.fixture
def local(tmp_path):
    f = DiscussionFixture(tmp_path)
    f.file.unlink()
    conversation(f, "first", skill=f.path)
    conversation(f, "second", "Keep the private exception.", skill=f.path)
    f.setup()
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    (card,) = f.app.discoveries()
    f.pattern = card["id"]
    f.examples = [e["correction"]["ref"] for e in f.app.discovery(f.pattern)["examples"]]

    def reply(settings, data):
        f.calls.append(data)
        return {"reply": "Keep pip for compatibility jobs."}

    f.app.sender = reply
    try:
        yield f
    finally:
        f.app.close()


def test_discussion_uses_selected_context_and_continues_without_changing_a_fix(local):
    f = local
    (card,) = f.app.discoveries()
    f.app.confirm_discovery(f.pattern, card["version"], "Update the install command.")
    detail = f.app.discovery(f.pattern)
    original = f.path.read_bytes()
    chat = f.app.discussion(f.pattern, f.examples)
    assert not f.calls and chat["messages"] == []
    assert chat["context"]["assessment"]["recommendation"] == PACKAGE_ASSESSMENT["recommendation"]
    assert len(chat["context"]["examples"]) == 2
    assert str(f.project) not in json.dumps(chat)
    question = "What exceptions should we keep?"
    chat = f.app.send_discussion(chat["token"], question)
    sent = json.loads(f.calls[0]["messages"][1]["content"])
    assert sent == {**chat["context"], "previous": [], "question": question}
    (pair,) = chat["messages"]
    assert pair["question"] == question
    assert pair["reply"] == "Keep pip for compatibility jobs."
    follow = f.app.send_discussion(chat["token"], "How would we test that?")
    assert json.loads(f.calls[1]["messages"][1]["content"])["previous"] == [
        {"question": question, "reply": pair["reply"]}
    ]
    assert len(follow["messages"]) == len(f.calls) == 2
    f.app.refresh(True)
    assert f.app.discussion(f.pattern, f.examples)["messages"] == follow["messages"]
    assert f.app.discovery(f.pattern) == detail and not f.app.reviews()
    assert f.path.read_bytes() == original


def test_unverified_discussion_withholds_earlier_fixes_and_rechecks_confirmation(local):
    f = local
    chat = f.app.discussion(f.pattern, f.examples)
    preview = f.app.preview_discussion(chat["token"], "Is this still happening?")
    assert preview["verification_required"] is True
    assert "assessment" not in preview and "diagnosis" not in preview
    assert "compatibility jobs" not in json.dumps(preview)
    assert len(preview["examples"]) == 2
    (card,) = f.app.discoveries()
    f.app.confirm_discovery(f.pattern, card["version"], "Private local action")
    confirmed = f.app.discussion(f.pattern, f.examples)
    assert "assessment" in confirmed["context"]
    assert "Private local action" not in json.dumps(confirmed["context"])
    f.app.resolve_discovery(f.pattern, card["version"], False)
    rechecked = f.app.discussion(f.pattern, f.examples)
    assert rechecked["context"] == chat["context"]
    assert not f.calls


def test_only_selected_evidence_and_same_context_history_are_sent(local):
    f = local
    (card,) = f.app.discoveries()
    f.app.confirm_discovery(f.pattern, card["version"], "Update the install command.")
    chat = f.app.discussion(f.pattern, f.examples)
    f.app.send_discussion(chat["token"], "A confidential question.")
    selected = [
        e["correction"]["ref"]
        for e in f.app.discovery(f.pattern)["examples"]
        if e["correction"]["session"] == "first"
    ]
    narrowed = f.app.discussion(f.pattern, selected)
    assert len(narrowed["messages"]) == 1
    assert "assessment" not in narrowed["context"]
    assert not narrowed["context"]["previous"]
    f.app.send_discussion(narrowed["token"], "Review the first only.")
    assert "confidential" not in json.dumps(f.calls[-1])
    assert "private exception" not in json.dumps(f.calls[-1])
    assert "compatibility jobs" not in json.dumps(f.calls[-1])
    f.app.configure({"provider": "codex"})
    switched = f.app.discussion(f.pattern, selected)
    assert len(switched["messages"]) == 2 and not switched["context"]["previous"]
    f.app.send_discussion(switched["token"], "Compare the alternatives.")
    assert "max_completion_tokens" not in f.calls[-1]


def test_stale_context_or_cancelled_chat_cannot_be_sent(local):
    f = local
    chat = f.app.discussion(f.pattern, f.examples)
    f.app.discard()
    with pytest.raises(Problem, match="expired"):
        f.app.send_discussion(chat["token"], "Send now.")
    chat = f.app.discussion(f.pattern, f.examples)
    conversation(f, "first", "Changed after opening.")
    with pytest.raises(Problem):
        f.app.send_discussion(chat["token"], "Send now.")
    assert not f.calls


def test_failed_reply_does_not_advance_chat_and_retry_needs_fresh_context(local):
    f = local
    chat = f.app.discussion(f.pattern, f.examples)
    f.app.sender = lambda *_: {"reply": "Done", "edit": "replace"}
    with pytest.raises(Problem, match="Invalid discussion reply"):
        f.app.send_discussion(chat["token"], "Draft an edit.")
    with pytest.raises(Problem, match="expired"):
        f.app.send_discussion(chat["token"], "Draft an edit.")
    assert not f.app.discussion(f.pattern, f.examples)["messages"]


def test_discussion_survives_restart_and_is_scoped_to_history(local, tmp_path):
    f = local
    chat = f.app.discussion(f.pattern, f.examples)
    f.app.send_discussion(chat["token"], "Please explain.")
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh()
    restored = f.app.discussion(f.pattern, f.examples)
    assert restored["messages"][0]["question"] == "Please explain."
    alternate = tmp_path / "alternate"
    alternate.mkdir()
    for file in f.source.glob("*.jsonl"):
        (alternate / file.name).write_bytes(file.read_bytes())
    f.app.choose("source", alternate)
    f.app.configure(CONNECTION)
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    assert not f.app.discussion(f.pattern, f.examples)["messages"]
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    current = f.app.discussion(f.pattern, f.examples)
    assert current["messages"] == restored["messages"]
    assert not f.app.clear_discussion(current["token"])["messages"]
    assert f.app.discovery(f.pattern)["assessment"]
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT count(*) FROM discussions").fetchone()[0]


def test_chat_caps_followup_context_and_remains_readable_when_offline(local):
    f = local
    chat = f.app.discussion(f.pattern, f.examples)
    for i in range(10):
        chat = f.app.send_discussion(chat["token"], f"Option {i}")
    assert len(chat["messages"]) == 10
    assert [p["question"] for p in chat["context"]["previous"]] == [
        f"Option {i}" for i in range(2, 10)
    ]
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    offline = f.app.discussion(f.pattern, f.examples)
    assert offline["messages"] == chat["messages"]
    with pytest.raises(Problem, match="Configure a model"):
        f.app.send_discussion(offline["token"], "Can we do that?")
    assert len(f.calls) == 10
    f.app.delete("DELETE")
    assert f.app.db.execute("SELECT count(*) FROM discussions").fetchone()[0] == 0


def test_registry_check_handles_a_source_first_named_in_chat(local, tmp_path):
    f = local
    old = f.app.discussion(f.pattern, f.examples)
    f.app.send_discussion(old["token"], "Is there a fix?")
    kit = tmp_path / "agent-kit"
    kit.mkdir()
    (kit / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit])
    chat = f.app.discussion(f.pattern, f.examples)
    assert len(chat["messages"]) == 1
    assert not chat["context"]["previous"] and "assessment" not in chat["context"]
    assert "agent-kit" not in json.dumps(chat["context"])
    question = "Do I need to install agent-kit in Obo?"
    preview = f.app.preview_discussion(chat["token"], question)
    assert preview["question_registered_sources"] == [{"name": "agent-kit", "available": True}]
    assert str(tmp_path) not in json.dumps(preview)
    assert not f.app.preview_discussion(chat["token"], "agent-kit-other?").get(
        "question_registered_sources"
    )
    assert len(f.calls) == 1
    chat = f.app.send_discussion(chat["token"], question)
    assert json.loads(f.calls[-1]["messages"][1]["content"]) == preview
    follow = f.app.preview_discussion(chat["token"], "So it is already registered?")
    assert follow["question_registered_sources"] == preview["question_registered_sources"]
    kit.rename(tmp_path / "moved")
    with pytest.raises(Problem, match="context changed"):
        f.app.send_discussion(chat["token"], "So it is already registered?")
    assert len(f.calls) == 2


def test_inbox_step_is_opt_in_and_prior_messages_stay_with_their_context(local):
    f = local
    key = f.pattern
    (card,) = f.app.discoveries()
    step = "Only change nightly-ci.yml."
    f.app.confirm_discovery(key, card["version"], step)
    with pytest.raises(Problem, match="next step changed"):
        f.app.discussion(key, f.examples, "Outdated step")
    chat = f.app.discussion(key, f.examples, step)
    assert not f.calls
    assert f.app.preview_discussion(chat["token"], "Scope?")["inbox_step"] == step
    f.app.send_discussion(chat["token"], "Scope?")
    assert json.loads(f.calls[0]["messages"][1]["content"])["inbox_step"] == step
    private = f.app.discussion(key, f.examples)
    assert "inbox_step" not in private["context"] and not private["context"]["previous"]
    shared = f.app.discussion(key, f.examples, step)
    assert len(shared["context"]["previous"]) == 1
    f.app.confirm_discovery(key, card["version"], "Only change docs.", step)
    with pytest.raises(Problem, match="expired"):
        f.app.send_discussion(shared["token"], "What now?")
    assert len(f.calls) == 1
