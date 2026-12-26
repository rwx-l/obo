from pathlib import Path

import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, Fixture


@pytest.fixture
def f(tmp_path, monkeypatch):
    home = tmp_path / "account"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("CODEX_HOME", raising=False)
    item = Fixture(tmp_path)
    monkeypatch.chdir(item.skills)
    try:
        yield item
    finally:
        item.app.close()


def test_first_launch_does_not_auto_register_project_skills(f):
    history = Path.home() / ".codex/sessions"
    history.mkdir(parents=True)
    preferred = f.project / ".agents/skills"
    skill = preferred / "deploy/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(f.path.read_bytes())
    assert "skills" not in f.app.settings()  # untracked
    f.git("add", ".agents")
    draft = f.app.settings()
    assert "personal" not in draft and "detected" not in draft
    assert draft["project"] == str(f.project)
    assert draft["source"] == str(history)
    assert "skills" not in draft and "scope" not in draft and not f.app.library_folders()
    assert not f.app.config and not f.app.profiles and not f.app.report
    assert f.app.db.execute("SELECT count(*) FROM sources").fetchone()[0] == 0
    skill.unlink()
    assert "skills" not in f.app.settings()


def test_legacy_scans_are_retired_without_registering_or_modifying_folders(f, tmp_path):
    f.setup()
    old = tmp_path / "shared"
    old.mkdir()
    (old / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.draft.update(personal=True, roots={"user": str(old)}, extra=[str(old)])
    f.app.configure(CONNECTION)
    f.app.close()
    f.app = App(f.home)
    for config in [f.app.settings(), f.app.config, *f.app.profiles.values()]:
        assert not {"personal", "roots", "extra"}.intersection(config)
    assert [s["absolute"] for s in f.app.catalog([])["skills"]] == [str(f.path)]
    assert f.app.library_folders() == [str(f.skills)]
    assert (old / "SKILL.md").read_bytes() == f.path.read_bytes()
    bridge = Bridge(f.app, lambda: str(old))
    for kind in ("user", "global", "plugins", "extra"):
        assert "error" in bridge.invoke("choose", [kind])
        assert "error" in bridge.invoke("restore_folder", [kind])
    assert "error" in bridge.invoke("configure", [CONNECTION, True])


def test_respect_codex_home_and_skip_invalid_paths(f, monkeypatch, tmp_path):
    (Path.home() / ".codex/sessions").mkdir(parents=True)
    custom = tmp_path / "separate"
    custom.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(custom))
    monkeypatch.chdir(Path.home())
    missing = f.app.settings()
    assert "project" not in missing and "source" not in missing
    assert not (custom / "sessions").exists()
    (custom / "sessions").symlink_to(f.home)
    assert "source" not in f.app.settings()
    (custom / "sessions").unlink()
    (custom / "sessions").symlink_to(f.source)
    draft = f.app.settings()
    assert draft["source"] == str(f.source)
    assert draft["history_hint"] == str(custom / "sessions")
    assert "scope" not in f.app.choose("project", f.project)
    assert f.app.configure(CONNECTION)["report"]["count"] == 3


def test_saved_choices_and_explicit_removal_win_across_restart(f):
    history = Path.home() / ".codex/sessions"
    history.mkdir(parents=True)
    f.app.settings()
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    f.app.close()
    f.app = App(f.home)
    saved = f.app.settings()
    assert saved["source"] == str(f.source) and "skills" not in saved
    assert "defaults" not in f.app.config and "detected" not in f.app.config
    with pytest.raises(Problem):
        f.app.restore_folder("skills")
    assert f.app.restore_folder("source")["source"] == str(history)
    assert f.app.settings() == saved  # cancelling a draft never updates the profile
    f.source.rename(f.source.with_name("moved"))
    assert f.app.info()["needs_setup"]
    assert f.app.settings()["missing"] == ["source"]
    assert f.app.config["source"] == str(f.source)
    with pytest.raises(Problem, match="unavailable"):
        f.app.configure(CONNECTION)
    f.app.restore_folder("source")
    assert not f.app.configure(CONNECTION)["needs_setup"]


def test_external_inspection_is_local_to_a_single_turn(f):
    f.setup()
    user = Path.home() / ".agents/skills"
    target = user / "reference/SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(f.path.read_bytes())
    before = f.app.db.total_changes
    with pytest.raises(Problem):
        f.app.catalog([], "", True)
    view = f.app.catalog([], f.refs[0], True)
    assert view["context"]["external"]
    (item,) = [s for s in view["skills"] if s.get("external")]
    assert item["absolute"] == str(target) and not item["registered"]
    assert "new" not in item and "previous" not in item
    assert f.app.read_source(item["id"], f.refs[0], True)["text"] == target.read_text()
    with pytest.raises(Problem):
        f.app.read_source(item["id"], f.refs[0])
    assert f.app.db.total_changes == before
    f.app.refresh()
    for ref in ("", *f.refs):
        assert all(s["absolute"] != str(target) for s in f.app.catalog([], ref)["skills"])
    assert all(r["absolute"] != str(target) for r in f.app.deployments()["rows"])
    assert not f.app.db.execute(
        "SELECT 1 FROM manifests WHERE instr(data, ?)", (str(target),)
    ).fetchone()


def test_linked_library_remains_read_only_until_registered(f):
    user = Path.home() / ".agents/skills"
    user.mkdir(parents=True)
    (user / "release").symlink_to(f.path.parent)
    f.app.choose("project", f.project)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    ref = f.app.search({})["items"][0]["ref"]
    assert not f.app.catalog([], ref)["skills"]
    (item,) = f.app.catalog([], ref, True)["skills"]
    assert not item["registered"] and not f.app.deployments()["links"]
    bridge = Bridge(f.app, lambda: str(f.project))
    key = bridge.invoke("register_observed", [item["id"], ref, True])["value"]
    assert f.app.skill(key)["name"] == "release"
    assert f.app.deployments()["links"]


def test_bridge_restore_cannot_introduce_paths(f):
    f.app.settings()
    bridge = Bridge(f.app, lambda: None)
    for action, args in [
        ("restore_folder", ["/"]),
        ("restore_folder", ["user", "/"]),
        ("choose", ["global", "/"]),
    ]:
        assert "error" in bridge.invoke(action, args)
    assert bridge.invoke("choose", ["source"]) == {"value": None}
    assert not f.app.config


def test_switch_to_broken_profile_keeps_current_index(f, tmp_path):
    f.setup()
    other = tmp_path / "other"
    other.mkdir()
    f.app.choose("project", other)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    f.project.rename(tmp_path / "moved")
    result = f.app.switch(str(f.project))
    assert result["draft"]["project"] == str(f.project)
    assert result["draft"]["missing"] == ["project"]
    assert f.app.config["project"] == str(other)
    assert not f.app.search({})["items"]
    (tmp_path / "moved").rename(f.project)
    assert f.app.configure(CONNECTION)["report"]["count"] == 3
