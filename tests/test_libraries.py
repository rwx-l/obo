import pytest

from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import LibraryFixture, git, local_ssh, project, upstream_change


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


def test_local_picker_detects_git_and_plain_folders_in_one_batch(local, tmp_path):
    folder = tmp_path / "standalone"
    folder.mkdir()
    (folder / "SKILL.md").write_bytes(local.path.read_bytes())
    empty = tmp_path / "zzz-empty"
    empty.mkdir()
    picks = [local.repo, folder, empty]
    bridge = Bridge(local.app, lambda *, multiple: picks if multiple else pytest.fail())
    assert "error" in bridge.invoke("register_directories", [])
    assert not local.app.library_folders()
    picks.pop()
    result = bridge.invoke("register_directories", [])
    assert len(result["value"]) == 2
    sources = local.app.deployments()["libraries"]
    assert {s["folder"]: s["kind"] for s in sources} == {
        str(local.repo / "skills"): "git",
        str(folder): "directory",
    }


@pytest.mark.parametrize(
    ("url", "provider", "label"),
    [
        ("https://github.com/org/repo.git", "github", "org/repo"),
        ("git@github.com:org/repo.git", "github", "org/repo"),
        ("ssh://git@github.com:22/org/repo.git", "github", "org/repo"),
        ("ssh://git@gitlab.com/org/group/repo.git", "gitlab", "org/group/repo"),
        ("https://git.example.com:8443/team/repo", "git", "git.example.com:8443/team/repo"),
        ("git@github.com.example.org:team/repo.git", "git", "github.com.example.org/team/repo"),
    ],
)
def test_registered_git_identity_comes_from_local_remote_config(local, url, provider, label):
    local.app.register_library(local.repo)
    git(local.repo, "remote", "set-url", "origin", url)
    for sources in [local.app.library_sources(), local.app.deployments()["libraries"]]:
        (source,) = sources
        assert (source["provider"], source["label"], source["url"]) == (provider, label, url)
        assert source["branch"] and source["head"] == git(local.repo, "rev-parse", "HEAD")


def test_open_actions_only_use_verified_sources_and_never_show_credentials(local, monkeypatch):
    opened = []
    monkeypatch.setattr("obo.desktop.open_uri", opened.append)
    bridge = Bridge(local.app, lambda: None)
    key = local.app.register_library(local.repo)
    git(local.repo, "remote", "set-url", "origin", "git@github.com:org/project.git")
    bridge.invoke("open_library", [key, "repository"])
    bridge.invoke("open_library", [key, "folder"])
    assert opened == ["https://github.com/org/project", (local.repo / "skills").as_uri()]
    git(local.repo, "remote", "set-url", "origin", "https://token:secret@github.com/org/project")
    assert "secret" not in str(local.app.library_sources())
    assert "secret" not in str(local.app.deployments())
    assert "error" in bridge.invoke("open_library", [key, "repository"])
    assert "error" in bridge.invoke("open_library", [key, "https://example.org"])
    local.app.unregister_library(key)
    assert "error" in bridge.invoke("open_library", [key, "folder"])
    assert len(opened) == 2


@pytest.mark.parametrize(
    "path",
    [
        "docs/cli",
        "packs/team/tools",
        "org/repo/..",
        "org/.private",
        "owner",
        "org/repo/skill/extra",
        "org/repo?token=secret",
    ],
)
def test_invalid_listing_cannot_be_treated_as_a_clone_url(local, path):
    bridge = Bridge(local.app, lambda: pytest.fail("Unexpected folder chooser"))
    result = bridge.invoke("preview_clone_at", ["https://skills.sh/" + path])
    assert "error" in result and "secret" not in result["error"]


@pytest.mark.parametrize(
    "link",
    [
        "https://skills.sh/example/toolkit",
        "https://www.skills.sh/example/toolkit/release/",
        "skills.sh/example/toolkit/release",
    ],
)
def test_skills_listing_previews_github_and_keeps_attribution(local, tmp_path, monkeypatch, link):
    # Route GitHub through the fixture SSH server. No network or package installation.
    local_ssh(monkeypatch, local.project)
    (tmp_path / "account").mkdir()
    git(
        tmp_path,
        "config",
        "--global",
        "url.git@example.invalid:team/.insteadOf",
        "https://github.com/example/",
    )
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    plan = local.app.preview_clone(link)
    assert plan["destination"].endswith("/repos/toolkit")
    assert plan["url"] == "https://github.com/example/toolkit.git"
    assert plan["label"] == "example/toolkit" and plan["via"] == "skills.sh"
    local.app.apply_clone(plan["token"])
    local.app.close()
    local.app = App(local.home)
    for sources in (local.app.library_sources(), local.app.deployments()["libraries"]):
        (source,) = sources
        assert source["provider"] == "github" and source["via"] == "skills.sh"
        assert source["url"] == plan["url"] and source["label"] == plan["label"]
    git(plan["destination"], "remote", "set-url", "origin", "https://github.com/new/other")
    assert not local.app.library_sources()[0].get("via")


@pytest.mark.parametrize("data_home", [None, "absolute", "relative"])
def test_default_clone_creates_parent_only_on_confirmation(local, tmp_path, monkeypatch, data_home):
    expected = tmp_path / "account/.local/share"
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    if data_home == "absolute":
        expected = tmp_path / "custom data"
        monkeypatch.setenv("XDG_DATA_HOME", str(expected))
    elif data_home:
        monkeypatch.setenv("XDG_DATA_HOME", data_home)
    parent = expected / "obo/repos"
    url = local_ssh(monkeypatch, local.project)
    bridge = Bridge(local.app, lambda: pytest.fail("Unexpected folder chooser"))
    plan = bridge.invoke("preview_clone", [url])["value"]
    assert plan["destination"] == str(parent / "toolkit")
    bridge.invoke("cancel_clone", [])
    assert not expected.exists()
    plan = bridge.invoke("preview_clone", [url])["value"]
    assert Bridge(local.app, lambda: None).invoke("preview_clone_at", [url]) == {"value": None}
    assert "value" in bridge.invoke("apply_clone", [plan["token"]])
    assert local.app.library_folders() == [str(parent / "toolkit/skills")]
    assert "already exists" in bridge.invoke("preview_clone", [url])["error"]


def test_default_clone_rejects_private_state_and_changed_parent(local, tmp_path, monkeypatch):
    url = local_ssh(monkeypatch, local.project)
    bridge = Bridge(local.app, lambda: pytest.fail("Unexpected folder chooser"))
    monkeypatch.setenv("XDG_DATA_HOME", str(local.home))
    assert "private state" in bridge.invoke("preview_clone", [url])["error"]
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    plan = bridge.invoke("preview_clone", [url])["value"]
    (tmp_path / "obo").symlink_to(local.home)
    assert "changed" in bridge.invoke("apply_clone", [plan["token"]])["error"]
    assert not (local.home / "repos").exists() and not local.app.library_folders()


def test_changing_location_invalidates_previous_preview(local, tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    url = "https://example.org/team/toolkit.git"
    bridge = Bridge(local.app, lambda: str(tmp_path))
    first = bridge.invoke("preview_clone", [url])["value"]
    other = bridge.invoke("preview_clone_at", [url])["value"]
    assert other["destination"] == str(tmp_path / "toolkit")
    assert "expired" in bridge.invoke("apply_clone", [first["token"]])["error"]


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/team/toolkit.git",
        "git@example.org:team/toolkit.git",
        "ssh://git@example.org:2222/team/toolkit/",
    ],
)
def test_preview_repository_uses_native_parent_and_cancel_writes_nothing(local, tmp_path, url):
    parent = tmp_path / "repos"
    parent.mkdir()
    bridge = Bridge(local.app, lambda: str(parent))
    assert "error" in bridge.invoke("preview_clone_at", [url, str(parent)])
    assert Bridge(local.app, lambda: None).invoke("preview_clone_at", [url]) == {"value": None}
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    assert plan["destination"] == str(parent / "toolkit")
    assert bridge.invoke("cancel_clone", []) == {"value": None}
    assert "expired" in bridge.invoke("apply_clone", [plan["token"]])["error"]
    assert not list(parent.iterdir()) and not local.app.library_folders()


def test_clone_can_use_parent_of_private_state_but_never_write_inside_it(local):
    url = "https://example.org/team/toolkit"
    parent = local.home.parent
    bridge = Bridge(local.app, lambda: str(parent))
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    assert plan["destination"] == str(parent / "toolkit")
    private = Bridge(local.app, lambda: str(local.home))
    assert "private state" in private.invoke("preview_clone_at", [url])["error"]
    assert not (local.home / "toolkit").exists()


def test_clone_rejects_existing_destinations_even_if_created_after_preview(local, tmp_path):
    parent = tmp_path / "repos"
    parent.mkdir()
    bridge = Bridge(local.app, lambda: str(parent))
    url = "https://example.invalid/team/toolkit"
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    target = parent / "toolkit"
    target.mkdir()
    assert "already exists" in bridge.invoke("apply_clone", [plan["token"]])["error"]
    assert not list(target.iterdir())
    target.rmdir()
    target.symlink_to(local.repo)
    assert "already exists" in bridge.invoke("preview_clone_at", [url])["error"]
    assert target.is_symlink() and not local.app.library_folders()


@pytest.mark.parametrize(
    "url",
    [
        "https://user:secret@example.org/team/repo",
        "https://example.org/team/repo?access_token=secret",
        "http://example.org/team/repo",
        "file:///home/me/repo",
        "ext::other",
        "--upload-pack=other",
        "git@example.org:team/../repo.git",
        "ssh://git@example.org:99999/team/repo.git",
        "https://example.org/team/.git",
        "https://example.org/team/repo.git\n",
    ],
)
def test_invalid_repository_urls_rejected_before_choosing_a_folder(local, url):
    bridge = Bridge(local.app, lambda: pytest.fail("Unexpected folder chooser"))
    error = bridge.invoke("preview_clone_at", [url])["error"]
    assert "HTTPS or SSH" in error and "secret" not in error


def test_failed_clone_can_retry_in_the_same_location(local, tmp_path, monkeypatch):
    url = local_ssh(monkeypatch, tmp_path / "missing")
    parent = tmp_path / "repos"
    parent.mkdir()
    bridge = Bridge(local.app, lambda: str(parent))
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    assert "Clone failed" in bridge.invoke("apply_clone", [plan["token"]])["error"]
    assert not list(parent.iterdir()) and not local.app.library_folders()
    assert "token" in bridge.invoke("preview_clone_at", [url])["value"]


def test_clone_reports_unregistered_checkout_when_no_valid_skills(local, tmp_path, monkeypatch):
    local.path.write_text("invalid")
    upstream_change(local)
    url = local_ssh(monkeypatch, local.project)
    parent = tmp_path / "repos"
    parent.mkdir()
    bridge = Bridge(local.app, lambda: str(parent))
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    error = bridge.invoke("apply_clone", [plan["token"]])["error"]
    assert plan["destination"] in error and "SKILL.md" in error
    assert (parent / "toolkit/.git").is_dir() and not local.app.library_folders()


def test_confirm_clones_and_registers_a_shared_library_without_installing(
    local, tmp_path, monkeypatch
):
    url = local_ssh(monkeypatch, local.project)
    project(local, "consumer")
    parent = tmp_path / "my repositories"
    parent.mkdir()
    checkout = parent / "toolkit"
    bridge = Bridge(local.app, lambda: str(parent))
    plan = bridge.invoke("preview_clone_at", [url])["value"]
    assert not checkout.exists()
    result = bridge.invoke("apply_clone", [plan["token"]])
    assert "error" not in result
    (lib,) = local.app.deployments()["libraries"]
    assert lib["id"] == result["value"] and lib["count"] == 1
    assert lib["folder"] == str(checkout / "skills")
    assert git(checkout, "remote", "get-url", "origin") == url
    assert local.app.check_update(lib["id"])["reason"] == "Already up to date."
    assert local.app.catalog([])["skills"][0]["registered"]
    assert "expired" in bridge.invoke("apply_clone", [plan["token"]])["error"]


def test_register_once_same_library_across_existing_and_future_projects(local):
    f = local
    first = project(f, "one")
    bridge = Bridge(f.app, lambda: str(f.repo))
    before = f.app.info()
    key = bridge.invoke("register_library", [])["value"]
    assert f.app.info() == before and f.app.catalog([])["skills"][0]["registered"]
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
    assert f.app.catalog([])["skills"][0]["scopes"] == ["Registered", "Project"]
    assert f.app.catalog([])["skills"][0]["registered"]
    assert "skills" not in f.app.config
    f.app.close()
    f.app = App(f.home, f.fake)
    second = project(f, "two")
    assert f.app.catalog([])["skills"][0]["registered"]
    link(f)
    matrix = f.app.deployments()
    row = next(r for r in matrix["rows"] if r["library"])
    assert row["coverage"] == 2 and set(row["cells"]) == {str(first), str(second)}
    assert all("extra" not in cfg for cfg in f.app.profiles.values())
    f.app.switch(str(f.project))
    assert f.app.skill(row["review"])["path"] == "release/SKILL.md"
    assert "scope" not in f.app.config and not f.calls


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
    (skill,) = f.app.catalog([])["skills"]
    assert skill["absolute"] == str(f.source_file) and not skill["aliases"]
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
