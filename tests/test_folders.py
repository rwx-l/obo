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


def test_first_launch_project_and_git_precedence(f):
    history = Path.home() / ".codex/sessions"
    history.mkdir(parents=True)
    preferred = f.project / ".agents/skills"
    skill = preferred / "deploy/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_bytes(f.path.read_bytes())
    assert f.app.settings()["skills"] == str(f.skills)  # untracked
    f.git("add", ".agents")
    draft = f.app.settings()
    assert draft["project"] == str(f.project)
    assert draft["source"] == str(history)
    assert draft["skills"] == str(preferred) and draft["scope"] == "project"
    assert draft["detected"]["global"] == str(history.parent)
    assert not f.app.config and not f.app.profiles and not f.app.report
    assert f.app.db.execute("SELECT count(*) FROM sources").fetchone()[0] == 0
    skill.unlink()
    assert f.app.settings()["skills"] == str(f.skills)


def test_native_skill_directory_selection_is_atomic_and_saved_per_project(f, tmp_path):
    f.setup()
    first = tmp_path / "one"
    second = tmp_path / "two"
    for folder in [first, second]:
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(f.path.read_bytes())
    selections = iter([None, [first, f.home], [second, first, second]])

    def pick(*, multiple):
        assert multiple
        return next(selections)

    bridge = Bridge(f.app, pick)
    assert bridge.invoke("choose", ["extra"]) == {"value": None}
    assert "error" in bridge.invoke("choose", ["extra", [str(first)]])
    assert "error" in bridge.invoke("choose", ["extra"])
    assert not f.app.draft.get("extra")
    assert bridge.invoke("choose", ["extra"])["value"]["extra"] == [str(first), str(second)]
    assert not f.app.config.get("extra")
    f.app.configure("project", CONNECTION)
    f.app.close()
    f.app = App(f.home)
    assert f.app.settings()["extra"] == [str(first), str(second)]
    assert len([s for s in f.app.catalog([])["skills"] if "Additional" in s["scopes"]]) == 2
    f.app.remove_folder("extra", 0)
    assert f.app.settings()["extra"] == [str(first), str(second)]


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
    assert draft["detected"]["global"] == str(custom)
    assert f.app.choose("project", f.project)["scope"] == "project"
    assert f.app.configure("project", CONNECTION)["report"]["count"] == 3


def test_saved_choices_and_explicit_removal_win_across_restart(f):
    history = Path.home() / ".codex/sessions"
    history.mkdir(parents=True)
    f.app.settings()
    f.app.choose("source", f.source)
    f.app.remove_folder("skills", 0)
    f.app.configure("", CONNECTION)
    f.app.close()
    f.app = App(f.home)
    saved = f.app.settings()
    assert saved["source"] == str(f.source) and saved["skills"] == ""
    assert "defaults" not in f.app.config and "detected" not in f.app.config
    assert f.app.restore_folder("skills")["skills"] == str(f.skills)
    assert f.app.restore_folder("source")["source"] == str(history)
    assert f.app.settings() == saved  # cancelling a draft never updates the profile
    f.source.rename(f.source.with_name("moved"))
    assert f.app.info()["needs_setup"]
    assert f.app.settings()["missing"] == ["source"]
    assert f.app.config["source"] == str(f.source)
    with pytest.raises(Problem, match="unavailable"):
        f.app.configure("", CONNECTION)
    f.app.restore_folder("source")
    assert not f.app.configure("", CONNECTION)["needs_setup"]


def test_personal_overrides_are_per_project_and_inventory_uses_them(f, tmp_path):
    default = Path.home() / ".agents/skills"
    default.mkdir(parents=True)
    alternate = tmp_path / "shared"
    target = alternate / "reference/SKILL.md"
    target.parent.mkdir(parents=True)
    target.write_bytes(f.path.read_bytes())
    f.app.settings()
    f.app.choose("source", f.source)
    f.app.choose("user", alternate)
    f.app.configure("project", CONNECTION, True)
    doc = next(s for s in f.app.catalog([])["skills"] if s["absolute"] == str(target))
    assert not doc["tracked"] and doc["scopes"] == ["User"]
    assert f.app.settings()["roots"]["user"] == str(alternate)
    assert f.app.restore_folder("user")["detected"]["user"] == str(default)
    assert f.app.config["roots"]["user"] == str(alternate)
    other = tmp_path / "other"
    other.mkdir()
    assert "roots" not in f.app.choose("project", other)
    assert f.app.choose("project", f.project)["roots"]["user"] == str(alternate)
    f.app.restore_folder("user")
    f.app.configure("project", CONNECTION, True)
    assert all(s["absolute"] != str(target) for s in f.app.catalog([])["skills"])


def test_linked_library_has_shared_scope_and_project_escape_is_ignored(f, tmp_path):
    other = tmp_path / "consumer"
    other.mkdir()
    (other / ".agents").mkdir()
    (other / ".agents/skills").symlink_to(f.skills)
    assert "skills" not in f.app.choose("project", other)
    user = Path.home() / ".agents/skills"
    user.mkdir(parents=True)
    (user / "release").symlink_to(f.path.parent)
    assert f.app.restore_folder("skills")["scope"] == "shared"
    assert f.app.draft["skills"] == str(f.skills)
    f.app.choose("source", f.source)
    f.app.configure("shared", CONNECTION, True)
    assert f.app.config["scope"] == "shared"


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
    f.app.configure("shared", CONNECTION)
    f.skills.rename(f.project / "old")
    result = f.app.switch(str(f.project))
    assert result["draft"]["project"] == str(f.project)
    assert result["draft"]["missing"] == ["skills"]
    assert f.app.config["project"] == str(other)
    assert not f.app.search({})["items"]
    f.app.remove_folder("skills", 0)
    assert f.app.configure("shared", CONNECTION)["report"]["count"] == 3


def test_replaced_personal_override_never_follows_new_target_or_fallback(f, tmp_path):
    default = Path.home() / ".agents/skills"
    override = tmp_path / "personal"
    substitute = tmp_path / "substitute"
    for root in (default, override, substitute):
        root.mkdir(parents=True)
        (root / "SKILL.md").write_bytes(f.path.read_bytes())
    f.app.settings()
    f.app.choose("source", f.source)
    f.app.choose("user", override)
    f.app.configure("project", CONNECTION, True)
    override.rename(tmp_path / "old")
    override.symlink_to(substitute)
    assert f.app.settings()["missing"] == ["user"]
    view = f.app.catalog([])
    assert str(override) in view["warnings"]
    assert all("User" not in item["scopes"] for item in view["skills"])
