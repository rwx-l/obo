import json

import pytest

from obo.common import Problem

from .support import CONNECTION, Fixture, conversation, diagnosis


@pytest.fixture
def local(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    try:
        yield f
    finally:
        f.app.close()


def test_recurring_corrections_require_separate_conversations_and_preserve_direction(local):
    f = local
    conversation(f, "one", repeat=2)
    conversation(f, "reverse", "Use pip instead of uv.")
    for i in range(2):
        conversation(f, f"question{i}", "What does that mean?")
    f.setup()
    assert f.app.discoveries() == []
    other = conversation(f, "two", "Please use `uv` rather than pip!")
    f.app.refresh()
    (card,) = f.app.discoveries()
    assert card["count"] == 2 and card["status"] == "new"
    assert "uv" in card["title"]
    assert b"Use uv instead of pip." not in (f.home / "private.sqlite").read_bytes()
    other.unlink()
    f.app.refresh()
    assert f.app.discoveries() == []
    assert not f.calls


def test_examples_pair_requests_and_replies_with_task_local_skill_evidence(local):
    f = local
    conversation(f, "first", skill=f.path)
    conversation(f, "second", skill=f.path, repeat=2)
    f.setup()
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e for e in detail["examples"]}
    assert by_session["first"]["request"]["text"] == "Install pytest."
    assert by_session["first"]["reply"]["text"] == "pip install pytest"
    assert by_session["first"]["skills"] == [
        {"name": "release", "id": f.key, "event": "File read", "line": 3, "tracked": True}
    ]
    assert by_session["second"]["skills"] == []
    assert not f.calls


def test_dismiss_and_restore_are_local_survive_rebuild_and_clear_with_project_data(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    (card,) = f.app.discoveries()
    f.app.dismiss_discovery(card["id"], True)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    f.app.dismiss_discovery(card["id"], False)
    assert f.app.discoveries() == [card]
    f.app.dismiss_discovery(card["id"], True)
    f.app.delete("DELETE")
    assert f.app.discoveries() == [card]
    assert not f.calls


def test_investigation_is_opt_in_scoped_and_single_use_without_a_skill(local):
    f = local
    conversation(f, "one")
    private = conversation(f, "two")
    private.write_text(private.read_text().replace("Install pytest.", "Sensitive example."))
    f.setup()
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = [
        e["correction"]["ref"]
        for e in f.app.discovery(key)["examples"]
        if e["correction"]["session"] == "one"
    ]

    def send(settings, data):
        f.calls.append(data)
        return diagnosis(settings, data)

    f.app.sender = send
    preview = f.app.preview_discovery(key, refs)
    assert "Sensitive example" not in json.dumps(preview)
    assert str(f.project) not in json.dumps(preview)
    assert not f.calls
    f.app.discard()
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    preview = f.app.preview_discovery(key, refs)
    f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["diagnosis"]["citations"] == refs
    assert f.app.discoveries()[0]["status"] == "analysed"
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert f.calls == [preview["data"]]
    assert not f.app.reviews()
    conversation(f, "three")
    f.app.refresh()
    assert f.app.discoveries()[0]["status"] == "changed"


def test_stale_discovery_cannot_be_sent_and_invalid_citations_are_rejected(local):
    f = local
    conversation(f, "one")
    other = conversation(f, "two")
    f.setup()
    key = f.app.discoveries()[0]["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    preview = f.app.preview_discovery(key, refs)
    other.unlink()
    with pytest.raises(Problem):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    conversation(f, "two")
    f.app.sender = lambda settings, data: {**diagnosis(settings, data), "citations": ["wrong"]}
    preview = f.app.preview_discovery(key, refs)
    with pytest.raises(Problem, match="citations"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["diagnosis"] is None


def test_common_tool_preference_phrasings_group_without_guessing_about_questions(local):
    f = local
    conversation(f, "one")
    conversation(f, "two", "Use uv, not pip.")
    conversation(f, "three", "Don't use pip. Use uv.")
    conversation(f, "four", "I prefer uv over pip.")
    for i in range(2):
        conversation(f, f"vague{i}", "Why did you do that?")
    f.setup()
    (card,) = f.app.discoveries()
    assert card["count"] == 4


def test_nested_skill_is_scoped_to_its_task_despite_duplicate_name(local):
    f = local
    nested = f.project / "service"
    path = nested / ".agents/skills/release/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(f.path.read_text())
    conversation(f, "nested", skill=path, cwd=nested)
    conversation(f, "root", skill=path)
    f.setup()
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e["skills"] for e in detail["examples"]}
    assert by_session["root"] == []
    (source,) = by_session["nested"]
    assert source["name"] == "release" and source["id"] != f.key and not source["tracked"]


def test_discovery_decisions_and_previews_stay_with_the_history_folder(local, tmp_path):
    f = local
    conversation(f, "first")
    conversation(f, "second")
    f.setup()
    (card,) = f.app.discoveries()
    key = card["id"]
    f.app.dismiss_discovery(key, True)
    original = f.source
    f.source = tmp_path / "separate-history"
    f.source.mkdir()
    conversation(f, "first")
    conversation(f, "second")
    f.app.choose("source", f.source)
    f.app.configure("project", CONNECTION)
    assert f.app.discoveries() == [card]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    preview = f.app.preview_discovery(key, refs)
    f.app.choose("source", original)
    f.app.configure("project", CONNECTION)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
