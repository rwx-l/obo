import json

import pytest

from obo import benchmark, discovery
from obo.common import MeteredReply, Problem
from obo.desktop import Bridge

from .support import PACKAGE_ASSESSMENT, Fixture, conversation, package_pattern, project


@pytest.fixture
def local(tmp_path):
    f = Fixture(tmp_path)
    try:
        f.setup()
        yield f
    finally:
        f.app.close()


def perfect(_, data, cases=benchmark.CASES):
    context = json.loads(data["messages"][1]["content"])
    assert data["messages"][0]["content"] == discovery.SCAN_PROMPT
    assert context["current_obo"].keys() == {"navigation"}
    patterns = []
    for category in discovery.CLASSES:
        ids = [
            e["id"]
            for e in context["exchanges"]
            if any(e["request"] == request and kind == category for request, _, _, kind in cases)
        ]
        if ids:
            prior = {v: k for k, v in context["previous"].items()}
            name: dict[str, object] = (
                {"match": prior[category]} if category in prior else {"title": category}
            )
            if "match" in name or len(ids) >= 2:
                name["assessment"] = {**PACKAGE_ASSESSMENT, "classification": category}
            patterns.append(
                {
                    **name,
                    "observation": "The reply omitted the requested procedure.",
                    "expected_behavior": "Follow the specified procedure.",
                    "citations": ids,
                }
            )
    return MeteredReply({"patterns": patterns}, 200, 100)


def test_json_dataset_preserves_existing_history():
    # The suite ID stored for the original 12 Markdown cases.
    assert benchmark.SUITE == "ef84aefea81a702cb5961bf58bf6724bea89e4ee14305067edb328d9de3d2af1"


@pytest.mark.parametrize(
    "change",
    [
        {"request": " "},
        {"reply": 1},
        {"expected": ""},
        {"expected": None},  # Valid label, but breaks the pairs in the first half.
        {"extra": "unexpected"},
    ],
)
def test_invalid_benchmark_cases_are_rejected(tmp_path, change):
    data = json.loads(benchmark.DATASET.read_text())
    data["cases"][0].update(change)
    path = tmp_path / "discovery.json"
    path.write_text(json.dumps(data))
    with pytest.raises(Problem, match="Invalid discovery benchmark"):
        benchmark.load_cases(path)


def test_benchmark_is_isolated_single_use_and_scoped(local):
    f = local

    def send(settings, data):
        f.calls.append(data)
        return perfect(settings, data)

    f.app.sender = send
    before = f.app.metrics()
    preview = f.app.preview_benchmark()
    assert not f.calls and len(preview["cases"]) == 12
    assert sum(c["expected"] is None for c in preview["cases"]) == 2
    (run,) = f.app.run_benchmark(preview["token"])
    assert run["inputs"] == 1000 and run["outputs"] == 500
    assert len(f.calls) == 5 and f.calls[0] == f.calls[1]
    assert all(
        "expected" not in e
        for msg in f.calls
        for e in json.loads(msg["messages"][1]["content"])["exchanges"]
    )
    assert not f.app.scan_batch()["runs"]
    assert f.app.metrics() == {**before, "benchmarks": [run]}
    scores = run["scores"]
    for metric in (
        "precision",
        "recall",
        "f1",
        "classification",
        "citations",
        "matching",
        "repeatability",
        "stability",
        "order",
        "batch",
        "split_recall",
    ):
        assert scores[metric] == 1, metric
    assert scores["duplicates"] == scores["false_merges"] == 0
    with pytest.raises(Problem, match="expired"):
        f.app.run_benchmark(preview["token"])
    preview = f.app.preview_benchmark()
    project(f, "another")
    assert not f.app.metrics()["benchmarks"]
    with pytest.raises(Problem, match="expired"):
        f.app.run_benchmark(preview["token"])
    f.app.switch(str(f.project))
    assert f.app.metrics()["benchmarks"] == [run]
    f.app.delete("DELETE")
    assert not f.app.metrics()["benchmarks"]


def test_stop_or_invalid_response_never_publishes_partial_results(local):
    f = local
    bridge = Bridge(f.app, lambda: None)
    token = f.app.preview_benchmark()["token"]

    def stop(settings, data):
        assert bridge.invoke("stop_scan", [token])["value"]["completed"] == 0
        return perfect(settings, data)

    f.app.sender = stop
    with pytest.raises(Problem, match="stopped"):
        f.app.run_benchmark(token)
    assert f.app.active_scan is None
    f.app.sender = lambda *_: {"patterns": [{"citations": ["unknown"]}]}
    with pytest.raises(Problem, match="citations"):
        f.app.run_benchmark(f.app.preview_benchmark()["token"])
    assert not f.app.metrics()["benchmarks"]


def test_same_category_wrong_citations_and_duplicates_count_as_errors():
    category = discovery.CLASSES[0]
    base = [(category, [0, 8]), (category, [8, 0]), (category, [0, 5])]
    scores = benchmark.score([base, base[:1], [], []])
    assert scores["precision"] == scores["repeatability"] == scores["duplicates"] == 1 / 3
    assert scores["recall"] == 1 / 5 and scores["f1"] == 1 / 4
    assert scores["citations"] == 5 / 6 and scores["false_merges"] == 1 / 2
    assert scores["order"] == scores["batch"] == scores["split_recall"] == 0
    empty = benchmark.score([[], [], [], []])
    assert empty["recall"] == empty["f1"] == 0
    assert empty["precision"] is None and empty["repeatability"] is None
    # A negative example has no expected category. An unclassified finding
    # on that example is still a false positive.
    assert benchmark.score([[(None, [5])], [], [], []])["citations"] == 0


def test_assessment_omits_self_rating_and_preserves_legacy_ratings(local):
    f = local
    conversation(f, "second")
    f.app.refresh()

    def send(_, data):
        f.calls.append(data)
        assert '"rating"' not in data["messages"][0]["content"]
        return MeteredReply(package_pattern(data), 150, 50)

    f.app.sender = send
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])
    (card,) = f.app.discoveries()
    key = card["id"]
    metrics = f.app.metrics()
    p = metrics["performance"]
    assert p["metered"] == p["requests"] == 1 and p["counted"] == 2
    assert p["inputs"] == 150 and p["outputs"] == 50
    assert not metrics["quality"]["ratings"]
    assert not metrics["quality"]["manual_ratings"]
    with f.app.db:
        f.app.db.execute(
            "UPDATE discovery_assessments SET data=json_set(data,'$.rating','Wrong category')"
        )
        f.app.db.execute(
            "INSERT INTO discovery_ratings VALUES(?,?,?,?,?)",
            (str(f.project), str(f.source), key, card["rating_version"], "Valid"),
        )
    assert f.app.discoveries()[0]["bucket"] == "earlier"
    f.app.dismiss_discovery(key, True)
    quality = f.app.metrics()["quality"]
    assert quality["manual_ratings"] == {"Valid": 1}
    assert quality["ratings"] == {"Wrong category": 1}
    assert len(f.calls) == 1
    with pytest.raises(Problem, match="assessment"):
        discovery.check_assessment({**PACKAGE_ASSESSMENT, "rating": "made up"})
    with f.app.db:
        f.app.db.execute("UPDATE discovery_assessments SET data=json_set(data,'$.version','old')")
    assert not f.app.metrics()["quality"]["ratings"]
    conversation(f, "third")
    f.app.refresh()
    f.app.sender = lambda _, data: package_pattern(data)
    preview = f.app.preview_scan(f.app.scan_batch()["refs"])
    # Retain the user's dismissal when an equivalent exchange arrives.
    assert json.loads(preview["data"]["messages"][1]["content"])["previous"]
    f.app.analyse_scan(preview["token"])
    assert f.app.discoveries()[0]["bucket"] == "dismissed"
    quality = f.app.metrics()["quality"]
    assert not quality["ratings"] and not quality["manual_ratings"]
    f.app.delete("DELETE")
    assert not f.app.db.execute("SELECT * FROM discovery_ratings").fetchall()


def test_metrics_views_and_benchmark_preview(local):
    import os

    from obo.desktop import document

    pw = pytest.importorskip("playwright.sync_api")
    f = local
    conversation(f, "additional")
    f.app.refresh()
    f.app.sender = lambda _, data: package_pattern(data)
    f.app.analyse_scan(f.app.preview_scan(f.app.scan_batch()["refs"])["token"])

    def send(settings, data):
        f.calls.append(data)
        return perfect(settings, data)

    f.app.sender = send
    bridge = Bridge(f.app, lambda: None)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(4000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def check(view):
            assert page.get_by_role("main").evaluate("el => el.scrollWidth <= el.clientWidth")
            if folder := os.getenv("OBO_TEST_CAPTURE", ""):
                page.screenshot(path=f"{folder}/{view}.png")

        click("Evolution")
        page.locator("button.finding").filter(has_text="Investigate").first.click()
        page.get_by_role("region", name="Discovery assessment").wait_for()
        assert not page.get_by_label("Discovery quality", exact=True).count()
        click("Back to Direction")
        click("Progress")
        page.get_by_role("heading", name="Review and fix outcomes").wait_for()
        assert not page.get_by_text("Model ratings").count()
        assert not page.get_by_text("Earlier ratings").count()
        check("quality")
        click("Experiments")
        page.locator("summary", has_text="Benchmarks").last.click()
        page.get_by_text("Instruction selection experiment", exact=True).click()
        rows = [f"train a{i} short 0 1" for i in range(20)]
        rows += [f"test b{i} short 0 1" for i in range(10)]
        page.get_by_label("Paired instruction results").fill("\n".join(rows))
        click("Compare on held-out cases")
        pw.expect(page.get_by_role("status").filter(has_text="10 wins")).to_be_visible()
        assert not f.calls
        click("Preview benchmark")
        run = page.get_by_role("button", name="Run 5 requests")
        assert run.is_disabled()
        pw.expect(page.locator(".benchmarkCase")).to_have_text(
            [
                f"E{i} · {category or 'No finding'}{request}Reply · {reply}Follow-up · {follow_up}"
                for i, (request, reply, follow_up, category) in enumerate(benchmark.CASES, 1)
            ]
        )
        check("preview")
        click("Back")
        assert not f.calls
        for _ in range(2):
            click("Preview benchmark")
            page.get_by_label("I checked the expected groups").check()
            run.click()
            page.get_by_text("5 exact matches", exact=False).wait_for()
            page.get_by_role("dialog").wait_for(state="hidden")
        page.get_by_text("Regressions · 0 of 5", exact=False).wait_for()
        assert len(f.calls) == 10
        check("comparison")
        browser.close()
