import os
from pathlib import Path

import pytest

from obo.common import Problem
from obo.desktop import Bridge, document

from .support import LibraryFixture, git, upstream_change


@pytest.fixture
def workspace(tmp_path):
    f = LibraryFixture(tmp_path)
    try:
        git(f.repo, "config", "user.name", "Test")
        git(f.repo, "config", "user.email", "test@example.invalid")
        f.app.register_library(f.repo)
        yield f
    finally:
        f.app.close()


def pending(f):
    return f.app.git_workspace()["repositories"][1]["changes"]


def test_review_single_skill_commit_and_later_push(workspace, tmp_path):
    f = workspace
    remote = tmp_path / "remote.git"
    git(tmp_path, "clone", "--bare", "-q", str(f.repo), str(remote))
    git(f.repo, "remote", "set-url", "origin", str(remote))
    other = f.repo / "unrelated"
    other.write_text("staged")
    git(f.repo, "add", "unrelated")
    other.write_text("unstaged")
    f.source_file.write_text(f.source_file.read_text() + "\nLocal edit.\n")
    (change,) = pending(f)
    assert change["status"] == "Modified"
    plan = f.app.preview_git_change(change["id"])
    assert "+Local edit." in plan["diff"] and plan["url"] == str(remote)
    assert plan["working"] and not plan["sections"]
    assert f.app.commit_skill_draft(plan["token"], False) == "Committed locally."
    assert git(f.repo, "diff", "--cached", "--name-only") == "unrelated"
    assert git(f.repo, "show", ":unrelated") == "staged" and other.read_text() == "unstaged"
    assert git(f.repo, "diff", "--name-only", "HEAD^", "HEAD") == "skills/release/SKILL.md"
    (push,) = pending(f)
    assert push["status"] == "Review push"
    plan = f.app.preview_git_change(push["id"])
    assert plan["commit"] == git(f.repo, "rev-parse", "HEAD")
    assert f.app.commit_skill_draft(plan["token"], True) == "Pushed existing commit."
    assert git(remote, "rev-parse", "HEAD") == plan["commit"]
    assert not pending(f)


def test_scope_and_stale_previews(workspace):
    f = workspace
    with pytest.raises(Problem):
        f.app.preview_git_change(str(f.path))
    (f.repo / "SKILL.md").write_bytes(f.path.read_bytes())
    f.source_file.write_text(f.source_file.read_text() + "staged\n")
    git(f.repo, "add", str(f.source_file))
    (change,) = pending(f)
    assert change["status"] == "Staged"
    plan = f.app.preview_git_change(change["id"])
    f.source_file.write_text(f.source_file.read_text() + "unstaged\n")
    head = git(f.repo, "rev-parse", "HEAD")
    with pytest.raises(Problem):
        f.app.commit_skill_draft(plan["token"], False)
    assert git(f.repo, "rev-parse", "HEAD") == head
    (mixed,) = pending(f)
    with pytest.raises(Problem, match="Review this change"):
        f.app.preview_git_change(mixed["id"])
    git(f.repo, "add", str(f.source_file))
    plan = f.app.preview_git_change(change["id"])
    f.app.unregister_library(f.app.library_sources()[0]["id"])
    with pytest.raises(Problem):
        f.app.commit_skill_draft(plan["token"], False)
    assert git(f.repo, "rev-parse", "HEAD") == head


@pytest.mark.parametrize("name", ["release", "notes"])
def test_share_project_skill_without_discovery(workspace, name):
    f = workspace
    local = f.project / ".agents/skills" / name / "SKILL.md"
    local.parent.mkdir(parents=True)
    local.write_text(f"---\nname: {name}\ndescription: Local\n---\nFirst item.\n\nSecond item.\n")
    data = f.app.git_workspace()
    assert not data["drafts"]
    (item,) = data["skills"]
    (change,) = data["repositories"][0]["changes"]
    assert f.app.preview_git_change(change["id"])["path"] == str(local.relative_to(f.project))
    review = f.app.preview_git_change(item["id"], f.app.library_sources()[0]["id"])
    assert bool(review["sections"]) == (name == "release")
    original = local.read_text()
    local.write_text(original + "New instructions.\n")
    with pytest.raises(Problem):
        f.app.commit_skill_draft(review["token"], False)
    local.write_text(original)
    review = f.app.preview_git_change(item["id"], f.app.library_sources()[0]["id"])
    if name == "release":
        review = f.app.revise_skill_merge(review["token"], [1])
    f.app.commit_skill_draft(review["token"], False)
    result = (f.repo / "skills" / name / "SKILL.md").read_text()
    assert "First item." in result and ("Second item." in result) == (name == "notes")
    assert ("Keep the separate" in result) == (name == "release")
    assert local.read_text() == original


def test_git_tab_in_window(workspace):
    pw = pytest.importorskip("playwright.sync_api")
    f = workspace
    bridge = Bridge(f.app, lambda: None)
    target = upstream_change(f)
    with pw.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=os.getenv("CHROMIUM"))
        page = browser.new_page(viewport={"width": 940, "height": 660})
        page.set_default_timeout(5000)
        page.expose_function("invoke", bridge.invoke)
        page.set_content(document())
        page.evaluate("""() => {window.pywebview={api:{invoke:window.invoke}};
                        dispatchEvent(new Event("pywebviewready"))}""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        click("More")
        click("Git")
        page.get_by_role("heading", name="Git", exact=True).wait_for()
        click("Check for updates")
        assert git(f.repo, "rev-parse", "HEAD") != target
        click("Fast-forward checkout")
        page.get_by_text("Updated checkout to", exact=False).wait_for()
        assert git(f.repo, "rev-parse", "HEAD") == target
        f.source_file.write_text(f.source_file.read_text() + "Manual edit.\n")
        click("Refresh")
        page.get_by_role("button", name="Review changes", exact=True).wait_for()
        if directory := os.getenv("OBO_TEST_CAPTURE", ""):
            page.screenshot(path=Path(directory) / "git.png")
        click("Review changes")
        page.get_by_role("region", name="File comparison").get_by_text("Manual edit.").wait_for()
        click("Commit skill")
        page.get_by_role("button", name="Review push", exact=True).wait_for()
        click("Review push")
        page.get_by_role("button", name="Push commit").wait_for()
        click("Cancel")
        click("Show skills")
        assert (
            page.get_by_label("Deployment group").input_value() == f.app.library_sources()[0]["id"]
        )
        page.get_by_role("button", name="Skill sources").wait_for()
        browser.close()
