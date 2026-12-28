import os
import shutil
from pathlib import Path

import pytest

from obo.common import Problem, digest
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


def consumer(f, name):
    root = f.project.parent / name
    (root / ".agents/skills").mkdir(parents=True)
    f.app.choose("project", root)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    return root


def test_four_projects_one_origin_multiple_installations_and_local_only_preview(local):
    f = local
    user = Path.home() / ".agents/skills"
    user.mkdir(parents=True)
    (user / "release").symlink_to(f.path.parent)
    other = consumer(f, "other")
    (other / ".agents/skills/release").symlink_to(f.path.parent)
    project = consumer(f, "third")
    alias = project / ".agents/skills/release"
    alias.symlink_to(f.path.parent)
    last = consumer(f, "fourth")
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
    assert str(f.project) not in cells
    assert row["review"] == f.key
    assert cells[str(other)]["scopes"] == ["Project"]
    assert cells[str(project)]["scopes"] == ["Project"]
    assert cells[str(project)]["aliases"] == [str(alias / "SKILL.md")]
    assert cells[str(last)]["scopes"] == ["Project"]
    assert cells[str(last)]["id"] == f.key and not cells[str(last)]["conflict"]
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
    project = consumer(f, "consumer")
    gone.rename(tmp_path / "moved")
    outside = tmp_path / "outside/SKILL.md"
    outside.parent.mkdir()
    outside.write_bytes(f.path.read_bytes())
    link = project / ".agents/skills/unapproved"
    link.symlink_to(outside.parent)
    cache = Path.home() / "codex/plugins/cache/p/v1/skills/test/SKILL.md"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(f.path.read_bytes())
    outside.parent.rename(tmp_path / "old")
    outside.parent.symlink_to(cache.parent)
    result = f.app.deployments()
    projects = {r["path"]: r for r in result["projects"]}
    assert projects[str(gone)]["warnings"] == [str(gone)]
    assert set(projects[str(project)]["warnings"]) == {str(link)}
    assert all(r["coverage"] == 0 for r in result["rows"])
    assert {r["absolute"] for r in result["rows"]} == {str(f.path)}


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
    f.app.configure(CONNECTION)
    cells = [row["cells"][str(f.project)] for row in f.app.deployments()["rows"] if row["cells"]]
    assert sorted(c["scopes"] for c in cells) == [["Directory"], ["Worktree"]]


def preview(f, action="install"):
    view = f.app.deployments()
    link = next(link for link in view["links"] if link["action"] == action)
    return f.app.preview_link(link["key"], action, link.get("sha256"))["token"]


def test_preview_approval_restart_and_remove_even_if_source_missing(local):
    from obo.app import App
    from obo.common import Problem

    f = local
    project = consumer(f, "second")
    folder = project / ".agents/skills"
    folder.rmdir()
    folder.parent.rmdir()
    ref = f.git("status", "--porcelain")
    token = preview(f)
    assert not folder.exists()
    f.app.cancel_link()
    with pytest.raises(Problem, match="expired"):
        f.app.apply_link(token)
    f.app.apply_link(preview(f))
    link = folder / "release"
    assert link.is_symlink() and link.resolve() == f.path.parent
    assert f.app.deployments()["rows"][0]["coverage"] == 1
    assert f.git("status", "--porcelain") == ref
    assert f.app.skill(f.key)["target"]["skills"] == str(f.skills) and not f.calls
    f.app.close()
    f.app = App(f.home)
    f.path.rename(f.path.with_suffix(".bak"))
    token = preview(f, "remove")
    assert link.is_symlink()
    f.app.apply_link(token)
    assert not link.is_symlink() and f.path.with_suffix(".bak").is_file()
    with pytest.raises(Problem, match="expired"):
        f.app.apply_link(token)


def test_link_rejects_replacements_stale_preview_and_changed_project(local):
    from obo.common import Problem

    f = local
    project = consumer(f, "second")
    destination = project / ".agents/skills/release"
    token = preview(f)
    f.path.write_bytes(f.path.read_bytes() + b"\nChanged")
    with pytest.raises(Problem, match="unchanged"):
        f.app.apply_link(token)
    assert not destination.exists()
    token = preview(f)
    f.app.switch(str(f.project))
    with pytest.raises(Problem, match="expired"):
        f.app.apply_link(token)
    f.app.switch(str(project))
    token = preview(f)
    destination.write_text("mine")
    with pytest.raises(Problem):
        f.app.apply_link(token)
    assert destination.read_text() == "mine"
    destination.unlink()
    f.app.apply_link(preview(f))
    token = preview(f, "remove")
    destination.unlink()
    destination.symlink_to(f.path.parent)
    with pytest.raises(Problem):
        f.app.apply_link(token)
    assert destination.is_symlink() and not f.app.deployments()["links"]


def test_link_rejects_forged_source_and_symlinked_destination_parent(local, tmp_path):
    f = local
    project = consumer(f, "other")
    bridge = Bridge(f.app, lambda: None)
    assert "error" in bridge.invoke("preview_link", [str(f.path), "install", ""])
    assert "error" in bridge.invoke("apply_link", ["invented"])
    token = preview(f)
    outside = tmp_path / "outside"
    outside.mkdir()
    (project / ".agents").rename(project / "backup")
    (project / ".agents").symlink_to(outside)
    assert "error" in bridge.invoke("apply_link", [token])
    assert not list(outside.iterdir())


def test_additional_library_requires_tracked_origin_and_no_name_clash(local):
    from obo.common import Problem

    f = local
    project = consumer(f, "other")
    token = preview(f)
    clash = project / ".agents/skills/personal/SKILL.md"
    clash.parent.mkdir()
    clash.write_bytes(f.path.read_bytes())
    with pytest.raises(Problem):
        f.app.apply_link(token)
    assert not f.app.deployments()["links"]
    clash.unlink()
    f.git("rm", "--cached", "-q", "skills/release/SKILL.md")
    assert not f.app.deployments()["links"]
    assert not (project / ".agents/skills/release").exists()


def test_consolidate_duplicate_skill_and_remove_managed_link(local):
    f = local
    folder = f.project / ".agents/skills/release"
    scripts = f.path.parent / "scripts"
    scripts.mkdir()
    (scripts / "run").write_bytes(b"test\x00")
    shutil.copytree(f.path.parent, folder)
    original = folder.stat().st_ino
    copies = [item for item in f.app.agent_configuration()["items"] if item.get("duplicate")]
    assert len(copies) == 2
    assert [i["skill"] for i in copies if i.get("consolidatable")] == [f.key]
    sha = digest(f.path.read_bytes())
    preview = f.app.preview_link(f.key, "consolidate", sha)
    assert preview["source"] == str(f.path.parent)
    assert preview["destination"] == str(folder)
    assert not folder.is_symlink()
    backup = Path(f.app.apply_link(preview["token"]))
    assert backup.is_relative_to(f.home) and backup.stat().st_ino == original
    assert folder.is_symlink() and folder.samefile(f.path.parent)
    (scripts / "run").write_bytes(b"changed")
    assert (folder / "scripts/run").read_bytes() == b"changed"
    assert (backup / "scripts/run").read_bytes() == b"test\x00"
    items = f.app.agent_configuration()["items"]
    assert not any(i.get("duplicate") for i in items)
    assert [i["linked"] for i in items if i.get("linked")] == [str(folder)]
    (link,) = f.app.deployments()["links"]
    assert link["action"] == "remove"
    f.app.apply_link(f.app.preview_link(link["key"], "remove", "")["token"])
    assert not folder.is_symlink() and f.path.exists() and backup.is_dir()
    assert not f.calls


def test_consolidate_refuses_changed_or_unsafe_copies(local):
    f = local
    folder = f.project / ".agents/skills/release"
    shutil.copytree(f.path.parent, folder)
    sha = digest(f.path.read_bytes())

    def preview():
        return f.app.preview_link(f.key, "consolidate", sha)["token"]

    token = preview()
    extra = folder / ".hidden"
    extra.write_bytes(b"keep me")
    with pytest.raises(Problem, match="differ"):
        f.app.apply_link(token)
    assert not any(i.get("duplicate") for i in f.app.agent_configuration()["items"])
    shared = f.path.parent / extra.name
    shared.write_bytes(extra.read_bytes())
    token = preview()
    extra.write_bytes(b"new")
    shared.write_bytes(b"new")
    with pytest.raises(Problem, match="changed after preview"):
        f.app.apply_link(token)
    extra.chmod(0o700)
    with pytest.raises(Problem, match="differ"):
        preview()
    extra.unlink()
    extra.symlink_to(shared)
    with pytest.raises(Problem, match="links"):
        preview()
    extra.unlink()
    extra.write_bytes(shared.read_bytes())
    token = preview()
    f.git("add", ".agents/skills/release/SKILL.md")
    with pytest.raises(Problem, match="tracked"):
        f.app.apply_link(token)
    assert not any(i.get("consolidatable") for i in f.app.agent_configuration()["items"])
    assert not folder.is_symlink() and extra.read_bytes() == b"new"
    assert not list(f.home.glob("skill-backup-*"))


def test_failed_consolidation_restores_project_copy(local, monkeypatch):
    f = local
    folder = f.project / ".agents/skills/release"
    shutil.copytree(f.path.parent, folder)
    token = f.app.preview_link(f.key, "consolidate", digest(f.path.read_bytes()))["token"]
    original = folder.stat().st_ino

    def fail(*args, **kwargs):
        raise OSError("link failed")

    monkeypatch.setattr(os, "symlink", fail)
    with pytest.raises(OSError, match="link failed"):
        f.app.apply_link(token)
    assert not folder.is_symlink() and folder.stat().st_ino == original
    assert not list(f.app.db.execute("SELECT * FROM project_links"))
