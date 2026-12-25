import subprocess

import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, Fixture


def git(root, *args):
    return (
        subprocess.check_output(
            [
                "git",
                "-C",
                root,
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.invalid",
                *args,
            ]
        )
        .decode()
        .strip()
    )


def project(f, name):
    root = f.home.parent / name
    root.mkdir()
    git(root, "init", "-q")
    f.app.choose("project", root)
    f.app.choose("source", f.source)
    f.app.remove_folder("skills", 0)
    f.app.configure("", CONNECTION)
    return root


class LibraryFixture(Fixture):
    def __init__(self, root):
        super().__init__(root)
        self.setup()
        self.repo = root / "agent-kit"
        git(root, "clone", "-q", str(self.project), str(self.repo))
        self.source_file = self.repo / "skills/release/SKILL.md"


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
