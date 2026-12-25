import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import LibraryFixture, git, project, upstream_change


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "account"))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    f = LibraryFixture(tmp_path)
    try:
        yield f
    finally:
        f.app.close()


def link(f, action="install"):
    (choice,) = f.app.deployments()["links"]
    token = f.app.preview_link(choice["key"], action, choice.get("sha256"))["token"]
    f.app.apply_link(token)


def test_register_once_same_library_across_existing_and_future_projects(local):
    f = local
    first = project(f, "one")
    bridge = Bridge(f.app, lambda: str(f.repo))
    before = f.app.info()
    key = bridge.invoke("register_library", [])["value"]
    assert f.app.info() == before and not f.app.catalog([])["skills"]
    assert "error" in bridge.invoke("register_library", [])
    with pytest.raises(Problem, match="already registered"):
        f.app.register_library(f.repo / "skills")
    view = f.app.deployments()
    (lib,) = view["libraries"]
    assert lib["id"] == key and lib["folder"] == str(f.repo / "skills")
    assert lib["count"] == 1
    row = next(r for r in view["rows"] if r["library"])
    assert not row["cells"] and row["coverage"] == 0
    link(f)
    assert (first / ".agents/skills/release").resolve() == f.source_file.parent
    assert f.app.catalog([])["skills"][0]["scopes"] == ["Project"]
    assert not f.app.catalog([])["skills"][0]["tracked"]
    assert not f.app.config["skills"]
    f.app.close()
    f.app = App(f.home, f.fake)
    second = project(f, "two")
    assert not f.app.catalog([])["skills"]
    link(f)
    matrix = f.app.deployments()
    row = next(r for r in matrix["rows"] if r["library"])
    assert row["coverage"] == 2 and set(row["cells"]) == {str(first), str(second)}
    assert all("extra" not in cfg for cfg in f.app.profiles.values())
    f.app.switch(str(f.project))
    assert f.app.skill(f.key)["path"] == "release/SKILL.md"
    assert f.app.config["scope"] == "project" and not f.calls


def test_unregistration_preserves_files_profiles_and_link_removal(local):
    f = local
    key = f.app.register_library(f.repo)
    root = project(f, "consumer")
    link(f)
    path = root / ".agents/skills/release"
    f.app.unregister_library(key)
    assert not f.app.deployments()["libraries"]
    assert path.resolve() == f.source_file.parent and f.source_file.exists()
    assert not f.app.catalog([])["skills"]
    link(f, "remove")
    assert not path.is_symlink() and f.source_file.exists()
    assert not git(f.repo, "status", "--porcelain")


def test_invalid_roots_native_chooser_and_unavailable_checkout(local, tmp_path):
    f = local
    bridge = Bridge(f.app, lambda: None)
    assert bridge.invoke("register_library", []) == {"value": None}
    assert "error" in bridge.invoke("register_library", [str(f.repo)])
    assert "error" in bridge.invoke("unregister_library", [str(f.repo)])
    with pytest.raises(Problem):
        f.app.register_library(f.home)
    with pytest.raises(Problem, match="Git checkout"):
        f.app.register_library(f.source)
    key = f.app.register_library(f.repo)
    f.repo.rename(tmp_path / "original")
    f.repo.symlink_to(f.project)
    view = f.app.deployments()
    assert view["libraries"][0]["unavailable"] and not view["links"]
    f.repo.unlink()
    git(tmp_path, "clone", "-q", str(f.project), str(f.repo))
    assert f.app.deployments()["libraries"][0]["unavailable"]
    f.app.unregister_library(key)
    assert f.app.register_library(f.repo)


def test_only_valid_tracked_skills_are_offered_and_no_trust_for_checkout(local):
    f = local
    f.source_file.write_text("invalid")
    with pytest.raises(Problem, match="valid"):
        f.app.register_library(f.repo)
    f.source_file.write_bytes(f.path.read_bytes())
    for folder in (f.repo / "elsewhere", f.repo / "skills/untracked"):
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(f.path.read_bytes())
    bad = f.repo / "skills/broken/SKILL.md"
    bad.parent.mkdir()
    bad.write_text("invalid")
    git(f.repo, "add", "skills/broken")
    f.app.register_library(f.repo)
    root = project(f, "new")
    projects = root / ".agents/skills"
    projects.mkdir(parents=True)
    (projects / "unchecked").symlink_to(f.repo / "elsewhere")
    (projects / "copy").symlink_to(f.repo / "skills/untracked")
    assert not f.app.catalog([])["skills"]
    view = f.app.deployments()
    assert view["libraries"][0]["partial"]
    assert view["libraries"][0]["count"] == 1
    assert len(view["links"]) == 1
    (choice,) = view["links"]
    preview = f.app.preview_link(choice["key"], "install", choice["sha256"])
    f.app.unregister_library(view["libraries"][0]["id"])
    with pytest.raises(Problem, match="expired"):
        f.app.apply_link(preview["token"])


def test_fetch_confirm_fast_forward_and_project_impact(local):
    f = local
    key = f.app.register_library(f.repo)
    first = project(f, "first")
    link(f)
    second = project(f, "second")
    link(f)
    project(f, "unlinked")
    old = git(f.repo, "rev-parse", "HEAD")
    assert f.app.check_update(key)["reason"] == "Already up to date."
    upstream_change(f)
    updated = upstream_change(f, f.path.parent / "scripts/job.py")
    status = f.app.deployments()["libraries"][0]
    assert status["upstream"] == "origin/" + status["branch"] and status["head"] == old
    plan = f.app.check_update(key)
    assert plan["behind"] == 2 and plan["target"] == updated
    assert plan["affected"] == [
        {"name": "release", "path": "skills/release", "projects": sorted(map(str, (first, second)))}
    ]
    assert {"path": "skills/release/scripts/job.py", "status": "A"} in plan["files"]
    assert git(f.repo, "rev-parse", "HEAD") == old
    f.app.cancel_update()
    with pytest.raises(Problem, match="expired"):
        f.app.apply_update(plan["token"])
    token = f.app.check_update(key)["token"]
    f.app.apply_update(token)
    assert git(f.repo, "rev-parse", "HEAD") == updated
    assert (second / ".agents/skills/release/SKILL.md").read_bytes() == f.path.read_bytes()
    assert not git(f.repo, "status", "--porcelain")
    with pytest.raises(Problem, match="expired"):
        f.app.apply_update(token)
    assert not f.calls


def test_stale_impact_or_new_local_edits_cancel_update(local):
    f = local
    project(f, "active")
    key = f.app.register_library(f.repo)
    old = git(f.repo, "rev-parse", "HEAD")
    upstream_change(f, f.path.parent / "reference.md")
    plan = f.app.check_update(key)
    assert not plan["affected"]
    link(f)
    with pytest.raises(Problem, match="impact changed"):
        f.app.apply_update(plan["token"])
    plan = f.app.check_update(key)
    assert plan["affected"][0]["name"] == "release"
    f.source_file.write_text(f.source_file.read_text() + "local change")
    with pytest.raises(Problem, match="changed"):
        f.app.apply_update(plan["token"])
    assert "token" not in f.app.check_update(key)
    git(f.repo, "add", ".")
    assert "token" not in f.app.check_update(key)
    assert git(f.repo, "rev-parse", "HEAD") == old and "local change" in f.source_file.read_text()


def test_detached_local_divergence_and_retargeted_upstream(local):
    f = local
    key = f.app.register_library(f.repo)
    with pytest.raises(Problem, match="Unknown library"):
        f.app.check_update(str(f.repo))
    first = upstream_change(f)
    preview = f.app.check_update(key)
    upstream_change(f)
    git(f.repo, "fetch", "-q")
    with pytest.raises(Problem, match="changed"):
        f.app.apply_update(preview["token"])
    assert git(f.repo, "rev-parse", "HEAD") != first
    git(f.repo, "commit", "--allow-empty", "-qm", "Local commit")
    result = f.app.check_update(key)
    assert result["ahead"] == 1 and result["behind"] == 2 and "token" not in result
    git(f.repo, "switch", "-q", "--detach")
    assert not f.app.deployments()["libraries"][0]["branch"]
    with pytest.raises(Problem, match="configured Git upstream"):
        f.app.check_update(key)


def test_refuse_ignored_collision_and_keep_hooks_disabled(local):
    f = local
    key = f.app.register_library(f.repo)
    marker = f.home / "hook"
    hook = f.repo / ".git/hooks/post-merge"
    hook.write_text(f"#!/bin/sh\ntouch '{marker}'\n")
    hook.chmod(0o755)
    (f.repo / ".git/info/exclude").write_text("local.txt\n")
    ignored = f.repo / "local.txt"
    ignored.write_text("original")
    upstream_change(f, f.project / "local.txt")
    with pytest.raises(Problem, match="fast-forward"):
        f.app.apply_update(f.app.check_update(key)["token"])
    assert ignored.read_text() == "original"
    ignored.unlink()
    f.app.apply_update(f.app.check_update(key)["token"])
    assert not marker.exists()


def test_no_remote_actions_on_scan_or_exposed_git_errors(local, tmp_path):
    f = local
    key = f.app.register_library(f.repo)
    secret = "embedded-secret"
    git(f.repo, "remote", "set-url", "origin", f"unsupported://{secret}@invalid")
    view = f.app.deployments()
    assert secret not in str(f.app.deployments()["libraries"]) and secret not in str(view)
    bridge = Bridge(f.app, lambda: None)
    result = bridge.invoke("check_update", [key])
    assert "Fetch failed" in result["error"] and secret not in str(result)
    assert "error" in bridge.invoke("check_update", [key, str(tmp_path)])


def test_library_preview_requires_a_current_registered_file(local):
    f = local
    key = f.app.register_library(f.repo)
    row = next(r for r in f.app.deployments()["rows"] if r["library"])
    read = f.app.library_text
    assert read(row["key"], row["sha256"]) == f.source_file.read_text()
    with pytest.raises(Problem, match="registered"):
        read(str(f.source_file), row["sha256"])
    f.source_file.write_text(f.source_file.read_text() + "new instructions")
    with pytest.raises(Problem, match="changed"):
        read(row["key"], row["sha256"])
    f.app.unregister_library(key)
    with pytest.raises(Problem, match="registered"):
        read(row["key"], row["sha256"])


def test_worktrees_have_independent_registrations(local, tmp_path):
    f = local
    alternate = tmp_path / "alternate"
    git(f.repo, "worktree", "add", "-q", "--detach", str(alternate))
    main = f.app.register_library(f.repo)
    other = f.app.register_library(alternate / "skills")
    view = f.app.deployments()
    assert {lib["id"]: lib["count"] for lib in view["libraries"]} == {main: 1, other: 1}
    assert {r["library"] for r in view["rows"] if r["library"]} == {main, other}
    f.app.unregister_library(main)
    (remaining,) = f.app.deployments()["libraries"]
    assert remaining["id"] == other and not remaining["upstream"]
