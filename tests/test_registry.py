import pytest

from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, NEW, OLD, Fixture, conversation


@pytest.fixture
def active(tmp_path):
    f = Fixture(tmp_path)
    f.app.choose("project", f.project)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    f.refs = [t["ref"] for t in f.app.search({})["items"][:2]]
    try:
        yield f
    finally:
        f.app.close()


def test_only_registered_sources_can_be_improved(active):
    f = active
    assert not f.app.catalog([])["skills"]
    key = f.app.register_library(f.project)
    (source,) = f.app.catalog([])["skills"]
    assert source["registered"] and source["absolute"] == str(f.path)
    f.key = source["id"]
    rid = f.accept()
    f.app.unregister_library(key)
    with pytest.raises(Problem):
        f.app.change(rid)
    assert OLD in f.path.read_text()
    assert not f.app.deployments()["links"]


def test_directory_review_deploy_and_undo_alongside_git(active, tmp_path):
    f = active
    f.app.register_library(f.project)
    local = tmp_path / "local"
    copy = local / "sub/release/SKILL.md"
    copy.parent.mkdir(parents=True)
    copy.write_bytes(f.path.read_bytes())
    bridge = Bridge(f.app, lambda **kwargs: [str(local)])
    assert "error" in bridge.invoke("register_directories", [[str(local)]])
    result = bridge.invoke("register_directories", [])
    assert "value" in result, result
    sources = f.app.catalog([])["skills"]
    assert {s["absolute"] for s in sources if s["registered"]} == {str(copy), str(f.path)}
    f.key = next(s["id"] for s in sources if s["absolute"] == str(copy))
    link = next(link for link in f.app.deployments()["links"] if link["source"] == str(copy.parent))
    token = f.app.preview_link(link["key"], "install", link["sha256"])["token"]
    f.app.apply_link(token)
    installed = f.project / ".agents/skills/release/SKILL.md"
    assert installed.resolve() == copy
    rid = f.accept()
    f.app.change(rid)
    assert NEW in installed.read_text() and OLD in f.path.read_text()
    f.app.change(rid, True)
    assert installed.read_bytes() == f.path.read_bytes()


def test_project_can_deploy_its_registered_skills_but_not_read_only_folders(active):
    f = active
    conversation(f, "unregistered", skill=f.path)
    f.app.refresh()
    ref = next(
        t["ref"]
        for t in f.app.search({})["items"]
        if t["session"] == "unregistered" and t["role"] == "assistant"
    )
    (doc,) = f.app.catalog([], ref)["skills"]
    assert not doc["registered"] and not f.app.deployments()["links"]
    with pytest.raises(Problem):
        f.app.preview(f.refs, [], doc["id"], "standing")
    f.app.register_library(f.project)
    (link,) = f.app.deployments()["links"]
    token = f.app.preview_link(link["key"], "install", link["sha256"])["token"]
    f.app.apply_link(token)
    assert (f.project / ".agents/skills/release").resolve() == f.path.parent


def test_upgrade_requires_registration_before_undoing_an_old_project_edit(active):
    import json

    from obo.app import App, binding

    f = active
    key = f.app.register_library(f.project)
    f.key = f.app.catalog([])["skills"][0]["id"]
    rid = f.accept()
    f.app.change(rid)
    f.app.unregister_library(key)
    review = f.app.get(rid)
    review["target"].pop("library")
    review["target"].pop("identity")
    review["target"]["scope"] = "project"
    review["acceptance"] = binding(review)
    f.app.save(review)
    old = {**f.app.config, "skills": str(f.skills), "scope": "project"}
    with f.app.db:
        f.app.db.execute("UPDATE settings SET value=? WHERE key='active'", (json.dumps(old),))
        f.app.db.execute("ALTER TABLE libraries DROP COLUMN kind")
    f.app.close()
    f.app = App(f.home)
    assert f.app.settings()["previous_folder"] == str(f.skills)
    assert not f.app.library_folders()
    with pytest.raises(Problem):
        f.app.change(rid, True)
    assert NEW in f.path.read_text()
    f.app.register_library(f.skills)
    f.app.change(rid, True)
    assert OLD in f.path.read_text()


def test_directory_registration_is_atomic_and_never_follows_child_links(active, tmp_path):
    f = active
    root = tmp_path / "collection"
    root.mkdir()
    copy = root / "regular"
    copy.mkdir()
    (copy / "SKILL.md").write_bytes(f.path.read_bytes())
    (root / "linked").symlink_to(f.path.parent)
    broken = root / "file-link"
    broken.mkdir()
    (broken / "SKILL.md").symlink_to(f.path)
    bad = tmp_path / "empty"
    bad.mkdir()
    with pytest.raises(Problem, match="SKILL.md"):
        f.app.register_directories([root, bad])
    assert not f.app.library_folders()
    (key,) = f.app.register_directories([root])
    with pytest.raises(Problem, match="Git"):
        f.app.check_update(key)
    (item,) = f.app.catalog([])["skills"]
    assert item["absolute"] == str(copy / "SKILL.md")
    f.key = item["id"]
    rid = f.accept()
    (link,) = f.app.deployments()["links"]
    token = f.app.preview_link(link["key"], "install", link["sha256"])["token"]
    root.rename(tmp_path / "old")
    copy.mkdir(parents=True)
    (copy / "SKILL.md").write_bytes(f.path.read_bytes())
    with pytest.raises(Problem):
        f.app.change(rid)
    with pytest.raises(Problem):
        f.app.apply_link(token)
    assert not (f.project / ".agents/skills/release").is_symlink()
    assert OLD in (copy / "SKILL.md").read_text()
