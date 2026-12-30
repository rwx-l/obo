"""Integrate: Obo saves supported changes itself, or offers them, and never restores them alone."""

import json

import pytest

from obo import comparison, guidance, integration, integrity, outcomes, self_improvement
from obo import discovery_harness as harness
from obo.app import now
from obo.common import Problem

from .support import CONNECTION, discussion_thread
from .test_automatic import check, restart
from .test_batches import scheduled
from .test_evolution import read
from .test_guidance_experiments import EDIT, missed_discussions
from .test_guidance_experiments import model as guidance_model
from .test_live_audit import calibrate, judge, scan
from .test_practice import model as practice_model

SETTING = {"scan_output_tokens": [harness.DEFAULTS["scan_output_tokens"], 4900]}


def supported_scan_study(f, policy):
    """A supported scan setting from a corroborated missed-feedback audit."""
    calibrate(f)
    key = scan(f)
    judge(f, "missed", 1)
    f.app.rate_execution(key, "missed")
    f.app.configure(CONNECTION, {"audit": True, "experiments": policy, "daily": 60})
    f.calls.clear()
    f.app.sender = practice_model(f)
    for _ in range(40):
        assert not scheduled(f)["paused"]
        if stored(f):
            break
    # The next cycle adopts a supported change when the operator delegated adoption.
    read(f)
    return stored(f)


def stored(f):
    """The supported study. Once adopted, Studies lists only the new configuration."""
    row = f.app.db.execute(
        "SELECT id,data FROM improvement_studies WHERE state='supported' ORDER BY id DESC"
    ).fetchone()
    return row and {"id": row["id"], **json.loads(row["data"])}


def live(f, job, verdict=None, n=1):
    """Record later requests of one operation under the active configuration."""
    examples, _ = comparison.CASES["One-off requests"]
    request, _ = comparison.example_request(f.app.config, job, examples)
    for _ in range(n):
        with outcomes.execution(f.app.db, f.app.config, now(), job, request, 1) as row:
            if verdict:
                row["verdict"] = verdict


def adoptions(f):
    return read(f)["adoptions"]["items"]


def titles(f, kind):
    return [e["title"] for e in read(f)["history"] if e["kind"] == kind]


def test_supported_setting_is_adopted_and_kept_without_probation(workspace):
    f = workspace
    item = supported_scan_study(f, "adopt")
    requests = len(f.calls)
    (adopted,) = adoptions(f)
    assert adopted["study"] == item["id"] and adopted["state"] == "adopted"
    assert adopted["changes"] == SETTING and adopted["active"] and not adopted["operator"]
    assert adopted["live"]["requests"] == 0
    # The saved configuration changed without an approval step.
    assert harness.effective(f.app.config)["scan_output_tokens"] == 4900
    assert f"Self-Improvement adopted study #{item['id']}" in titles(f, "settings")
    event = next(e for e in read(f)["history"] if e["kind"] == "settings")
    assert event["data"]["study"] == item["id"] and event["data"]["changes"] == SETTING
    # The adopted version solved the practice case, so it now guards later comparisons.
    assert read(f)["practice"]["cases"][0]["state"] == "mastered"

    live(f, "scan", "met", n=2)
    # Requests of other operations do not count.
    live(f, "assessment", "met", n=3)
    assert adoptions(f)[0]["live"]["requests"] == 2
    live(f, "scan", "missed")
    (kept,) = adoptions(f)
    assert kept["state"] == "adopted" and kept["live"]["missed"] == 1
    assert harness.effective(f.app.config)["scan_output_tokens"] == 4900
    # Adopting and reporting send nothing.
    assert len(f.calls) == requests


def test_live_problems_after_adoption_open_an_objective_instead_of_restoring(workspace):
    f = workspace
    item = supported_scan_study(f, "adopt")
    live(f, "scan", "missed", n=2)
    view = read(f)
    assert harness.effective(f.app.config)["scan_output_tokens"] == 4900
    assert view["adoptions"]["items"][0]["active"]
    assert not any(t.endswith((" · reverted", " · restored")) for t in titles(f, "rollout"))
    # Diagnose treats the misses like any other live problem.
    assert any(o["key"] == "scan-missed goals" for o in view["plan"])
    # The planner sees the change and how live requests went since, so it can test
    # the earlier value.
    (recent,) = integration.recent(f.app.db, f.app.config, "scan")
    assert recent["study"] == item["id"] and recent["changes"] == SETTING
    assert recent["live_since"]["missed"] == 2 and recent["live_since"]["requests"] == 2
    study = next(s for s in view["studies"] if s["key"] == "scan-missed goals")
    sent = []

    def planner(settings, body):
        sent.append(json.loads(body["messages"][1]["content"]))
        return {"field": None, "value": None, "hypothesis": "No testable change."}

    self_improvement.propose(f.app.config, study, planner, [], adopted=[recent])
    assert sent[0]["adopted_changes"] == [recent]
    assert sent[0]["current"]["scan_output_tokens"] == 4900


def test_comparisons_offer_the_change_and_the_operator_adopts_and_restores(workspace):
    f = workspace
    item = supported_scan_study(f, "compare")
    view = read(f)
    assert not adoptions(f) and harness.effective(f.app.config) == harness.DEFAULTS
    assert not view["adoptions"]["enabled"]
    (offer,) = view["adoptions"]["offers"]
    assert offer["study"] == item["id"]
    view = f.app.adopt_study(str(f.project), str(f.source), item["id"])
    (adopted,) = view["adoptions"]["items"]
    assert adopted["operator"] and adopted["state"] == "adopted"
    assert harness.effective(f.app.config)["scan_output_tokens"] == 4900
    assert f"You adopted study #{item['id']}" in titles(f, "settings")
    view = f.app.restore_adoption(str(f.project), str(f.source), adopted["id"])
    (restored,) = view["adoptions"]["items"]
    assert restored["state"] == "restored" and not restored["active"]
    assert harness.effective(f.app.config) == harness.DEFAULTS
    assert f"You restored the configuration before Study #{item['id']}" in titles(f, "settings")
    with pytest.raises(Problem, match="Only an adopted change"):
        f.app.restore_adoption(str(f.project), str(f.source), adopted["id"])
    # A study is adopted at most once, even after delegating.
    f.app.configure(CONNECTION, {"audit": True, "experiments": "adopt", "daily": 60})
    assert len(adoptions(f)) == 1 and harness.effective(f.app.config) == harness.DEFAULTS


def test_delegating_adopts_a_change_supported_under_this_configuration(workspace):
    f = workspace
    item = supported_scan_study(f, "compare")
    f.app.configure(CONNECTION, {"audit": True, "experiments": "adopt", "daily": 60})
    (adopted,) = adoptions(f)
    assert adopted["study"] == item["id"] and not adopted["operator"]
    assert not read(f)["adoptions"]["offers"]


def test_adopted_guidance_reaches_live_discussions_and_never_the_improver(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "adopt", "practice": False, "daily": 40})
    missed_discussions(f)
    f.app.sender = guidance_model(f)
    for _ in range(40):
        check(f)
        if read(f)["adoptions"]["items"]:
            break
    (adopted,) = adoptions(f)
    assert stored(f)["key"] == "discussion-missed goals" and adopted["study"] == stored(f)["id"]
    assert not any(s["key"] == "discussion-missed goals" for s in read(f)["studies"])
    assert adopted["edit"] == EDIT and adopted["changes"] == {}
    assert f.app.config["guidance"] == [EDIT]
    # The checkout is unchanged. The edit lives in the saved configuration.
    assert (guidance.ROOT / EDIT["file"]).read_text() == guidance.SOURCES[EDIT["file"]]
    changed = {
        name
        for name, text in harness.sources(f.app.config).items()
        if text != guidance.SOURCES[name]
    }
    assert changed == {EDIT["file"]}
    assert guidance.consumers(EDIT["file"]) == {harness.PROMPTS["discussion"]}
    for prompt in (self_improvement.PROMPT,):
        assert EDIT["new"] not in prompt

    key, refs = discussion_thread(f.app)
    sent = []
    f.app.sender = lambda _, data: sent.append(data) or {"reply": "Check the rule first."}
    chat = f.app.discussion(key, refs)
    f.app.send_discussion(chat["token"], "Should this become a rule?")
    (request,) = sent
    assert EDIT["new"] in request["messages"][0]["content"]
    assert adoptions(f)[0]["live"]["requests"] == 1
    # Restoring removes the saved edit, and live requests use the installed text again.
    f.app.restore_adoption(str(f.project), str(f.source), adopted["id"])
    assert "guidance" not in f.app.config
    assert harness.sources(f.app.config) == guidance.SOURCES


def test_later_edits_stack_and_restoring_one_removes_edits_tested_on_it():
    later = {
        "file": EDIT["file"],
        "old": "Say what to verify alongside the change.",
        "new": "Name the check to run alongside the change.",
    }
    # The later edit replaces text that exists only after the first edit.
    with pytest.raises(Problem):
        harness.check_edit("discussion", later)
    assert harness.check_edit("discussion", later, [EDIT]) == later
    cfg = {"guidance": [EDIT]}
    candidate = self_improvement.candidate_config(
        cfg, {"settings": harness.DEFAULTS, "guidance": later}
    )
    assert candidate["guidance"] == [EDIT, later]
    text = harness.sources(candidate)[EDIT["file"]]
    assert later["new"] in text and EDIT["old"] not in text
    stacked = {**candidate}
    assert integration.undo(stacked, {"changes": {}, "edit": later})["guidance"] == [EDIT]
    assert "guidance" not in integration.undo(stacked, {"changes": {}, "edit": EDIT})


def test_saved_edits_that_no_longer_apply_are_removed_on_start(workspace):
    f = workspace
    f.app.configure(CONNECTION)
    stale = {**EDIT, "old": "A passage the installed guidance does not contain."}
    cfg = {**f.app.config, "guidance": [stale]}
    with f.app.db:
        f.app.db.executemany(
            "INSERT OR REPLACE INTO settings VALUES(?,?)",
            [("active", json.dumps(cfg)), ("projects", json.dumps({cfg["project"]: cfg}))],
        )
    restart(f)
    assert "guidance" not in f.app.config
    assert "guidance" not in f.app.profiles[cfg["project"]]
    assert "Adopted guidance edits removed" in titles(f, "settings")
    restart(f)
    assert titles(f, "settings").count("Adopted guidance edits removed") == 1


def test_the_mutable_surface_is_declared_and_excludes_the_improver():
    cfg = {"project": "p", "schedule": {"experiments": "adopt"}, "connection": CONNECTION}
    larger = {**harness.DEFAULTS, "scan_batch": 18}
    assert set(integration.MUTABLE) == {"discovery", "guidance"}
    assert integration.within(cfg, {**cfg, "discovery": larger}) == []
    assert integration.within(cfg, {**cfg, "guidance": [EDIT]}) == []
    # Nothing outside Discovery settings and single-operation guidance can change.
    assert integration.within(cfg, {**cfg, "schedule": {"experiments": "off"}})
    assert integration.within(cfg, {**cfg, "connection": {**CONNECTION, "model": "x"}})
    assert integration.within(cfg, {**cfg, "discovery": {**larger, "scan_batch": 99}})
    planner = {"file": guidance.EXPERIMENT, "old": "Design", "new": "Approve"}
    assert integration.within(cfg, {**cfg, "guidance": [planner]})
    # No editable file reaches a prompt that decides what changes.
    fixed = set().union(*(integrity.closure(guidance.SOURCES, p) for p in integration.FIXED))
    assert integration.editable() and not fixed & integration.editable()
    assert integration.contracts({"guidance": [EDIT]}) == []
    broken = {**EDIT, "old": EDIT["old"], "new": EDIT["new"] + " {{specs/missing.md}}"}
    assert integration.contracts({"guidance": [broken]})


def test_a_failed_check_blocks_adoption_and_is_not_retried(workspace, monkeypatch):
    f = workspace
    item = supported_scan_study(f, "compare")
    monkeypatch.setattr(
        integration, "contracts", lambda _: ["Discovery scan · Missing required section."]
    )
    f.app.configure(CONNECTION, {"audit": True, "experiments": "adopt", "daily": 60})
    (blocked,) = adoptions(f)
    assert blocked["study"] == item["id"] and blocked["state"] == "blocked"
    assert not blocked["active"] and "Missing required section" in blocked["reason"]
    assert harness.effective(f.app.config) == harness.DEFAULTS
    monkeypatch.undo()
    read(f)
    assert len(adoptions(f)) == 1 and harness.effective(f.app.config) == harness.DEFAULTS


def test_retired_trials_and_policy_are_migrated_on_start(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "adopt", "mode": "automatic"})
    cfg = {**f.app.config, "schedule": {**f.app.config["schedule"], "experiments": "trial"}}
    stamp = now()
    with f.app.db:
        f.app.db.executemany(
            "INSERT OR REPLACE INTO settings VALUES(?,?)",
            [("active", json.dumps(cfg)), ("projects", json.dumps({cfg["project"]: cfg}))],
        )
        f.app.db.execute(
            """INSERT INTO discovery_pilots(project,source,scope,state,created,updated,data)
               VALUES(?,?,'old','trial',?,?,'{"events":[]}')""",
            (*outcomes.location(cfg), stamp, stamp),
        )
        f.app.db.execute(
            """INSERT INTO discussion_trials(study,project,source,scope,created,baseline,state,updated)
               VALUES(7,?,?,'old',?,'[]','trial',?)""",
            (*outcomes.location(cfg), stamp, stamp),
        )
    restart(f)
    # Batch trials delegated only scans. The project keeps that autonomy: offer, never adopt.
    assert f.app.config["schedule"]["experiments"] == "compare"
    assert f.app.profiles[cfg["project"]]["schedule"]["experiments"] == "compare"
    states = [r[0] for r in f.app.db.execute("SELECT state FROM discovery_pilots")]
    assert states == ["expired"]
    assert [r[0] for r in f.app.db.execute("SELECT state FROM discussion_trials")] == ["expired"]
    assert "Experiment policy changed to Compare with model" in titles(f, "settings")
    assert {"Batch trial · expired", "Discussion history · expired"} <= set(titles(f, "rollout"))
    restart(f)
    assert titles(f, "settings").count("Experiment policy changed to Compare with model") == 1


def test_experiments_show_the_adopted_change_and_restore_it(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    item = supported_scan_study(f, "adopt")
    restore = "Restore earlier configuration"
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        page.get_by_text("Model comparisons and automatic adoption").wait_for()
        page.get_by_text("Adopted · scan · 0 live requests since", exact=False).wait_for()
        page.get_by_role("heading", name=f"Study #{item['id']} · {item['title']}").wait_for()
        page.get_by_text("Scan reply tokens (API) · 6000 → 4900").wait_for()
        page.get_by_role("button", name=restore).click()
        page.get_by_text("Restored · scan").wait_for()
        assert not page.get_by_role("button", name=restore).count()
        page.get_by_role("button", name="Settings", exact=True).click()
        assert page.get_by_label("Discovery experiments").input_value() == "adopt"
        page.get_by_text("Saving also lets Obo adopt each supported setting").wait_for()
        browser.close()
    assert harness.effective(f.app.config) == harness.DEFAULTS


def test_experiments_offer_a_change_and_settings_choose_a_check_model(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page
    from .test_practice import CHECK

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    supported_scan_study(f, "compare")
    adopt = "Adopt"
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        offer = page.locator("article").filter(
            has=page.get_by_role("button", name=adopt, exact=True)
        )
        offer.get_by_text("Scan reply tokens (API) · 6000 → 4900").wait_for()
        offer.get_by_role("button", name=adopt, exact=True).click()
        page.get_by_text("Adopted · scan · by you", exact=False).wait_for()
        assert not page.get_by_role("button", name=adopt, exact=True).count()
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_text("Obo offers each supported change in Evolution").wait_for()
        save = page.get_by_role("button", name="Save and index")
        page.get_by_label("Practice check model").select_option("api")
        pw.expect(save).to_be_disabled()
        page.get_by_label("Check · Chat Completions URL").fill(CHECK["endpoint"])
        page.get_by_label("Check · Model ID").fill(CHECK["model"])
        page.get_by_text("Agreement between two models is still not", exact=False).wait_for()
        save.click()
        pw.expect(save).to_be_hidden()
        browser.close()
    assert harness.effective(f.app.config)["scan_output_tokens"] == 4900
    assert f.app.config["check"]["model"] == CHECK["model"]
    assert f.app.config["schedule"]["experiments"] == "compare"
