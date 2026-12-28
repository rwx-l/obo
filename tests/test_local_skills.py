import subprocess

import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge


def test_local_skill_available_without_setup_and_external_skill_is_read_only(
    workspace, monkeypatch
):
    f = workspace
    path = f.home / "skills/example/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\nname: example\ndescription: Test\n---\nLocal text.\n")
    external = f.project / ".agents/skills/other/SKILL.md"
    external.parent.mkdir(parents=True)
    external.write_text(path.read_text())

    def unexpected_process(*args, **kwargs):
        pytest.fail(f"Skill browsing launched a subprocess: {args}")

    monkeypatch.setattr(subprocess, "run", unexpected_process)
    items = {s["absolute"]: s for s in f.app.catalog([])["skills"]}
    local = items[str(path)]
    assert f.app.skill(local["id"])["text"] == path.read_text()
    with pytest.raises(Problem):
        f.app.skill(items[str(external)]["id"])
    assert str(path) in [s["absolute"] for s in f.app.agent_configuration()["items"]]


def test_external_skill_operations_are_unavailable(workspace):
    bridge = Bridge(workspace.app, lambda **kwargs: pytest.fail("Unexpected picker"))
    for action in (
        "git_workspace",
        "preview_git_change",
        "preview_skill_commit",
        "commit_skill_draft",
        "open_fix_commit",
        "library_sources",
        "open_library",
        "library_text",
        "register_observed",
        "register_directories",
        "register_library",
        "unregister_library",
        "preview_clone",
        "preview_clone_at",
        "apply_clone",
        "cancel_clone",
        "check_update",
        "apply_update",
        "cancel_update",
        "preview_link",
        "apply_link",
        "cancel_link",
    ):
        assert bridge.invoke(action, []) == {"error": "Unknown action."}, action


def test_previous_registration_cannot_enable_external_skills(workspace, tmp_path):
    f = workspace
    foreign = tmp_path / "other/skills"
    skill = foreign / "example/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(f.path.read_bytes())
    with f.app.db as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert not tables.intersection({"libraries", "project_links"})
        db.execute("CREATE TABLE libraries(folder TEXT)")
        db.execute("INSERT INTO libraries VALUES (?)", (str(foreign),))
    f.app.close()
    f.app = App(f.home, f.fake)
    items = f.app.catalog([])["skills"]
    assert [s["absolute"] for s in items if s["managed"]] == [str(f.path)]
    assert str(skill) not in {s["absolute"] for s in items}
    assert not (f.project / ".agents").exists()


@pytest.mark.parametrize("link", ["folder", "file", "hardlink"])
def test_library_rejects_linked_files_even_after_scan(workspace, tmp_path, link):
    f = workspace
    key = next(s["id"] for s in f.app.catalog([])["skills"] if s["managed"])
    other = tmp_path / "external"
    f.path.parent.rename(other)
    if link == "folder":
        f.path.parent.symlink_to(other, target_is_directory=True)
    else:
        f.path.parent.mkdir()
        if link == "file":
            f.path.symlink_to(other / "SKILL.md")
        else:
            f.path.hardlink_to(other / "SKILL.md")
    with pytest.raises(Problem):
        f.app.skill(key)
    assert not any(s["managed"] for s in f.app.catalog([])["skills"])
