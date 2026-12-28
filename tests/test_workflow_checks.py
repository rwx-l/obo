import json
import shutil

import pytest

from obo import guidance
from obo.common import Problem

from .test_configuration import asset
from .test_review_files import attach, discover

B = "Check the selected examples for independent evidence of a repeated mistake."
D = "Recommend a concrete corrective action."
ANSWER = {"risks": ["This duplicates the assessment."], "check": "Try a single example."}


def prompts(f):
    folder = f.project / "prompts"
    folder.mkdir()
    path = folder / "A.md"
    path.write_text("Find examples.\n")
    (folder / "B.md").write_text(B + "\nKeep separate cases apart.\nReturn a rating.")
    (folder / "C.md").write_text("Diagnose the reason. PRIVATE")
    (folder / "D.md").write_text(D)
    (folder / "linked.md").symlink_to(f.path)
    return path


def test_check_manual_overlap_and_single_use_request(workspace):
    f = workspace
    path = prompts(f)
    item = asset(f.app, "A.md")
    draft = path.read_text() + B.upper() + "\n" + D
    plan = f.app.preview_configuration(item["id"], item["sha256"], draft)
    report = plan["workflow"]
    assert report["neighbors"] == 3
    assert len(report["warnings"]) == 2
    assert "B.md" in report["warnings"][0] and "D.md" in report["warnings"][1]
    args = ("manual", plan["token"], report["signature"])
    first = f.app.preview_workflow(*args)
    assert "PRIVATE" not in str(first) and str(f.project) not in str(first)
    f.app.discard()
    with pytest.raises(Problem):
        f.app.analyse_workflow(first["token"])
    second = f.app.preview_workflow(*args, True, "Collect examples")
    context = json.loads(second["data"]["messages"][1]["content"])
    assert "PRIVATE" in str(context["nearby_documents"])
    assert context["goal"] == "Collect examples" and "release" not in str(context)
    assert not f.calls
    f.app.sender = lambda _, data: f.calls.append(data) or ANSWER
    assert f.app.analyse_workflow(second["token"]) == ANSWER
    with pytest.raises(Problem):
        f.app.analyse_workflow(second["token"])
    assert f.calls == [second["data"]]
    with pytest.raises(Problem, match="warnings"):
        f.app.save_configuration(plan["token"])
    assert path.read_text() == "Find examples.\n"
    f.app.save_configuration(plan["token"], report["signature"])
    assert path.read_text() == draft


def test_check_stale_context_and_invalid_model_response(workspace):
    f = workspace
    path = prompts(f)
    item = asset(f.app, "A.md")
    plan = f.app.preview_configuration(item["id"], item["sha256"], D)
    args = ("manual", plan["token"], plan["workflow"]["signature"])
    f.app.sender = lambda _, data: f.calls.append(data) or {**ANSWER, "decision": "apply"}
    preview = f.app.preview_workflow(*args)
    with pytest.raises(Problem, match="Invalid workflow review"):
        f.app.analyse_workflow(preview["token"])
    preview = f.app.preview_workflow(*args)
    (path.parent / "D.md").write_text("Changed step")
    with pytest.raises(Problem, match="context changed"):
        f.app.analyse_workflow(preview["token"])
    with pytest.raises(Problem, match="context changed"):
        f.app.save_configuration(plan["token"], plan["workflow"]["signature"])
    assert len(f.calls) == 1
    assert path.read_text() == "Find examples.\n"


def test_check_reviewed_change_and_revision(workspace):
    f = workspace
    path = prompts(f)
    path.write_text("SECRET LINE\nFind examples.\nPRIVATE LINE\n")
    kind = "System prompt improvement"
    card = discover(f, kind)[kind]
    target = attach(f, card, path)
    detail = f.app.discovery(card["id"])
    refs = [example["correction"]["ref"] for example in detail["examples"]]
    origin = {
        "id": card["id"],
        "version": detail["version"],
        "sha256": detail["files"][0]["sha256"],
        "lines": [2, 2],
    }
    request = f.app.preview(refs, [], target, "standing", origin)
    f.app.sender = lambda *_: {
        "decision": "edit",
        "reason": "EDITOR RATIONALE",
        "instruction": "Expand.",
        "uncertainty": "Possible overlap.",
        "citations": refs,
        "task": "Try a scan.",
        "expected": "Find a result.",
        "preserve": "Keep grouping.",
        "old": "Find examples.",
        "replacement": B + "\n" + D,
    }
    rid = f.app.analyse(request["token"])
    report = f.app.inspect(rid)["workflow"]
    assert len(report["warnings"]) == 2
    with pytest.raises(Problem, match="warnings"):
        f.app.decide(rid, "accept")
    preview = f.app.preview_workflow("review", rid, report["signature"])
    data = str(preview["data"])
    assert B in data and D in data
    assert all(word not in data for word in ("SECRET", "PRIVATE", "EDITOR RATIONALE", refs[0]))
    f.app.sender = lambda _, data: f.calls.append(data) or ANSWER
    assert f.app.analyse_workflow(preview["token"]) == ANSWER
    assert f.app.get(rid)["status"] == "proposed"
    preview = f.app.preview_workflow("review", rid, report["signature"])
    f.app.decide(rid, "revise", D)
    with pytest.raises(Problem, match="Draft changed"):
        f.app.analyse_workflow(preview["token"])
    assert len(f.calls) == 1
    with pytest.raises(Problem, match="warnings"):
        f.app.decide(rid, "accept", report["signature"])
    changed = f.app.inspect(rid)["workflow"]
    f.app.decide(rid, "accept", changed["signature"])
    (path.parent / "C.md").write_text("A different responsibility.")
    with pytest.raises(Problem, match="context changed"):
        f.app.change(rid)
    f.app.decide(rid, "revise", "Gather examples.")
    assert not f.app.inspect(rid)["workflow"]["warnings"]
    f.app.decide(rid, "accept")
    f.app.change(rid)
    assert path.read_text() == "SECRET LINE\nGather examples.\nPRIVATE LINE\n"


def test_obo_roles_and_shared_dependencies(workspace):
    f = workspace
    shutil.copytree(guidance.ROOT, f.project / "obo/agent")
    registration = asset(f.app, "How Obo manages skills")
    assert registration["classification"] == "Instruction improvement"
    assert "scanning" in registration["role"]["when"]
    assert "current_obo" not in registration["purpose"]
    item = asset(f.app, "Discovery assessment")
    source = f.app.configuration_detail(item["id"])["source"]
    draft = source.replace("{{specs/assessment.md}}", "{{invalid}}")
    check = f.app.preview_configuration(item["id"], item["sha256"], draft)["workflow"]
    assert any("Invalid include" in message for message in check["warnings"])
    assert any("Discovery assessment format" in message for message in check["warnings"])
    assert check["role"] == item["role"]
    assert not f.calls
