"""Offline checks for harnesses/documentation-audit.md."""

import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from obo.desktop import Bridge

from . import test_discovery
from .support import NEW, OLD, Fixture

# Reuse the synthetic skill installation from the discovery workflow tests.
local = test_discovery.local
new_skill = test_discovery.new_skill

ROOT = Path(__file__).resolve().parents[1]
MANUAL = "docs/user-manual.md"
HELP = ("ui/evolution.tsx", "ui/improvements.tsx")
TUTORIAL = "ui/tutorial.tsx"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def compact(text):
    return " ".join(text.split())


def prose_issues(text, location, *, manual=False):
    """Check prose in its own context, ignoring code examples and UI button text."""
    rules = {
        r"\b(?:click|tap|choose|select|press|use) (?:the )?\?(?=\s|[.,]|$)": "Remove the directions for the help icon.",
        r"\b(?:back|done|esc|escape) (?:takes you back|closes (?:the |this )?(?:window|manual|dialog)|returns you to)\b": "Remove the description of a familiar navigation control.",
        r"\b(?:click|choose|select|press|use) (?:the )?(?:back|done|esc|escape)"
        r"(?: button)? to (?:go back|revisit|return|close|exit|dismiss|finish)\b": "Remove the description of a familiar navigation control.",
    }
    if manual:
        rules.update(
            {
                r"\b(?:open|click|choose|select|go to) (?:the )?(?:docs|user manual)\b": "The reader is already in the manual.",
                r"\bsearch (?:the |this )?manual (?:for|to)\b": "Give the answer or link to the relevant topic.",
            }
        )
    seen = {}
    for block in re.finditer(r"(?ms)^\S.*?(?=\n\s*\n|\Z)", text):
        if block[0].startswith(("```", "~~~", "#")):
            continue
        line = text.count("\n", 0, block.start()) + 1
        plain = compact(re.sub(r"[*`]", "", block[0]))
        for rule, reason in rules.items():
            if match := re.search(rule, plain, re.IGNORECASE):
                yield f"{location}:{line} {match[0]!r} — {reason}"
        key = re.sub(r"^\d+\. ", "", plain).casefold()
        if len(key.split()) >= 10:
            original = seen.setdefault(key, line)
            if original != line:
                yield f"{location}:{line} repeats line {original} — {plain[:80]}"


def topic_map(text):
    return {
        match[1]: match[2].strip()
        for match in re.finditer(r"^## (.+?)\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    }


def reference_issues(text, references):
    topics = topic_map(text)
    anchors = {}
    for match in re.finditer(r"^## (.+)$", text, re.MULTILINE):
        anchor = match[1].lower().replace(" ", "-")
        line = text.count("\n", 0, match.start()) + 1
        if anchor in anchors:
            yield f"{MANUAL}:{line} duplicate topic {match[1]!r} (also line {anchors[anchor]})"
        anchors[anchor] = line
    for match in re.finditer(r"\]\(#([^)]+)\)", text):
        if match[1] not in anchors:
            line = text.count("\n", 0, match.start()) + 1
            yield f"{MANUAL}:{line} missing topic #{match[1]}"
    for path, source in references.items():
        for match in re.finditer(r'(?:<CardHeading\s+title=|reference: )"([^"]+)"', source):
            title = match[1]
            line = source.count("\n", 0, match.start()) + 1
            if not topics.get(title):
                yield f"{path}:{line} missing manual topic {title!r}"
            elif path in HELP:
                summary = topics[title].split("\n\n", 1)[0]
                if len(summary.split()) > 50 or re.search(r"[*`#\[|]", summary):
                    yield f"{MANUAL} under {title!r} — use a short plain-text first paragraph for ?"


def label_issues(text, application):
    # Bold action names and paths are claims about the app. The manual, tutorial
    # and tests cannot be their own evidence. Static matches only suggest existence.
    source = compact(application.replace('{" "}', " ").replace("{scope}", "review")).casefold()
    for match in re.finditer(r"\*\*([^*]+)\*\*", text):
        label = compact(match[1])
        if " → " not in label and (
            label.endswith(".") or re.search(r"\d", label) or (" " in label and label[0].islower())
        ):
            continue  # Emphasised prose and illustrative counts.
        for part in label.rstrip(".").split(" → "):
            if re.search(r"(?<!\w)" + re.escape(part.casefold()) + r"(?!\w)", source) is None:
                line = text.count("\n", 0, match.start()) + 1
                yield f"{MANUAL}:{line} cannot find {part!r} in the app — verify {label!r}"


def test_audit_harness_is_visible_in_the_project_library(workspace):
    name = "harnesses/documentation-audit.md"
    path = workspace.project / name
    path.parent.mkdir()
    path.write_text(read(name))
    (workspace.project / "AGENTS.md").write_text(read("AGENTS.md"))
    items = workspace.app.agent_configuration()["items"]
    ids = {Path(item["absolute"]): item["id"] for item in items}
    diagram = workspace.app.configuration_detail(ids[path])["diagram"]
    assert diagram["nodes"][0]["assetId"] == ids[workspace.project / "AGENTS.md"]


def test_manual_and_readme_links():
    manual = read(MANUAL)
    readme = read("README.md")
    for source, target, path in ((manual, readme, "../README.md"), (readme, manual, MANUAL)):
        anchors = {
            name.lower().replace(" ", "-")
            for name in re.findall(r"^#{1,6} (.+)$", target, re.MULTILINE)
        }
        for link in re.findall(r"\]\(" + re.escape(path) + r"#([^)]+)\)", source):
            assert link in anchors, f"Missing heading for {path}#{link}"


def test_manual_sources():
    text = read(MANUAL)
    files = [
        *(ROOT / "ui").glob("*.tsx"),
        ROOT / "ui/navigation.ts",
        ROOT / "obo/evolution.py",
        ROOT / "obo/investigations.py",
        ROOT / "obo/followup.py",
        ROOT / "obo/terminal.py",
    ]
    source = "\n".join(read(p) for p in files if p.stem not in ("manual", "tutorial"))
    problems = [
        *prose_issues(text, MANUAL, manual=True),
        *prose_issues(read("README.md").split("### Review improvements", 1)[0], "README.md"),
        *reference_issues(text, {name: read(name) for name in (*HELP, TUTORIAL)}),
        *label_issues(text, source),
    ]
    assert not problems, "\n" + "\n".join(problems)


@pytest.mark.parametrize(
    "example",
    [
        "For an example, open **Docs** in the top bar.",
        "Choose **?** beside a card title to see what it means.",
        "Use **Back** to revisit the previous topic or **Done** to return.",
        "Search the manual for a word from the screen.",
        "**Esc** closes the window.",
    ],
)
def test_detect_redundant_directions(example):
    assert list(prose_issues(example, MANUAL, manual=True))


def test_auditor_distinguishes_context_and_reports_broken_references():
    step = "Check the path before applying a change to a shared file."
    assert not list(prose_issues("Open Docs for examples.", "README.md"))
    assert not list(prose_issues("Choose **Undo** to restore the original file.", MANUAL))
    assert ":3 repeats line 1" in next(prose_issues(f"{step}\n\n{step}", MANUAL))
    text = "## Test\n\n[Wrong link](#missing)\n\nChoose **Save result**."
    issues = list(reference_issues(text, {TUTORIAL: 'reference: "Gone"'}))
    assert len(issues) == 2 and "#missing" in issues[0] and "Gone" in issues[1]
    assert ":5" in next(label_issues(text, "<button>Save outcome</button>"))


def test_documented_choices_in_the_running_app(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    from .test_configuration import configuration_page

    fixture = Fixture(tmp_path)
    try:
        fixture.setup()
        fixture.proposal()
        fixture.calls.clear()
        with sync_playwright() as pw:
            browser, page = configuration_page(pw, Bridge(fixture.app, None).invoke)

            def click(label):
                page.get_by_role("button", name=label, exact=True).click()

            def options(label):
                combo = page.get_by_role("combobox", name=label, exact=True)
                expect(combo).to_be_visible()
                return combo.locator("option").all_text_contents()

            click("Docs")
            topics = page.get_by_role("group", name="Manual topics")
            article = page.get_by_role("article")
            expected = topic_map(read(MANUAL))
            expect(topics.get_by_role("button")).to_have_text(list(expected))
            summaries = {}
            for topic in ("Weekly briefing", "Needs attention", "Improving Discovery"):
                topics.get_by_role("button", name=topic, exact=True).click()
                summaries[topic] = article.locator("p").first.inner_text()
                assert summaries[topic] == compact(expected[topic].split("\n\n")[0])

            def column(topic, index):
                topics.get_by_role("button", name=topic, exact=True).click()
                return article.locator(f"tbody td:nth-child({index})").all_text_contents()

            modes = column("Automation and experiments", 1)
            local_labels = column("Awaiting verification", 2)
            applied = column("Awaiting verification", 3)
            assert modes and local_labels and applied
            click("Start tutorial")
            tour = page.get_by_role("dialog", name="Using Obo")
            chapters = tour.get_by_role("group", name="Chapters").get_by_role("button")
            references = dict(
                re.findall(r'title: "([^"]+)",\s+reference: "([^"]+)"', read(TUTORIAL))
            )
            assert len(references) == chapters.count()
            for chapter in chapters.all():
                chapter.click()
                title = chapter.get_attribute("aria-label")
                prose = "\n\n".join(tour.locator("p, .lesson").all_inner_texts())
                problems = list(prose_issues(prose, f"{TUTORIAL} {title}"))
                assert not problems, "\n".join(problems)
                tour.get_by_role("button", name="User manual").click()
                assert title
                expect(article).to_have_accessible_name(references[title])
                click("Back to tutorial")
                expect(tour.get_by_role("heading", level=3)).to_have_text(title)
            click("Verify results")
            assert options("Outcome")[1:] == local_labels
            click("Manage autonomy")
            assert options("Automatic discovery") == modes
            click("Close tutorial")
            for topic, summary in summaries.items():
                click("Explain " + topic)
                expect(page.get_by_role("note")).to_have_text(summary)
                click("Explain " + topic)
            click("Settings")
            assert options("Automatic discovery") == modes
            click("Close")
            page.locator("button.finding").filter(has_text="Proposed").click()
            click("Accept")
            assert OLD in fixture.path.read_text()
            click("Apply")
            page.get_by_text("Follow-up · untested").wait_for()
            assert NEW in fixture.path.read_text()
            assert options("Outcome") == ["untested", *applied]
            assert not fixture.calls
            browser.close()
    finally:
        fixture.app.close()


def test_weekly_briefing_periods(workspace):
    from .test_evolution import read as report

    topics = topic_map(read(MANUAL))
    state = report(workspace)
    today = datetime.fromisoformat(state["checked"]).date()
    assert "today and the previous six days" in topics["Weekly briefing"]
    assert "four seven-day periods" in topics["Read Progress"]
    assert [date.fromisoformat(w["start"]) for w in state["progress"]] == [
        today - timedelta(days=6 + i * 7) for i in range(4)
    ]


@pytest.mark.parametrize("result", ["worked", "recurred", "inconclusive"])
def test_local_verification_matches_the_documented_result(new_skill, result):
    from playwright.sync_api import expect, sync_playwright

    from .test_configuration import configuration_page

    f, args, _ = new_skill
    f.app.install_skill_draft(f.app.preview_skill_install(*args)["token"])
    with sync_playwright() as pw:
        browser, page = configuration_page(pw, Bridge(f.app, None).invoke)
        page.get_by_role("button", name="Docs").click()
        docs = page.get_by_role("dialog", name="User manual")
        docs.get_by_role("group", name="Manual topics").get_by_role(
            "button", name="Awaiting verification", exact=True
        ).click()
        row = docs.get_by_role("row").filter(has=page.locator("td:nth-child(3)", has_text=result))
        label = row.locator("td:nth-child(2)").inner_text()
        destination = row.locator("td:nth-child(4) strong").inner_text()
        docs.get_by_role("button", name="Done").click()
        page.locator("button.finding").filter(has_text="Verify fix").click()
        outcome = page.get_by_label("Outcome", exact=True)
        outcome.select_option(label=label)
        expect(outcome).to_have_value(result)
        page.get_by_placeholder("Observation").fill("Tried the task in a fresh session.")
        page.get_by_role("button", name="Save outcome").click()
        if result == "inconclusive":
            page.get_by_text("Follow-up · inconclusive").wait_for()
        page.get_by_role("button", name="Back to Direction").click()
        if result == "inconclusive":
            page.get_by_role("heading", name=destination, exact=True).wait_for()
        else:
            page.locator("button.finding").filter(has_text=destination).wait_for()
        assert not f.calls
        browser.close()
