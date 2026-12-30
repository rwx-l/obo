import pytest

from obo import automatic, comparison, evaluation_watch, guidance
from obo import discovery_harness as harness
from obo.common import Problem, digest
from obo.desktop import Bridge

from .support import CONNECTION, conversation
from .test_automatic import check, restart
from .test_discovery_harness import proposal, synthetic


def enable(f, **options):
    def send(settings, data):
        f.calls.append(data)
        return synthetic(settings, data)

    f.app.sender = send
    f.app.configure(CONNECTION, {"evaluate": True, "daily": 100, "experiments": "off", **options})


def panel(f):
    return {r["job"]: r for r in f.app.overview()["evaluations"]["rows"]}


def test_replay_targets_changed_operations_and_keeps_history_private(workspace, monkeypatch):
    f = workspace
    app = f.app
    assert app.overview()["evaluations"] is None
    enable(f, exchanges=1)
    assert not f.calls
    for n in range(17):
        assert not check(f)["paused"]
        assert len(f.calls) == n + 1
    rows = panel(f)
    assert all(
        r["result"]["misses"] == (["memory"] if job == "discussion" else [])
        and r["result"]["metered"] == r["total"]
        for job, r in rows.items()
    )
    assert (
        not app.discoveries() and not app.scan_batch()["runs"] and not app.metrics()["benchmarks"]
    )
    check(f)
    assert len(f.calls) == comparison.count(app.config)

    app.adopt_harness(proposal(app, discussion_turns=0)["adoption"])
    assert panel(f)["discussion"]["changes"] == ["settings"]
    for _ in range(5):
        check(f)
    new = panel(f)
    changed = new.pop("discussion")
    assert changed["result"]["regressions"] == ["memory"]
    assert changed["previous"] == rows.pop("discussion")["result"]
    assert new == rows and len(f.calls) == 21

    app.adopt_harness(proposal(app, discussion_turns=1)["adoption"])
    check(f)
    assert panel(f)["discussion"]["done"] == 1
    app.adopt_harness(proposal(app, discussion_turns=0)["adoption"])
    check(f)
    assert len(f.calls) == 22 and panel(f)["discussion"] == changed

    # The local harness can use a completed comparison with model scheduling off.
    app.configure(CONNECTION, {"experiments": "off"})
    summary = app.check_improvements(str(f.project), str(f.source))
    (suggestion,) = summary["review"]["suggestions"]
    assert "memory" in suggestion["evidence"]
    assert suggestion["settings"] == harness.DEFAULTS
    assert len(f.calls) == 22 and app.schedule_scope() is None
    enable(f)

    # Simulate the next installed version with one changed shared instruction.
    updated = {**guidance.SOURCES, "instructions/assessment-rules.md": "Updated assessment rules"}
    rendered, _ = guidance.render(updated)
    versions = {job: digest(rendered[name]) for job, name in harness.PROMPTS.items()}
    monkeypatch.setattr(harness, "PROMPT_VERSIONS", versions)
    assert [k for k, r in panel(f).items() if not r["result"]] == ["scan", "assessment"]
    monkeypatch.setattr(harness, "IMPLEMENTATION", "new runner")
    assert all("runner" in r["changes"] for r in panel(f).values())


def test_resume_budget_and_changed_scope(workspace, monkeypatch):
    f = workspace
    enable(f, daily=1)
    scope = f.app.schedule_scope()
    assert check(f)["remaining"] == 0
    restart(f)
    assert check(f)["remaining"] == 0 and len(f.calls) == 1
    assert panel(f)["scan"]["done"] == 1
    enable(f, daily=10)
    assert "error" in Bridge(f.app, None).invoke("check_discovery", [scope])
    check(f)
    assert panel(f)["scan"]["done"] == 2
    f.app.configure({**CONNECTION, "model": "different"}, {"evaluate": True})
    assert panel(f)["scan"]["done"] == 0
    enable(f)
    assert panel(f)["scan"]["done"] == 2
    with monkeypatch.context() as m:
        m.setattr(comparison, "SUITE", "new cases")
        assert panel(f)["scan"]["done"] == 0
    for _ in range(3):
        check(f)
    assert panel(f)["scan"]["result"]["requests"] == len(f.calls) == 5
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM evaluation_watch").fetchall()
    assert check(f)["paused"] and len(f.calls) == 5


def test_error_and_stop_pause_without_publishing_partial_results(workspace):
    f = workspace
    enable(f)
    send = f.app.sender
    f.app.sender = lambda *_: {"invalid": True}
    assert "evaluation paused" in check(f)["paused"]
    assert check(f)["remaining"] == 99
    assert not panel(f)["scan"]["done"]

    def stop(settings, data):
        f.app.stop_scan.set()
        return send(settings, data)

    f.app.sender = stop
    assert check(f, resume=True)["paused"]
    assert check(f)["remaining"] == 98
    assert panel(f)["scan"]["done"] == 1
    f.app.sender = send
    check(f, resume=True)
    assert panel(f)["scan"]["done"] == 2 and not panel(f)["scan"]["result"]
    assert not f.app.active_scan and not f.app.automatic_total


def test_automatic_discovery_has_priority_and_requires_separate_consent(workspace):
    f = workspace
    for invalid, connection in ((1, CONNECTION), (True, {})):
        with pytest.raises(Problem):
            automatic.validate({"evaluate": invalid}, connection)
    f.app.configure(CONNECTION, {"mode": "automatic", "exchanges": 1})

    def empty(_, data):
        f.calls.append(data)
        return {"patterns": []}

    f.app.sender = empty
    check(f)
    check(f)
    assert len(f.calls) == 1 and f.app.overview()["evaluations"] is None
    assert list(evaluation_watch.queue(f.app.db, f.app.config)) == []
    conversation(f, "more")
    f.app.configure(CONNECTION, {"mode": "automatic", "exchanges": 1, "evaluate": True})
    check(f)
    assert not panel(f)["scan"]["done"] and len(f.calls) == 2
    assert not f.app.scan_batch()["pending"]
    check(f)
    assert panel(f)["scan"]["done"] == 1 and len(f.calls) == 3


def test_local_monitor_detects_edits_without_replacing_open_library(workspace):
    f = workspace
    app = f.app
    args = (str(f.project), str(f.source))
    app.agent_configuration()
    before = app.configuration
    snapshot = app.check_integrity(*args)
    assert not snapshot["counts"].get("Confirmed")
    assert app.check_integrity(*args) is snapshot
    path = f.project / "AGENTS.md"
    path.write_text("Always run tests. Never run tests.")
    conflict = app.check_integrity(*args)
    assert conflict["counts"]["Suspected"] >= 1
    path.write_text("")
    assert app.check_integrity(*args)["counts"]["Confirmed"] >= 1
    path.unlink()
    assert app.check_integrity(*args)["version"] == snapshot["version"]
    assert before is app.configuration and not f.calls
    with pytest.raises(Problem, match="Refresh"):
        app.check_integrity("other", args[1])


def test_evaluation_opt_in_and_report_window(workspace):
    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    app = f.app
    app.configure(CONNECTION, {"experiments": "off"})
    (f.project / "AGENTS.md").write_text("")

    def send(settings, data):
        f.calls.append(data)
        return synthetic(settings, data)

    app.sender = send
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(app, None).invoke)

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("Evolution")
        click("Experiments")
        page.get_by_text("1 confirmed", exact=False).first.wait_for()
        click("Settings")
        option = page.get_by_label("Also run model benchmarks for Discovery changes")
        assert not option.is_checked() and not f.calls
        option.check()
        page.get_by_label("Automatic requests per day").fill("1")
        click("Save and index")
        page.get_by_text("16 requests left", exact=False).first.click()
        page.get_by_text("Scan · 1/5 requests", exact=False).first.wait_for()
        assert len(f.calls) == 1 and app.config["schedule"]["mode"] == "manual"
        click("Settings")
        option.uncheck()
        click("Save and index")
        page.get_by_text("Discovery evaluations ·", exact=False).wait_for(state="detached")
        click("Open integrity report")
        page.get_by_role("heading", name="Asset integrity").wait_for()
        assert not app.schedule_scope()
        browser.close()
