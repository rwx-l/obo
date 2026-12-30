import json

import pytest

from obo import guidance
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, PACKAGE_ASSESSMENT, package_pattern


def confirm(f, mode="resolve", daily=5):
    f.app.sender = lambda _, data: package_pattern(
        data, {**PACKAGE_ASSESSMENT, "classification": "Harness improvement"}
    )
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    (card,) = f.app.discoveries()
    step = "Use uv to install pytest in the package runner."
    f.app.confirm_discovery(card["id"], card["version"], step)
    f.app.configure(CONNECTION, {"mode": "automatic", "review": mode, "daily": daily})
    return card["id"]


def tick(f):
    result = Bridge(f.app, None).invoke("check_discovery", [f.app.schedule_scope()])
    return result["value"]["schedule_status"]


def response(f, decision="edit"):
    def send(_, data):
        context = json.loads(data["messages"][1]["content"])
        f.calls.append(context)
        result = {
            "decision": decision,
            "reason": "The installer is defined by the package runner.",
            "instruction": "uv add pytest" if decision == "no_change" else "pip install pytest",
            "uncertainty": "No runtime test.",
            "citations": [t["id"] for t in context["evidence"]],
            "task": "Run the installer.",
            "expected": "The runner uses uv.",
            "preserve": "Keep existing dependencies.",
            "satisfied_by": "uv add pytest" if decision == "no_change" else "",
        }
        if decision == "edit":
            result.update(old="pip install pytest", replacement="uv add pytest")
        return result

    return send


def test_confirmed_issue_finds_excerpt_and_proposes_once_without_writing(workspace):
    f = workspace
    path = f.project / "runner.py"
    before = "# unrelated padding\n" * 5000 + "install('pip install pytest')\n"
    path.write_text(before)
    f.git("add", "runner.py")
    key = confirm(f)
    f.app.sender = response(f)
    assert tick(f)["remaining"] == 4
    assert tick(f)["remaining"] == 4
    (sent,) = f.calls
    assert "pip install pytest" in sent["file"] and len(sent["file"]) < len(before)
    assert sent[guidance.STEP_FIELD] == f.app.discoveries()[0]["action"]
    (entry,) = f.app.reviews(key)
    assert entry["status"] == "proposed"
    assert f.app.discovery(key)["automatic_review"]["review"] == entry["id"]
    assert path.read_text() == before
    f.app.decide(entry["id"], "accept")
    assert path.read_text() == before
    f.app.change(entry["id"])
    assert path.read_text() == before.replace("pip install pytest", "uv add pytest")


def test_model_can_resolve_without_a_test_and_reopen_on_drift(workspace):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("install('uv add pytest')\n")
    f.git("add", "runner.py")
    key = confirm(f)
    f.app.sender = response(f, "no_change")
    assert tick(f)["remaining"] == 4
    (card,) = f.app.discoveries()
    assert card["bucket"] == "resolved"
    assert card["fix"]["outcome"] == "judged"
    assert card["fix"]["quote"] == "uv add pytest"
    assert card["fix"]["model"] == "test"
    assert "tested" not in card["fix"]
    assert "model" in card["reason"].lower()
    assert tick(f)["remaining"] == 4
    path.write_text("install('pip install pytest')\n")
    (again,) = f.app.discoveries()
    assert again["bucket"] == "verify"
    assert again["previous_action"].startswith("Use uv")
    assert tick(f)["remaining"] == 4
    assert f.app.discovery(key)["fixes"][0]["missing"]


def test_applied_proposal_gets_a_fresh_model_check(workspace):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("install('pip install pytest')\n")
    f.git("add", "runner.py")
    key = confirm(f)
    f.app.sender = response(f)
    tick(f)
    (entry,) = f.app.reviews(key)
    f.app.decide(entry["id"], "accept")
    f.app.change(entry["id"])
    assert f.app.discoveries()[0]["bucket"] == "followup"
    f.app.sender = response(f, "no_change")
    assert tick(f)["remaining"] == 3
    assert "uv add pytest" in f.calls[-1]["file"]
    (card,) = f.app.discoveries()
    assert card["bucket"] == "resolved"
    f.app.resolve_discovery(key, card["version"], False)
    assert tick(f)["remaining"] == 3
    assert f.app.discoveries()[0]["bucket"] == "verify"
    f.app.change(entry["id"], undo=True)
    assert path.read_text() == "install('pip install pytest')\n"


def test_proposal_is_blocked_after_changing_the_confirmed_step(workspace):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("pip install pytest")
    f.git("add", "runner.py")
    key = confirm(f)
    f.app.sender = response(f)
    tick(f)
    (entry,) = f.app.reviews(key)
    (card,) = f.app.discoveries()
    f.app.confirm_discovery(key, card["version"], "Only check the package version.", card["action"])
    with pytest.raises(Problem, match="changed"):
        f.app.decide(entry["id"], "accept")
    assert f.app.discovery(key)["automatic_review"] is None
    assert path.read_text() == "pip install pytest"


def test_project_settings_to_approval_and_model_archive(workspace):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    path = f.project / "runner.py"
    path.write_text("pip install pytest")
    f.git("add", "runner.py")
    confirm(f, "off")
    f.app.sender = response(f)
    bridge = Bridge(f.app, None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4500)
        page.clock.install()
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                      dispatchEvent(new Event('pywebviewready'))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        page.locator("button.finding").filter(has_text="Review change").first.click()
        click("Set up automatic review")
        mode = page.get_by_label("Confirmed improvements", exact=True)
        assert mode.input_value() == "off" and not f.calls
        mode.select_option("resolve")
        click("Save and index")
        click("Review proposal")
        assert path.read_text() == "pip install pytest"
        click("Accept")
        click("Apply")
        assert path.read_text() == "uv add pytest"
        click("Close")
        f.app.sender = response(f, "no_change")
        page.clock.fast_forward(61000)
        click("Back to Direction")
        page.locator("button.finding").filter(has_text="Model judgment").first.click()
        page.get_by_text("uv add pytest", exact=True).first.wait_for()
        click("Reopen")
        page.get_by_role("button", name="Still an issue", exact=True).wait_for()
        browser.close()


@pytest.mark.parametrize(
    ("mode", "decision", "quote"),
    [
        ("propose", "no_change", "uv add pytest"),
        ("resolve", "needs_context", ""),
        ("resolve", "no_change", ""),
    ],
)
def test_inconclusive_or_unapproved_judgment_stays_open(workspace, mode, decision, quote):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("uv add pytest")
    f.git("add", "runner.py")
    key = confirm(f, mode)
    reply = response(f, decision)
    f.app.sender = lambda *args: {**reply(*args), "satisfied_by": quote}
    assert tick(f)["remaining"] == 4
    assert tick(f)["remaining"] == 4
    assert f.app.discoveries()[0]["bucket"] == "inbox"
    assert not f.app.discovery(key)["fixes"]
    assert f.app.reviews(key)[0]["status"] == decision


@pytest.mark.parametrize("problem", ["citations", "quote", "changed", "dismissed"])
def test_bad_or_obsolete_model_replies_never_close_a_discovery(workspace, problem):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("uv add pytest")
    f.git("add", "runner.py")
    key = confirm(f)

    def send(*args):
        result = response(f, "no_change")(*args)
        if problem == "citations":
            result["citations"] = []
        if problem == "quote":
            result["satisfied_by"] = "invented passage"
        if problem == "changed":
            path.write_text("pip install pytest")
        if problem == "dismissed":
            f.app.dismiss_discovery(key, True)
        return result

    f.app.sender = send
    assert tick(f)["paused"]
    assert not f.app.reviews(key)
    assert f.app.discoveries()[0]["bucket"] != "resolved"
    assert tick(f)["paused"] and len(f.calls) == 1


def test_only_eligible_sources_and_explicit_opt_in_use_budget(workspace):
    f = workspace
    (f.project / "runner.py").write_text("pip install pytest")
    (f.project / "secrets.py").write_text("pip install pytest")
    (f.project / "link.py").symlink_to(f.project / "runner.py")
    f.git("add", "secrets.py", "link.py")
    key = confirm(f, "off")
    f.app.sender = response(f)
    assert tick(f)["remaining"] == 5 and not f.calls
    f.app.configure(CONNECTION, {"mode": "automatic", "review": "propose", "daily": 1})
    assert tick(f)["remaining"] == 1 and not f.calls
    assert "No unique" in f.app.discovery(key)["automatic_review"]["reason"]
    f.git("add", "runner.py")
    assert tick(f)["remaining"] == 0 and len(f.calls) == 1
    (f.project / "runner.py").write_text("changed: pip install pytest")
    assert tick(f)["remaining"] == 0 and len(f.calls) == 1
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM automatic_reviews").fetchall()


def test_detaching_a_candidate_prevents_automatic_reattachment(workspace):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("pip install pytest")
    f.git("add", "runner.py")
    key = confirm(f)
    f.app.sender = response(f)
    tick(f)
    detail = f.app.discovery(key)
    f.app.detach_file(key, detail["files"][0]["id"])
    path.write_text("pip install pytest\n")
    assert tick(f)["remaining"] == 4
    assert not f.app.discovery(key)["files"]
    f.app.attach_file(key, detail["version"], path)
    assert tick(f)["remaining"] == 3


def test_stop_after_a_review_pauses_future_requests(workspace):
    f = workspace
    path = f.project / "runner.py"
    path.write_text("pip install pytest")
    f.git("add", "runner.py")
    confirm(f)

    def send(*args):
        f.app.stop_scan.set()
        return response(f)(*args)

    f.app.sender = send
    assert tick(f)["paused"]
    path.write_text("pip install pytest\n")
    assert tick(f)["remaining"] == 4 and len(f.calls) == 1
