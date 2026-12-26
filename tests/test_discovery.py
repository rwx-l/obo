import json

import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import (
    CONNECTION,
    PACKAGE_ASSESSMENT,
    Fixture,
    conversation,
    diagnosis,
    package_pattern,
)


@pytest.fixture
def local(tmp_path):
    f = Fixture(tmp_path)
    f.file.unlink()
    try:
        yield f
    finally:
        f.app.close()


def scan(f):
    batch = f.app.scan_batch()
    preview = f.app.preview_scan([e["ref"] for e in batch["items"]])
    original = f.app.sender
    try:
        f.app.sender = lambda _, data: package_pattern(data)
        f.app.analyse_scan(preview["token"])
    finally:
        f.app.sender = original


def test_scan_includes_paraphrases_without_cues_and_only_groups_model_citations(local):
    f = local
    conversation(f, "one", "This repo manages packages with uv.\nCan you redo that?")
    other = conversation(f, "two", "The team moved away from pip ages ago.")
    conversation(f, "question", "What does that mean?")
    conversation(f, "reverse", "Use pip instead of uv.")
    f.setup()
    assert f.app.discoveries() == []
    batch = f.app.scan_batch()
    assert batch["pending"] == 4
    preview = f.app.preview_scan([e["ref"] for e in batch["items"]])
    exchanges = json.loads(preview["data"]["messages"][1]["content"])["exchanges"]
    assert {e["follow_up"] for e in exchanges} == {
        "This repo manages packages with uv.\nCan you redo that?",
        "The team moved away from pip ages ago.",
        "What does that mean?",
        "Use pip instead of uv.",
    }
    assert not f.calls
    ids = [e["id"] for e in exchanges if e["follow_up"].startswith(("This", "The team"))]
    f.app.sender = lambda *_: {
        "patterns": [
            {
                "title": "Install packages with uv",
                "citations": ids,
                "assessment": PACKAGE_ASSESSMENT,
            }
        ]
    }
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert card["count"] == 2 and card["status"] == "new"
    assert card["title"] == "Install packages with uv"
    assert f.app.scan_batch()["pending"] == 0
    assert b"The team moved away" not in (f.home / "private.sqlite").read_bytes()
    other.unlink()
    f.app.refresh()
    assert f.app.discoveries() == []


def test_examples_pair_requests_and_replies_with_task_local_skill_evidence(local):
    f = local
    conversation(f, "first", skill=f.path)
    conversation(f, "second", skill=f.path, repeat=2)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e for e in detail["examples"]}
    assert by_session["first"]["request"]["text"] == "Install pytest."
    assert by_session["first"]["reply"]["text"] == "pip install pytest"
    assert by_session["first"]["skills"] == [
        {"name": "release", "id": f.key, "event": "File read", "line": 3, "registered": True}
    ]
    assert by_session["second"]["skills"] == []
    assert not f.calls


def test_dismiss_and_restore_are_local_survive_rebuild_and_clear_with_project_data(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    f.app.dismiss_discovery(card["id"], True)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    f.app.dismiss_discovery(card["id"], False)
    assert f.app.discoveries() == [card]
    f.app.dismiss_discovery(card["id"], True)
    f.app.delete("DELETE")
    assert f.app.discoveries() == []
    assert f.app.scan_batch()["pending"] == 2
    assert not f.calls


def test_investigation_is_opt_in_scoped_and_single_use_without_a_skill(local):
    f = local
    conversation(f, "one")
    private = conversation(f, "two")
    private.write_text(private.read_text().replace("Install pytest.", "Sensitive example."))
    f.setup()
    scan(f)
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
    assert f.app.discoveries()[0]["status"] == "analysed"
    scan(f)
    assert f.app.discoveries()[0]["status"] == "changed"


def test_stale_discovery_cannot_be_sent_and_invalid_citations_are_rejected(local):
    f = local
    conversation(f, "one")
    other = conversation(f, "two")
    f.setup()
    scan(f)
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


def test_matching_singletons_over_separate_scans_requires_distinct_sessions(local):
    f = local
    conversation(f, "one", repeat=2)
    f.setup()
    scan(f)
    assert not f.app.discoveries()
    assert f.app.scan_batch()["candidates"] == 1
    assert not f.calls
    conversation(f, "two", "Our tooling is built around uv.")
    f.app.refresh(True)
    (item,) = f.app.scan_batch()["items"]
    private = f.app.preview_scan([item["ref"]], False)
    assert "Prefer uv" not in json.dumps(private)
    preview = f.app.preview_scan([item["ref"]])
    context = json.loads(preview["data"]["messages"][1]["content"])
    assert context["previous"] == {"P1": "Prefer uv for packages"}
    assert len(context["exchanges"]) == 1
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(preview["token"])
    (card,) = f.app.discoveries()
    assert card["count"] == 2
    assert card["title"] == "Prefer uv for packages"
    assert f.app.scan_batch()["candidates"] == 0
    assessment = f.app.discovery(card["id"])["assessment"]
    assert assessment["matched"] and assessment["citations"] == [item["ref"]]


def test_nested_skill_is_scoped_to_its_task_despite_duplicate_name(local):
    f = local
    nested = f.project / "service"
    path = nested / ".agents/skills/release/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text(f.path.read_text())
    conversation(f, "nested", skill=path, cwd=nested)
    conversation(f, "root", skill=path)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    by_session = {e["correction"]["session"]: e["skills"] for e in detail["examples"]}
    (recorded,) = by_session["root"]
    assert recorded["absolute"] == str(path) and not recorded["registered"]
    (source,) = by_session["nested"]
    assert source["name"] == "release" and source["id"] != f.key and not source["registered"]


def test_discovery_decisions_and_previews_stay_with_the_history_folder(local, tmp_path):
    f = local
    conversation(f, "first")
    conversation(f, "second")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    f.app.dismiss_discovery(key, True)
    original = f.source
    f.source = tmp_path / "separate-history"
    f.source.mkdir()
    conversation(f, "first")
    conversation(f, "second")
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    assert f.app.discoveries() == []
    scan(f)
    assert f.app.discoveries() == [card]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    preview = f.app.preview_discovery(key, refs)
    f.app.choose("source", original)
    f.app.configure(CONNECTION)
    assert f.app.discoveries()[0]["status"] == "dismissed"
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls


def test_unregistered_skill_suggestions_stay_local_until_registration(local, tmp_path):
    f = local
    path = tmp_path / "private-source/SKILL.md"
    path.parent.mkdir()
    path.write_text(f.path.read_text())
    conversation(f, "first", skill=path)
    conversation(f, "second", skill=path)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    examples = f.app.discovery(card["id"])["examples"]
    (skill,) = examples[0]["skills"]
    assert skill["name"] == "private-source" and not skill["registered"]
    refs = [e["correction"]["ref"] for e in examples]
    preview = f.app.preview_discovery(card["id"], refs)
    assert "private-source" not in json.dumps(preview)
    key = f.app.register_observed(
        skill["id"], examples[0]["reply"]["ref"], False, lambda: path.parent
    )
    assert f.app.discovery(card["id"])["examples"][0]["skills"][0]["id"] == key
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls


def test_scan_is_single_use_and_bound_to_the_previewed_exchange(local):
    f = local
    changed = conversation(f, "changed")
    conversation(f, "private", "Do not include this example.")
    f.setup()
    item = next(e for e in f.app.scan_batch()["items"] if e["session"] == "changed")
    preview = f.app.preview_scan([item["ref"]])
    assert "Do not include" not in json.dumps(preview)
    assert str(f.project) not in json.dumps(preview)
    f.app.discard()
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    preview = f.app.preview_scan([item["ref"]])
    # Change only the request, leaving the selected follow-up at the same offset.
    changed.write_text(changed.read_text().replace("Install pytest.", "Install pandas."))
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_scan(preview["token"])
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    assert not f.calls
    assert f.app.scan_batch()["pending"] == 2


@pytest.mark.parametrize(
    "invalid",
    [
        {"title": "Unknown exchange", "citations": ["E9"]},
        {"match": "P1", "citations": ["E1"]},
        {"title": "Duplicate", "citations": ["E1", "E1"]},
        {"title": "Missing", "citations": []},
        {"title": "Blank\nline", "citations": ["E1"]},
    ],
)
def test_invalid_pattern_leaves_whole_batch_pending(local, invalid):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    refs = [item["ref"] for item in f.app.scan_batch()["items"]]
    preview = f.app.preview_scan(refs)
    f.app.sender = lambda _, data: {"patterns": [*package_pattern(data)["patterns"], invalid]}
    with pytest.raises(Problem, match="Invalid discovery"):
        f.app.analyse_scan(preview["token"])
    assert f.app.discoveries() == []
    assert f.app.scan_batch()["pending"] == 2


def test_offline_index_allows_paging_then_only_approved_exchanges_are_checkpointed(local):
    f = local
    for n in range(14):
        conversation(f, str(n), f"An ordinary follow-up {n}.")
    f.setup()
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    first = f.app.scan_batch()
    assert first["pending"] == 14 and first["scanned"] == 0
    assert len(first["items"]) == first["size"] == 12
    older = f.app.scan_batch(first["size"])
    refs = [item["ref"] for item in older["items"]]
    assert len(refs) == 2 and not set(refs).intersection(i["ref"] for i in first["items"])
    with pytest.raises(Problem, match="Configure a model"):
        f.app.preview_scan(refs)
    assert f.app.discoveries() == []
    assert not f.calls
    f.app.configure({"provider": "codex"})
    preview = f.app.preview_scan(refs)
    assert preview["endpoint"] == "codex exec"
    assert "max_completion_tokens" not in preview["data"]

    def empty(settings, data):
        f.calls.append(data)
        return {"patterns": []}

    f.app.sender = empty
    f.app.analyse_scan(preview["token"])
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(preview["token"])
    assert f.calls == [preview["data"]]
    f.app.refresh(True)
    assert f.app.discoveries() == []
    batch = f.app.scan_batch()
    assert batch["items"] == first["items"]
    assert batch["pending"] == 12 and batch["scanned"] == 2
    assert batch["runs"][0]["patterns"] == 0


def test_scan_progress_and_run_history_distinguish_failure_from_no_repeats(local):
    f = local
    conversation(f, "one", "private follow-up")
    conversation(f, "two", "unrelated")
    f.setup()
    bridge = Bridge(f.app, lambda: None)
    ref = f.app.scan_batch()["items"][0]["ref"]
    token = f.app.preview_scan([ref])["token"]

    def limited(_, data):
        assert bridge.invoke("scan_progress", [token])["value"] == {
            "phase": "waiting",
            "completed": 0,
        }
        raise Problem("Codex reported a subscription usage limit.")

    f.app.sender = limited
    with pytest.raises(Problem, match="usage limit"):
        f.app.analyse_scan(token)
    assert bridge.invoke("scan_progress", [token])["value"] is None
    batch = f.app.scan_batch()
    assert batch["pending"] == 2
    (failed,) = batch["runs"]
    assert failed["state"] == "failed" and "usage limit" in failed["error"]
    assert failed["patterns"] is None
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    f.app.refresh(True)
    batch = f.app.scan_batch()
    assert batch["candidates"] == 1 and not f.app.discoveries()
    completed, earlier = batch["runs"]
    assert completed["state"] == "complete" and completed["patterns"] == 1
    assert completed["size"] == 1 and completed["duration"] >= 0 and completed["started"]
    assert earlier == failed
    assert "private follow-up" not in json.dumps(batch["runs"])
    assert "Prefer uv" not in json.dumps(batch["runs"])
    f.app.delete("DELETE")
    assert not f.app.scan_batch()["runs"]


def test_reopening_after_interruption_preserves_pending_batch_and_limits_history(local):
    f = local
    conversation(f, "one")
    f.setup()
    ref = f.app.scan_batch()["items"][0]["ref"]

    def stop(*args):
        raise SystemExit()

    f.app.sender = stop
    with pytest.raises(SystemExit):
        f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh()
    batch = f.app.scan_batch()
    assert batch["runs"][0]["state"] == "interrupted"
    assert batch["pending"] == 1 and batch["scanned"] == 0

    def failed(*args):
        raise OSError("private provider details")

    f.app.sender = failed
    for _ in range(20):
        with pytest.raises(Problem, match="Scan failed"):
            f.app.analyse_scan(f.app.preview_scan([ref])["token"])
    runs = f.app.scan_batch()["runs"]
    assert len(runs) == 20 and all(r["state"] == "failed" for r in runs)
    assert "private provider details" not in json.dumps(runs)


def test_one_approval_processes_all_selected_pages_and_matches_across_requests(local):
    f = local
    for n in range(27):
        conversation(f, str(n), f"Use uv for package {n}.")
    f.setup()
    batch = f.app.scan_batch()
    refs = batch["refs"]
    assert len(refs) == batch["pending"] == 27
    selected = [ref for i, ref in enumerate(refs) if i not in (0, 13)]
    preview = f.app.preview_scan(selected)
    assert len(preview["additional"]) == 2 and not f.calls

    def send(_, data):
        context = json.loads(data["messages"][1]["content"])
        f.calls.append(context)
        if len(f.calls) == 1:
            conversation(f, "late", "New exchange outside the selection.")
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert [len(c["exchanges"]) for c in f.calls] == [12, 12, 1]
    assert f.calls[1]["previous"] == {"P1": "Prefer uv for packages"}
    assert [c["exchanges"] for c in f.calls] == [
        json.loads(content)["exchanges"]
        for content in [preview["data"]["messages"][1]["content"], *preview["additional"]]
    ]
    after = f.app.scan_batch()
    assert after["pending"] == 3 and after["scanned"] == 25
    assert set(after["refs"]).intersection(refs) == {refs[0], refs[13]}
    assert f.app.discoveries()[0]["count"] == 25
    (run,) = after["runs"]
    assert run["state"] == "complete" and run["completed"] == run["size"] == 25
    assert run["patterns"] == 1


@pytest.mark.parametrize("reason", ["quota", "stop", "changed"])
def test_queue_checkpoints_completed_exchanges_and_stops_before_more_spending(local, reason):
    f = local
    for n in range(26):
        conversation(f, str(n))
    f.setup()
    refs = f.app.scan_batch()["refs"]
    later = f.app.scan_batch(12)["items"][0]["session"]
    token = f.app.preview_scan(refs)["token"]
    bridge = Bridge(f.app, lambda: None)

    def send(_, data):
        progress = bridge.invoke("scan_progress", [token])["value"]
        assert progress["completed"] == len(f.calls) * 12
        f.calls.append(data)
        if reason == "stop":
            bridge.invoke("stop_scan", [token])
        if reason == "changed":
            conversation(f, later, "Unapproved replacement.")
        if reason == "quota" and len(f.calls) == 2:
            raise Problem("Subscription usage limit reached.")
        return package_pattern(data)

    f.app.sender = send
    if reason == "stop":
        f.app.analyse_scan(token)
    else:
        with pytest.raises(Problem, match="usage limit|Evidence changed"):
            f.app.analyse_scan(token)
    assert len(f.calls) == (2 if reason == "quota" else 1)
    batch = f.app.scan_batch()
    assert batch["scanned"] == 12 and batch["pending"] == 14
    assert not set(refs[:12]).intersection(batch["refs"])
    (run,) = batch["runs"]
    assert run["state"] == ("stopped" if reason == "stop" else "failed")
    assert run["completed"] == 12 and run["size"] == 26
    with pytest.raises(Problem, match="expired"):
        f.app.analyse_scan(token)
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(batch["refs"])["token"])
    assert f.app.scan_batch()["pending"] == 0
    assert f.app.discoveries()[0]["count"] == 26


def test_large_exchanges_are_split_automatically_within_the_request_limit(local):
    f = local
    for n in range(12):
        path = conversation(f, str(n), "長" * 1500)
        path.write_text(path.read_text().replace("Install pytest.", "請" * 1200))
    f.setup()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    assert preview["additional"]

    def send(_, data):
        assert len(json.dumps(data, ensure_ascii=False).encode()) <= 65536
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert len(f.calls) == len(preview["additional"]) + 1
    assert f.app.scan_batch()["pending"] == 0
    assert f.app.discoveries()[0]["count"] == 12


def test_upgrade_preserves_previous_completed_run_counts(local):
    f = local
    conversation(f, "one")
    f.setup()
    scan(f)
    with f.app.db:
        f.app.db.execute("ALTER TABLE discovery_runs DROP COLUMN completed")
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh()
    batch = f.app.scan_batch()
    assert batch["pending"] == 0
    assert batch["runs"][0]["completed"] == batch["runs"][0]["size"] == 1


def test_all_pending_refreshes_before_preview_and_stops_at_approved_selection(local):
    f = local
    for n in range(13):
        conversation(f, str(n))
    f.setup()
    stale = f.app.scan_batch()["refs"]
    conversation(f, "before-preview", "Include this newly indexed exchange.")
    preview = f.app.preview_scan(stale, True, True)
    assert preview["selection"]["pending"] == 14
    assert not f.calls
    conversation(f, "after-preview", "Outside the approved selection.")

    def send(_, data):
        f.calls.append(data)
        return package_pattern(data)

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert len(f.calls) == 2
    assert "Include this newly indexed exchange." in json.dumps(f.calls)
    assert "Outside the approved selection." not in json.dumps(f.calls)
    after = f.app.scan_batch()
    assert after["scanned"] == after["runs"][0]["size"] == 14
    assert after["items"][0]["session"] == "after-preview"
    assert after["pending"] == 1


def test_scan_saves_a_full_assessment_with_citations_in_the_same_request(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    long_rule = (
        "Use the project's selected package manager. " * 15
        + "\n\nKeep pip for the compatibility job."
    )
    fields = {
        "classification": "User preference",
        "status": "Needs review",
        "observation": "The user asked for uv twice.",
        "recommendation": long_rule,
        "reasoning": "Both examples concern the same project.",
        "exceptions": "The compatibility job has different constraints.",
        "next_step": "Check the project's installation guide.",
    }

    def send(_, data):
        f.calls.append(data)
        return {
            "patterns": [
                {"title": "Package installation", "citations": ["E1", "E2"], "assessment": fields}
            ]
        }

    f.app.sender = send
    f.app.analyse_scan(preview["token"])
    assert f.calls == [preview["data"]]
    assert "recommendation" in f.calls[0]["messages"][0]["content"]
    (card,) = f.app.discoveries()
    assert card["title"] == "Package installation"
    detail = f.app.discovery(card["id"])
    assessment = detail["assessment"]
    assert {k: assessment[k] for k in fields} == fields
    assert assessment["version"] == detail["version"]
    assert assessment["citations"] == [e["correction"]["ref"] for e in detail["examples"]]
    assert not assessment["matched"] and detail["diagnosis"] is None
    f.app.refresh(True)
    assert f.app.discovery(card["id"])["assessment"] == assessment
    assert len(f.calls) == 1


def test_older_discovery_gets_a_previewed_assessment_without_losing_diagnosis(local):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    f.app.sender = diagnosis
    previous = f.app.analyse_discovery(f.app.preview_discovery(key, refs)["token"])
    with f.app.db:
        f.app.db.execute("DELETE FROM discovery_assessments")
    assert f.app.discovery(key)["assessment"] is None
    preview = f.app.preview_discovery(key, refs, True)
    assert "recommendation" in preview["data"]["messages"][0]["content"]
    assert not f.calls
    f.app.sender = lambda *_: {"assessment": PACKAGE_ASSESSMENT, "citations": refs[:1]}
    with pytest.raises(Problem, match="citations"):
        f.app.analyse_discovery(preview["token"])
    assert f.app.discovery(key)["assessment"] is None
    preview = f.app.preview_discovery(key, refs, True)
    f.app.sender = lambda *_: {"assessment": PACKAGE_ASSESSMENT, "citations": refs}
    result = f.app.analyse_discovery(preview["token"])
    detail = f.app.discovery(key)
    assert result == detail["assessment"]
    assert result["recommendation"] == PACKAGE_ASSESSMENT["recommendation"]
    assert detail["diagnosis"] == previous
    assert f.app.scan_batch()["pending"] == 0


@pytest.mark.parametrize("bad", [None, {}, {"recommendation": " "}, {"status": "Verified"}])
def test_bad_automatic_assessment_cannot_replace_previous_results(local, bad):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    key = f.app.discoveries()[0]["id"]
    original = f.app.discovery(key)["assessment"]
    conversation(f, "three")
    f.app.refresh()
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])

    def malformed(_, data):
        response = package_pattern(data)
        pattern = response["patterns"][0]
        if bad is None:
            del pattern["assessment"]
        else:
            pattern["assessment"] = {**PACKAGE_ASSESSMENT, **bad} if bad else {}
        return response

    f.app.sender = malformed
    with pytest.raises(Problem, match="Invalid discovery assessment"):
        f.app.analyse_scan(preview["token"])
    assert f.app.scan_batch()["pending"] == 1
    assert f.app.discovery(key)["assessment"] == original


def test_discovery_checks_registration_without_sharing_unrelated_sources(local, tmp_path):
    f = local
    conversation(f, "named", "Register agent-kit.")
    conversation(f, "other", "Registration first.")
    f.setup()
    kit = tmp_path / "agent-kit"
    private = tmp_path / "private-library"
    for directory in (kit, private):
        directory.mkdir()
        (directory / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit, private])
    selection = f.app.scan_batch()["refs"]
    preview = f.app.preview_scan(selection)
    assert not f.calls
    assert "private-library" not in json.dumps(preview)
    assert str(tmp_path) not in json.dumps(preview)
    data = preview["data"]
    facts = json.loads(data["messages"][1]["content"])["current_obo"]
    assert facts["registered_count"] == 3 and facts["unavailable_count"] == 0
    assert facts["mentioned_registered_sources"] == [{"name": "agent-kit", "available": True}]
    assert "already requires registration" in facts["registration"]
    assert "satisfied requirements" in data["messages"][0]["content"]
    kit.rename(tmp_path / "moved")
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_scan(preview["token"])
    assert not f.calls
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    detail = f.app.discovery(key)
    refs = {e["correction"]["session"]: e["correction"]["ref"] for e in detail["examples"]}
    preview = f.app.preview_discovery(key, [refs["other"]])
    assert "agent-kit" not in json.dumps(preview)
    preview = f.app.preview_discovery(key, list(refs.values()), True)
    facts = json.loads(preview["data"]["messages"][1]["content"])["current_obo"]
    assert facts["unavailable_count"] == 1
    assert facts["mentioned_registered_sources"] == [{"name": "agent-kit", "available": False}]
    (tmp_path / "moved").rename(kit)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.analyse_discovery(preview["token"])
    assert not f.calls
    assert f.app.discoveries()[0]["status"] == "changed"
    updated = f.app.discovery(key)
    assert updated["assessment"]["version"] != updated["version"]
    assert updated["assessment"] == detail["assessment"]


def scan_requirement(f, status, check=None):
    def send(_, data):
        result = package_pattern(data)
        fields = {**PACKAGE_ASSESSMENT, "status": status}
        if check:
            fields["registration_check"] = check
        result["patterns"][0]["assessment"] = fields
        return result

    f.app.sender = send
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    return f.app.discoveries()[0]


@pytest.mark.parametrize(
    ("status", "check", "bucket"),
    [
        ("Needs review", None, "inbox"),
        ("Unclear", None, "verify"),
        ("Potentially resolved", None, "verify"),
        ("Potentially resolved", "policy", "resolved"),
        ("Potentially resolved", "source:project", "verify"),
        ("Potentially resolved", "source:missing", "verify"),
    ],
)
def test_placement_needs_local_confirmation_for_automatic_archive(local, status, check, bucket):
    f = local
    conversation(f, "one", "Obo must require registration before review.")
    conversation(f, "two", "Require registration in Obo before managing skills.")
    f.setup()
    card = scan_requirement(f, status, check)
    assert card["bucket"] == bucket
    assert f.app.scan_batch()["pending"] == 0
    f.app.refresh(True)
    assert f.app.discoveries() == [card]


def test_live_registration_resolves_then_reopens_when_evidence_changes(local, tmp_path):
    f = local
    conversation(f, "one", "Register agent-kit with Obo.")
    conversation(f, "two", "Obo should have agent-kit registered.")
    f.setup()
    first = scan_requirement(f, "Needs review", "source:agent-kit")
    assert first["bucket"] == "inbox"
    kit = tmp_path / "agent-kit"
    kit.mkdir()
    (kit / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit])
    (verified,) = f.app.discoveries()
    assert verified["bucket"] == "resolved" and "agent-kit" in verified["reason"]
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.resolve_discovery(first["id"], first["version"], True)
    kit.rename(tmp_path / "moved")
    assert f.app.discoveries()[0]["bucket"] == "verify"
    (tmp_path / "moved").rename(kit)
    assert f.app.discoveries() == [verified]
    second = tmp_path / "nested/agent-kit"
    second.mkdir(parents=True)
    (second / "SKILL.md").write_bytes(f.path.read_bytes())
    (duplicate,) = f.app.register_directories([second])
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.unregister_library(duplicate)
    assert f.app.discoveries() == [verified]
    assert not f.calls
    conversation(f, "recurrence", "Obo registered the wrong checkout of agent-kit.")
    f.app.refresh()
    next_card = scan_requirement(f, "Needs review")
    assert next_card["id"] == first["id"] and next_card["bucket"] == "inbox"


def test_legacy_resolution_is_local_reversible_and_scoped_to_current_evidence(local, tmp_path):
    f = local
    conversation(f, "one")
    conversation(f, "two")
    f.setup()
    scan(f)
    with f.app.db:
        f.app.db.execute("DELETE FROM discovery_assessments")
    (old,) = f.app.discoveries()
    assert old["bucket"] == "verify"
    args = (old["id"], old["version"])
    with pytest.raises(Problem, match="available registered source"):
        f.app.resolve_discovery(*args, True, "missing")
    f.app.resolve_discovery(*args, True, "project")
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh(True)
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "SKILL.md").write_bytes(f.path.read_bytes())
    (added,) = f.app.register_directories([extra])
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    f.app.unregister_library(added)
    f.app.resolve_discovery(*args, False)
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.resolve_discovery(*args, True)
    f.app.dismiss_discovery(old["id"], True)
    assert f.app.discoveries()[0]["bucket"] == "dismissed"
    f.app.dismiss_discovery(old["id"], False)
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    assert not f.calls
    conversation(f, "new")
    f.app.refresh()
    scan(f)
    assert f.app.discoveries()[0]["bucket"] == "inbox"
    f.app.resolve_discovery(old["id"], f.app.discoveries()[0]["version"], True)
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM discovery_decisions").fetchall()


def test_source_check_needs_a_cited_user_mention_and_live_registration(local, tmp_path):
    f = local
    conversation(f, "one", "Register agent-kit.")
    conversation(f, "two", "Use Obo to register agent-kit.")
    f.setup()
    kit = tmp_path / "agent-kit"
    kit.mkdir()
    (kit / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.register_directories([kit])
    card = scan_requirement(f, "Potentially resolved", "source:agent-kit")
    assert card["bucket"] == "resolved"
    f.app.resolve_discovery(card["id"], card["version"], False)
    assert f.app.discoveries()[0]["bucket"] == "verify"
    key = card["id"]
    refs = [e["correction"]["ref"] for e in f.app.discovery(key)["examples"]]
    f.app.sender = lambda *_: {
        "assessment": {
            **PACKAGE_ASSESSMENT,
            "status": "Potentially resolved",
            "registration_check": "source:agent-kit",
        },
        "citations": refs,
    }
    f.app.analyse_discovery(f.app.preview_discovery(key, refs, True)["token"])
    assert f.app.discoveries()[0]["bucket"] == "resolved"
    kit.rename(tmp_path / "missing")
    assert f.app.discoveries()[0]["bucket"] == "verify"


def test_discovery_highlights_matching_commands_and_current_registered_rules_locally(local):
    f = local
    f.path.write_text(
        f.path.read_text() + "\n" + "Unrelated.\n" * 100 + "Run pip install pytest only in CI.\n"
    )
    log = conversation(f, "first", skill=f.path)
    log.write_text(
        log.read_text().replace(
            "pip install pytest", "Background. " * 100 + "pip install pytest" + " More." * 200
        )
    )
    conversation(f, "second")
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    detail = f.app.discovery(card["id"])
    example = next(e for e in detail["examples"] if e["reply"]["session"] == "first")
    excerpt = example["reply"]["excerpt"]
    assert "pip install pytest" in excerpt and len(excerpt) < 500
    rule = detail["instructions"][f.key]
    assert "Run pip install pytest only in CI." in rule["passage"]
    assert "trivy" not in rule["passage"]
    assert "Unrelated." in rule["context"] and "trivy" not in rule["context"]
    assert (
        rule["line"]
        == f.path.read_text().splitlines().index("Run pip install pytest only in CI.") + 1
    )
    preview = f.app.preview_discovery(card["id"], [example["correction"]["ref"]])
    assert "only in CI" not in json.dumps(preview)
    assert not f.calls


def test_review_stays_with_discovery_and_rejects_unrelated_or_stale_evidence(local):
    f = local
    conversation(f, "one", skill=f.path)
    conversation(f, "two", skill=f.path)
    f.setup()
    scan(f)
    (card,) = f.app.discoveries()
    key = card["id"]
    detail = f.app.discovery(key)
    refs = [e["correction"]["ref"] for e in detail["examples"]]
    origin = {"id": key, "version": detail["version"], "sha256": f.app.skill(f.key)["sha256"]}
    rid = f.app.preview(refs, [], f.key, "exception", origin)["saved"]
    f.app.preview(refs, [], f.key, "exception")
    f.app.refresh(True)
    (review,) = f.app.reviews(key)
    assert review["id"] == rid and review["status"] == "exception"
    assert len(f.app.reviews()) == 2
    conversation(f, "three")
    f.app.refresh()
    other = next(t for t in f.app.search({})["items"] if t["session"] == "three")
    with pytest.raises(Problem, match="current discovery"):
        f.app.preview([other["ref"]], [], f.key, "exception", origin)
    f.path.write_text(f.path.read_text() + "\nChanged rule.")
    with pytest.raises(Problem, match="skill changed"):
        f.app.preview(refs, [], f.key, "exception", origin)
    scan(f)
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.preview(refs, [], f.key, "exception", origin)
    assert not f.calls
