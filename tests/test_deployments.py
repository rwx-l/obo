from pathlib import Path

import pytest

from obo.common import digest
from obo.desktop import Bridge

from .support import CONNECTION, Fixture


@pytest.fixture
def local(tmp_path, monkeypatch):
    home = tmp_path / "account"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CODEX_HOME", str(home / "codex"))
    f = Fixture(tmp_path)
    f.setup()
    try:
        yield f
    finally:
        f.app.close()


def consumer(f, name, *, personal=False):
    root = f.project.parent / name
    (root / ".agents/skills").mkdir(parents=True)
    f.app.choose("project", root)
    f.app.choose("source", f.source)
    f.app.choose("skills", f.skills)
    f.app.configure("shared", CONNECTION, personal)
    return root


def test_four_projects_one_origin_multiple_installations_and_local_only_preview(local):
    f = local
    user = Path.home() / ".agents/skills"
    user.mkdir(parents=True)
    (user / "release").symlink_to(f.path.parent)
    other = consumer(f, "other", personal=True)
    project = consumer(f, "third")
    alias = project / ".agents/skills/release"
    alias.symlink_to(f.path.parent)
    last = consumer(f, "fourth", personal=True)
    (last / ".agents/skills/another").symlink_to(f.path.parent)
    f.app.switch(str(f.project))
    preview = f.preview()
    before = f.app.info()
    changed = f.app.db.total_changes
    bridge = Bridge(f.app, lambda: pytest.fail("Unexpected chooser"))
    view = bridge.invoke("deployments", [])["value"]
    assert len(view["projects"]) == 4
    (row,) = view["rows"]
    assert row["repository"] == str(f.project)
    assert row["change"] == "Matches HEAD" and row["coverage"] == 3
    cells = row["cells"]
    assert not cells[str(f.project)]["installed"]
    assert cells[str(f.project)]["review"] == "project"
    assert cells[str(f.project)]["id"] == f.key
    assert cells[str(other)]["scopes"] == ["Review folder", "User"]
    assert cells[str(project)]["scopes"] == ["Review folder", "Project"]
    assert cells[str(project)]["aliases"] == [str(alias / "SKILL.md")]
    assert cells[str(last)]["scopes"] == ["Review folder", "User", "Project"]
    assert cells[str(last)]["review"] == "shared" and not cells[str(last)]["conflict"]
    assert "error" in bridge.invoke("deployments", ["/"])
    assert f.app.info() == before and f.app.db.total_changes == changed
    assert not f.calls
    assert f.app.analyse(preview["token"])


def test_separate_copies_versions_and_working_bytes(local):
    f = local
    second = consumer(f, "second")
    folder = second / ".agents/skills"
    (folder / "link").symlink_to(f.path.parent)
    copy = folder / "copy/SKILL.md"
    copy.parent.mkdir()
    copy.write_bytes(f.path.read_bytes())
    rows = f.app.deployments()["rows"]
    assert len(rows) == 2 and all(r["versions"] == 1 for r in rows)
    assert all(r["cells"][str(second)]["conflict"] for r in rows)
    assert len({r["key"] for r in rows}) == 2
    f.path.write_bytes(f.path.read_bytes() + b"\nA local edit.\n")
    f.git("add", ".")
    changed = {r["absolute"]: r for r in f.app.deployments()["rows"]}
    assert changed[str(f.path)]["change"] == "Modified"
    assert changed[str(copy)]["sha256"] == digest(copy.read_bytes())
    assert all(r["versions"] == 2 for r in changed.values())
    assert f.git("diff", "--cached", "--name-only") == b"skills/release/SKILL.md\n"


def test_invalid_roots_unapproved_links_and_cache_are_not_coverage(local, tmp_path):
    f = local
    gone = consumer(f, "gone")
    project = consumer(f, "consumer", personal=True)
    gone.rename(tmp_path / "moved")
    outside = tmp_path / "outside/SKILL.md"
    outside.parent.mkdir()
    outside.write_bytes(f.path.read_bytes())
    link = project / ".agents/skills/unapproved"
    link.symlink_to(outside.parent)
    cache = Path.home() / "codex/plugins/cache/p/v1/skills/test/SKILL.md"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(f.path.read_bytes())
    f.app.choose("extra", outside.parent)
    f.app.configure("shared", CONNECTION, True)
    outside.parent.rename(tmp_path / "old")
    outside.parent.symlink_to(cache.parent)
    result = f.app.deployments()
    projects = {r["path"]: r for r in result["projects"]}
    assert projects[str(gone)]["warnings"] == [str(gone)]
    assert set(projects[str(project)]["warnings"]) == {str(link), str(outside.parent)}
    assert all(r["coverage"] == 0 for r in result["rows"])
    assert {r["absolute"] for r in result["rows"]} == {str(f.path), str(cache)}


def test_observed_directories_and_registered_worktrees(local, tmp_path):
    f = local
    nested = f.project / "nested"
    worktree = tmp_path / "worktree"
    f.git("worktree", "add", "--detach", "-q", str(worktree))
    for root in (nested, worktree, f.project / "unvisited"):
        skill = root / ".agents/skills/example/SKILL.md"
        skill.parent.mkdir(parents=True)
        skill.write_bytes(f.path.read_bytes())
    f.file.write_text(f.file.read_text().replace(str(f.project), str(nested)))
    f.app.choose("worktree", worktree)
    f.app.configure("project", CONNECTION)
    cells = [row["cells"][str(f.project)] for row in f.app.deployments()["rows"]]
    assert sorted(c["scopes"] for c in cells) == [["Directory"], ["Review folder"], ["Worktree"]]
