from pathlib import Path

import pytest

from obo.common import digest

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


def test_separate_copies_versions_and_working_bytes(local):
    f = local
    second = consumer(f, "second")
    folder = second / ".agents/skills"
    other = folder / "second/SKILL.md"
    other.parent.mkdir()
    other.write_bytes(f.path.read_bytes())
    copy = folder / "copy/SKILL.md"
    copy.parent.mkdir()
    copy.write_bytes(f.path.read_bytes())
    rows = f.app.deployments()["rows"]
    assert len(rows) == 2 and all(r["versions"] == 1 for r in rows)
    assert all(r["cells"][str(second)]["conflict"] for r in rows)
    assert len({r["key"] for r in rows}) == 2
    other.write_bytes(other.read_bytes() + b"\nLocal edit.\n")
    changed = {r["absolute"]: r for r in f.app.deployments()["rows"]}
    assert str(f.path) not in changed
    assert changed[str(copy)]["sha256"] == digest(copy.read_bytes())
    assert all(r["versions"] == 2 for r in changed.values())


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
    assert result["rows"] == []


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
