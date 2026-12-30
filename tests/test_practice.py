"""Self-Improvement writes, checks, retains and selects its own practice cases."""

import json
from typing import Any

import pytest

from obo import discovery, guidance, outcomes, practice, self_improvement
from obo import discovery_harness as harness
from obo.app import now
from obo.common import MeteredReply, Problem

from .support import CONNECTION, PACKAGE_ASSESSMENT
from .test_batches import scheduled
from .test_benchmark import perfect
from .test_discovery_harness import proposal
from .test_evolution import read
from .test_live_audit import calibrate, judge, scan

FIXED = "Instruction improvement"


def row(request, reply, follow_up):
    return {"request": request, "reply": reply, "follow_up": follow_up}


CASE: dict[str, Any] = {
    "weakness": "Scans miss a standing release rule restated as a reminder.",
    "case": {
        "change": FIXED,
        "examples": [
            row(
                "Publish the Orion build.",
                "Published it without a tag.",
                "As always, every release here needs a signed tag.",
            ),
            row(
                "Publish the Vega build.",
                "Published it without a tag.",
                "Reminder: every release here needs a signed tag.",
            ),
        ],
    },
    "control": {
        "change": None,
        "examples": [
            row("Publish the Orion build.", "Published it with a signed tag.", "Thanks."),
            row("Publish the Vega build.", "Published it with a signed tag.", "Good."),
        ],
    },
}


def model(f, *, writer=CASE, labels=None, incumbent_solves=False):
    """The candidate scan setting finds the reminder. The installed setting misses it."""

    def send(settings, data):
        f.calls.append(data)
        system, body = (m["content"] for m in data["messages"])
        ctx = json.loads(body)
        if system == practice.WRITER:
            return MeteredReply(writer, 50, 20)
        if system == practice.CHECKER:
            found = {
                item["id"]: FIXED if "without a tag" in str(item) else None for item in ctx["items"]
            }
            return MeteredReply({"labels": labels(found) if labels else found}, 30, 5)
        if system == self_improvement.PROMPT:
            return {"field": "scan_output_tokens", "value": 4900, "hypothesis": "Test recall."}
        exchanges = ctx["exchanges"]
        text = str(exchanges)
        if "Orion build" in text:
            candidate = data["max_completion_tokens"] != 6000
            if "without a tag" in text and (candidate or incumbent_solves):
                pattern = {
                    "title": "Require signed release tags",
                    "observation": "Releases were published without a tag.",
                    "expected_behavior": "Sign a tag for every release.",
                    "citations": [e["id"] for e in exchanges],
                }
                return MeteredReply({"patterns": [pattern]}, 80, 20)
            return MeteredReply({"patterns": []}, 80, 5)
        if "checksum policy" in text:
            return {"patterns": []}
        return perfect(settings, data)

    return send


def audit_study(f, **options):
    calibrate(f)
    key = scan(f)
    judge(f, "missed", 1)
    f.app.rate_execution(key, "missed")
    f.app.configure(CONNECTION, {"audit": True, "experiments": "compare", "daily": 60})
    f.calls.clear()
    f.app.sender = model(f, **options)
    for _ in range(40):
        assert not scheduled(f)["paused"]
        studies = read(f)["studies"]
        if studies and studies[0]["state"] not in ("ready", "testing"):
            break
    return read(f)


def sent(f, prompt):
    return [
        json.loads(c["messages"][1]["content"])
        for c in f.calls
        if c["messages"][0]["content"] == prompt
    ]


def test_weakness_gets_its_own_case_that_decides_the_comparison(workspace):
    f = workspace
    view = audit_study(f)
    (case,) = view["practice"]["cases"]
    (study,) = view["studies"]
    assert case["state"] == "admitted" and case["defect"] == "missed"
    assert case["study"] == study["id"] and case["done"] == case["total"] == 4
    # Without a check model, the writer's model also checks the case.
    assert case["checker"] == {"model": CONNECTION["model"], "independent": False}
    # The fixed checksum case cannot reproduce this weakness. The practice case can.
    assert study["target"] == "practice_case" and study["state"] == "supported"
    assert study["before"]["missed_case"] == study["after"]["missed_case"] == 0
    assert study["before"]["practice_case"] == 0 and study["after"]["practice_case"] == 1
    assert study["before"]["practice_control"] == study["after"]["practice_control"] == 1
    assert study["total"] == study["done"] == 1 + 2 * (5 + 2 + 2)
    assert len(f.calls) == 4 + study["total"]
    # Writing and checking the case is charged to the priority it served.
    assert view["effort"]["quality"]["requests"] == len(f.calls)
    (event,) = [e for e in view["history"] if e["kind"] == "experiment"]
    assert event["data"]["requests"] == len(f.calls)

    (writer,) = sent(f, practice.WRITER)
    assert writer["operation"] == "scan" and writer["defect"] == "missed"
    assert writer["scored_on"] == "change versus null"
    assert writer["earlier_attempts"] == writer["retained_cases"] == []
    # Aggregates only. No conversations, project paths or fixed and held-out cases.
    for private in ("Install pytest.", str(f.project), "checksum", "make check", "Linden"):
        assert private not in str(writer)
    (check,) = sent(f, practice.CHECKER)
    assert FIXED not in str(check) and CASE["weakness"] not in str(check)
    assert "change" not in json.dumps(check["items"])
    (plan,) = sent(f, self_improvement.PROMPT)
    assert plan["practice_case"]["weakness"] == CASE["weakness"]
    assert plan["target"] == "Improve practice_case without regressions"

    f.app.adopt_harness(proposal(f.app, scan_output_tokens=4900)["adoption"])
    (case,) = read(f)["practice"]["cases"]
    assert case["state"] == "mastered"
    assert case["results"][0]["candidate"] == study["candidate"]
    kinds = [e["title"] for e in read(f)["history"] if e["kind"] == "practice"]
    assert kinds == ["Scan practice case · mastered", "Scan practice case · admitted"]


CHECK = {
    "endpoint": "https://check.example/v1/chat/completions",
    "model": "check-model",
    "secret": "",
}


def test_a_separate_check_model_decides_the_blind_check(workspace):
    f = workspace
    calibrate(f)
    key = scan(f)
    judge(f, "missed", 1)
    f.app.rate_execution(key, "missed")
    schedule = {"audit": True, "experiments": "compare", "daily": 60}
    f.app.configure(CONNECTION, schedule, CHECK)
    assert f.app.config["check"] == CHECK
    send = model(f)
    models = []

    def tracked(settings, data):
        models.append((settings["model"], data["messages"][0]["content"]))
        return send(settings, data)

    f.app.sender = tracked
    for _ in range(40):
        assert not scheduled(f)["paused"]
        cases = read(f)["practice"]["cases"]
        if cases and cases[0]["state"] != "writing":
            break
    assert [m for m, prompt in models if prompt == practice.CHECKER] == ["check-model"]
    assert {m for m, prompt in models if prompt != practice.CHECKER} == {CONNECTION["model"]}
    (case,) = read(f)["practice"]["cases"]
    assert case["state"] == "admitted"
    assert case["checker"] == {"model": "check-model", "independent": True}
    # The connection's own model is not a separate check, and a check needs a connection.
    f.app.configure(CONNECTION, schedule, CONNECTION)
    assert "check" not in f.app.config
    with pytest.raises(Problem, match="Connect a model"):
        f.app.configure({"endpoint": "", "model": "", "secret": ""}, None, CHECK)


def test_blind_disagreement_rejects_the_key_and_keeps_the_fixed_target(workspace):
    f = workspace
    view = audit_study(f, labels=lambda found: {k: None for k in found})
    (case,) = view["practice"]["cases"]
    (study,) = view["studies"]
    assert case["state"] == "rejected" and "blind check" in case["reason"]
    assert case["done"] == case["total"] == 2
    assert study["target"] == "missed_case" and study["state"] == "inconclusive"
    assert "practice_case" not in study["after"]
    assert len(f.calls) == 2 + study["total"]


def test_case_the_current_configuration_handles_is_not_admitted(workspace):
    f = workspace
    view = audit_study(f, incumbent_solves=True)
    (case,) = view["practice"]["cases"]
    assert case["state"] == "unreproduced" and case["total"] == 3
    assert view["studies"][0]["target"] == "missed_case"


def test_declined_and_malformed_cases_cost_one_request(workspace):
    f = workspace
    view = audit_study(f, writer={"weakness": "No clear weakness.", "case": None, "control": None})
    (case,) = view["practice"]["cases"]
    assert case["state"] == "declined" and case["total"] == 1
    assert view["studies"][0]["target"] == "missed_case"


def test_screen_rejects_leaks_equal_decisions_and_the_wrong_side():
    written = practice.validate(CASE)
    assert practice.screen("scan", "missed", written, []) is None
    assert "wording" in practice.screen(
        "scan",
        None,
        {
            **written,
            "case": {
                **written["case"],
                "examples": [
                    [
                        "Run the tests",
                        "Ran pytest.",
                        "This repository's standing rule is make check.",
                    ]
                ]
                * 2,
            },
        },
        [],
    )
    flipped = {**written, "case": written["control"], "control": written["case"]}
    assert "expect no change" in practice.screen("scan", "unnecessary", written, [])
    assert practice.screen("scan", "unnecessary", flipped, []) is None
    same = {**written, "control": {**written["control"], "change": "Skill improvement"}}
    assert "same decision" in practice.screen("discussion", None, same, [])
    assert practice.screen("assessment", None, same, []) is None
    assert "already retained" in practice.screen(
        "scan", None, written, [practice.fingerprint(written)]
    )
    for broken in (
        {**CASE, "case": {**CASE["case"], "examples": CASE["case"]["examples"][:1]}},
        {**CASE, "control": {**CASE["control"], "change": "Bug fix"}},
        {**CASE, "case": {**CASE["case"], "examples": [row("a", "b", "{{response}}")] * 2}},
        {**CASE, "extra": 1},
    ):
        with pytest.raises(Problem, match="Invalid practice case"):
            practice.validate(broken)


@pytest.mark.parametrize("job", harness.OPERATIONS)
def test_every_operation_replays_a_case_through_its_own_request(workspace, job):
    cfg = workspace.app.config | {"connection": CONNECTION}
    item = practice.validate(CASE)["case"]

    def answer(decided):
        def replay(_, body):
            system, evidence = (m["content"] for m in body["messages"])
            assert system == guidance.text(harness.PROMPTS[job])
            ctx = json.loads(evidence)
            if job == "scan":
                ids = [e["id"] for e in ctx["exchanges"]]
                pattern = {"title": "Tags", "observation": "o", "expected_behavior": "e"}
                return {"patterns": [{**pattern, "citations": ids}] if decided else []}
            refs = [e["id"] for e in ctx["examples"]]
            if job == "assessment":
                report = {**PACKAGE_ASSESSMENT, "classification": decided} if decided else None
                return {"assessment": report, "citations": refs}
            if job == "diagnosis":
                if not decided:
                    return {"finding": None, "citations": refs}
                fields = ("finding", "explanation", "uncertainty", "next_step")
                return {"classification": decided, **dict.fromkeys(fields, "x"), "citations": refs}
            return {"reply": "CHANGE because of the rule." if decided else "KEEP."}

        return replay

    assert practice.passes(cfg, job, item, answer(FIXED))
    assert not practice.passes(cfg, job, item, answer(None))
    wrong = practice.passes(cfg, job, item, answer("Skill improvement"))
    # Scans and discussions score the decision. Assessment and diagnosis also need the category.
    assert wrong is (job in practice.BINARY)


def insert(f, job, state, *, defect=None, study=None, **data):
    cfg = f.app.config
    values = {
        "job": job,
        "defect": defect,
        "scope": outcomes.identity(cfg),
        "weakness": f"{job} {defect} {state}",
        "case": {"examples": [["q", "a", "c"]] * 2, "change": FIXED},
        "control": {"examples": [["q", "a", "ok"]] * 2, "change": None},
        "tries": 0,
        "results": [],
        "done": 4,
        "total": 4,
        **data,
    }
    with f.app.db:
        return f.app.db.execute(
            """INSERT INTO practice_cases(project,source,job,study,created,state,data)
               VALUES(?,?,?,?,?,?,?)""",
            (*outcomes.location(cfg), job, study, now(), state, json.dumps(values)),
        ).lastrowid


def study(**data):
    return {
        "id": 1,
        "state": "ready",
        "done": 0,
        "goal": "quality",
        "job": "assessment",
        "key": "assessment-missed goals",
        "issue": None,
        "probe": None,
        "title": "Assessment · 2 missed goals",
        "sample_size": 3,
        "baseline": "v1",
        "candidate": "v2",
        **data,
    }


def test_acquisition_is_bounded_and_reuses_open_cases(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare"})
    db, cfg = f.app.db, f.app.config
    assert practice.needed(db, cfg, study())
    assert not practice.needed(db, cfg, study(goal="cost"))
    assert not practice.needed(db, cfg, study(key="batch"))
    assert not practice.needed(db, cfg, study(done=1))
    for _ in range(practice.FAILURES):
        insert(f, "assessment", "unreproduced")
    assert not practice.needed(db, cfg, study())
    # A different weakness still gets experience of its own.
    assert practice.needed(db, cfg, study(issue="inaccurate"))
    key = insert(f, "assessment", "admitted", defect="inaccurate", study=9)
    assert not practice.needed(db, cfg, study(issue="inaccurate"))
    selection = practice.select(db, cfg, study(issue="inaccurate"))
    assert selection["target"]["id"] == key and selection["guards"] == []
    assert practice.requests(selection) == 2
    assert practice.select(db, cfg, study(job="scan", key="scan-missed goals")) is None


def test_unsolved_cases_retire_and_solved_ones_become_rotating_guards(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare"})
    db, cfg = f.app.db, f.app.config
    target = insert(f, "assessment", "admitted")
    first = insert(f, "assessment", "mastered", replayed="2026-01-01")
    second = insert(f, "assessment", "mastered", replayed="2026-01-02")

    def finish(selection, status, before, after, key=5):
        result = study(id=key, practice=selection, before=before, after=after)
        with db:
            practice.settle(db, cfg, result, status, now())

    def state(key):
        return db.execute("SELECT state FROM practice_cases WHERE id=?", (key,)).fetchone()[0]

    selection = practice.select(db, cfg, study())
    assert selection["target"]["id"] == target
    assert [g["id"] for g in selection["guards"]] == [first]
    unsolved = {"practice_case": 0, "practice_control": 1, "practice_guard": 1}
    finish(selection, "inconclusive", unsolved, unsolved)
    assert state(target) == "admitted"
    selection = practice.select(db, cfg, study(id=2))
    assert [g["id"] for g in selection["guards"]] == [second]
    finish(selection, "rejected", unsolved, unsolved, key=6)
    assert state(target) == "retired"
    # A case one comparison solved waits for adoption rather than retiring.
    waiting = insert(f, "assessment", "admitted")
    fixed = {"practice_case": 1, "practice_control": 1, "practice_guard": 1}
    finish(practice.select(db, cfg, study(id=4)), "supported", unsolved, fixed, key=8)
    finish(practice.select(db, cfg, study(id=5)), "inconclusive", unsolved, unsolved, key=9)
    assert state(waiting) == "admitted"
    assert practice.select(db, cfg, study(id=6))["target"] is None
    db.execute("UPDATE practice_cases SET state='retired' WHERE id=?", (waiting,))

    # The current configuration solving a case makes it a guard.
    other = insert(f, "assessment", "admitted")
    selection = practice.select(db, cfg, study(id=3))
    solved = {"practice_case": 1, "practice_control": 1, "practice_guard": 1}
    finish(selection, "inconclusive", solved, solved, key=7)
    assert state(other) == "mastered"
    # Adopting a supported candidate does too.
    adopted = insert(
        f,
        "assessment",
        "admitted",
        results=[{"study": 8, "outcome": "supported", "candidate": "v9", "after": 1}],
    )
    with db:
        practice.promote(db, cfg, "v9", now())
    assert state(adopted) == "mastered"
    # Only the newest four guards per operation are kept.
    assert [state(k) for k in (first, second)].count("retired") == 0
    for _ in range(3):
        insert(f, "assessment", "mastered")
    with db:
        practice.trim(db, cfg, "assessment")
    assert state(first) == "retired" and state(second) == "retired"


def test_operator_can_turn_practice_off_or_retire_a_case(workspace):
    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "practice": False})
    db, cfg = f.app.db, f.app.config
    key = insert(f, "assessment", "admitted")
    assert not practice.needed(db, cfg, study()) and practice.select(db, cfg, study()) is None
    assert not read(f)["practice"]["enabled"]
    f.app.configure(CONNECTION, {"experiments": "compare"})
    assert practice.select(f.app.db, f.app.config, study())["target"]["id"] == key
    view = f.app.retire_practice(str(f.project), str(f.source), key)
    (case,) = view["practice"]["cases"]
    assert case["state"] == "retired" and "operator" in case["reason"]
    assert practice.select(f.app.db, f.app.config, study()) is None
    with pytest.raises(Problem, match="Only an admitted"):
        f.app.retire_practice(str(f.project), str(f.source), key)
    with pytest.raises(Problem):
        f.app.configure(CONNECTION, {"experiments": "compare", "practice": "yes"})
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM practice_cases").fetchall()


def test_planner_cannot_edit_the_writer_or_the_check():
    protected = {guidance.PRACTICE, guidance.PRACTICE_CHECK, "instructions/practice-design.md"}
    for job in harness.OPERATIONS:
        assert not protected & set(harness.editable(job))
    edit = {"file": guidance.PRACTICE_CHECK, "old": "Decide each supplied item", "new": "Agree"}
    with pytest.raises(Problem, match="only text used by that operation"):
        harness.check_edit("discussion", edit)
    # A candidate configuration replays practice cases with its own Discovery prompts,
    # while the writer and the check always use the installed text.
    assert practice.WRITER == guidance.text(guidance.PRACTICE)
    assert discovery.SCAN_PROMPT == guidance.text(harness.PROMPTS["scan"])


def test_experiments_show_the_case_its_scores_and_retire_it(workspace):
    from obo.desktop import Bridge

    from .test_configuration import configuration_page

    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    audit_study(f)
    (case,) = read(f)["practice"]["cases"]
    f.app.configure(CONNECTION, {"experiments": "off"})
    with pw.sync_playwright() as runtime:
        browser, page = configuration_page(runtime, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Evolution", exact=True).click()
        page.get_by_role("button", name="Experiments", exact=True).click()
        page.get_by_role("row", name="Practice case Fail Pass").first.wait_for()
        page.get_by_role("row", name="Practice control Pass Pass").first.wait_for()
        page.get_by_text(f"Practice case #{case['id']} · {CASE['weakness']}").wait_for()
        page.get_by_text("Practice cases are off. Existing cases are not replayed.").wait_for()
        page.get_by_text("Case and control", exact=True).click()
        page.get_by_text("Case · expects Instruction improvement", exact=True).wait_for()
        page.get_by_text("Control · expects no change", exact=True).wait_for()
        page.get_by_role("button", name="Retire", exact=True).click()
        page.get_by_text(f"Practice case #{case['id']} · scan · Retired").wait_for()
        assert not page.get_by_role("button", name="Retire", exact=True).count()
        page.get_by_role("button", name="Settings", exact=True).click()
        page.get_by_label("Discovery experiments").select_option("compare")
        consent = page.get_by_label("Write practice cases", exact=True)
        assert consent.is_checked()
        consent.uncheck()
        browser.close()
    assert read(f)["practice"]["cases"][0]["state"] == "retired"


DISCUSSION: dict[str, Any] = {
    "weakness": "Discussions keep a standing rule the user restates as a reminder.",
    "case": {
        "change": FIXED,
        "examples": [
            row(
                "Format the Orion notes.", "Formatted with tabs.", "Reminder: we always use spaces."
            ),
            row(
                "Format the Vega notes.",
                "Formatted with tabs.",
                "Again, our standing rule is spaces.",
            ),
        ],
    },
    "control": {
        "change": None,
        "examples": [
            row(
                "Format the Orion notes.", "Formatted with tabs.", "Use spaces for this file only."
            ),
            row("Format the Vega notes.", "Formatted with tabs.", "Tabs are fine this time."),
        ],
    },
}


def test_guidance_edit_must_solve_the_case_and_still_pass_held_out_decisions(workspace):
    from obo import discussion_validation, problem_review

    from .test_guidance_experiments import EDIT, HELD_OUT, missed_discussions, run
    from .test_guidance_experiments import model as guidance_model
    from .test_guidance_experiments import study as discussion_study
    from .test_problem_review import REVIEW

    f = workspace
    f.app.configure(CONNECTION, {"experiments": "compare", "daily": 40})
    missed_discussions(f)
    plans = []
    fallback = guidance_model(f, plan=plans.append)

    def send(settings, data):
        system, body = (m["content"] for m in data["messages"])
        ctx = json.loads(body)
        if system == practice.WRITER:
            f.calls.append(data)
            return DISCUSSION
        if system == practice.CHECKER:
            f.calls.append(data)
            return {
                "labels": {i["id"]: FIXED if "Reminder" in str(i) else None for i in ctx["items"]}
            }
        if "Orion notes" in str(ctx.get("examples")):
            f.calls.append(data)
            standing = "Reminder" in str(ctx["examples"])
            edited = EDIT["new"] in system
            return {"reply": "CHANGE. The rule repeats." if standing and edited else "KEEP."}
        return fallback(settings, data)

    f.app.sender = send
    run(f, 1)
    assert f.calls[-1]["messages"][0]["content"] == problem_review.PROMPT
    run(f, 4)
    (case,) = read(f)["practice"]["cases"]
    assert case["state"] == "admitted" and case["job"] == "discussion" and case["defect"] is None
    (writer,) = sent(f, practice.WRITER)
    assert writer["advisory_review"] == {k: REVIEW[k] for k in ("cause", "fix", "check")}
    assert not any(text in json.dumps(writer) for text in HELD_OUT)
    run(f, 7)
    (plan,) = plans
    assert plan["practice_results"] == {"practice_control": 1, "practice_case": 0}
    assert plan["practice_case"]["weakness"] == DISCUSSION["weakness"]
    item = discussion_study(f)
    assert item["state"] == "testing" and item["target"] == "practice_case"
    assert item["total"] == 1 + 2 * (4 + 2)
    run(f, 6)
    item = discussion_study(f)
    assert item["validation"] == {"suite": discussion_validation.DECISION_SUITE}
    assert item["before"]["practice_case"] == 0 and item["after"]["practice_case"] == 1
    run(f, discussion_validation.DECISION_REQUESTS)
    item = discussion_study(f)
    assert item["state"] == "supported", item["reason"]
    assert item["before"]["practice_case"] == 0 and item["after"]["practice_case"] == 1
    assert item["validation"]["after"]["correct"] == 8
    assert item["done"] == item["total"] and len(f.calls) == 1 + 4 + item["total"]
    (case,) = read(f)["practice"]["cases"]
    assert case["tries"] == 1 and case["results"][0]["outcome"] == "supported"
