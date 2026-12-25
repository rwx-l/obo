import json
from pathlib import Path

import pytest

from obo.app import App
from obo.common import Problem, digest
from obo.desktop import Bridge

from .support import CONNECTION, Fixture


@pytest.fixture
def local(tmp_path, monkeypatch):
    home = tmp_path / "account"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("CODEX_HOME", str(home / "codex"))
    f = Fixture(tmp_path)
    (Path.home() / ".agents/skills").mkdir(parents=True)
    (Path.home() / "codex").mkdir()
    try:
        yield f
    finally:
        f.app.close()


def write(path, body):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(body)
    return path


def entry(kind, **p):
    return json.dumps({"type": kind, "payload": p}) + "\n"


def message(text):
    return entry(
        "response_item",
        type="message",
        role="developer",
        content=[{"type": "input_text", "text": text}],
    )


def insert(f, before, text):
    lines = f.file.read_text().splitlines(keepends=True)
    lines.insert(before - 1, text)
    f.file.write_text("".join(lines))


def enable(f):
    f.setup()
    f.app.configure("project", CONNECTION, True)


def rows(f, ref=None):
    return {s["absolute"]: s for s in f.app.catalog([], ref or f.refs[0])["skills"]}


def test_multiscope_aliases_overrides_and_only_explicit_targets(local):
    f = local
    nested = f.project / "service"
    other = f.project / "sibling"
    root = write(f.project / "AGENTS.md", "root")
    write(nested / "AGENTS.md", "ignored")
    override = write(nested / "AGENTS.override.md", "reread")
    write(other / "AGENTS.md", "irrelevant")
    global_file = write((Path.home() / "codex") / "AGENTS.md", "global")
    plugin = write(
        (Path.home() / "codex") / "plugins/cache/store/p/v1/skills/release/SKILL.md",
        f.path.read_text(),
    )
    system = write((Path.home() / "codex") / "skills/.system/system/SKILL.md", f.path.read_text())
    local_skill = write(nested / ".agents/skills/release/SKILL.md", f.path.read_text())
    ((Path.home() / ".agents/skills") / "linked").symlink_to(f.path.parent)
    insert(f, 7, entry("turn_context", cwd=str(nested), model="test-model"))
    enable(f)
    view = f.app.catalog(f.refs, f.refs[1])
    assert view["context"]["model"] == "test-model"
    assert view["context"]["cli"] == "0.172.0-alpha.2"
    docs = rows(f)
    assert {
        str(root),
        str(override),
        str(global_file),
        str(plugin),
        str(system),
        str(local_skill),
        str(f.path),
    } <= docs.keys()
    assert str(other / "AGENTS.md") not in docs
    assert str(nested / "AGENTS.md") not in docs
    assert str(override) not in rows(f, f.app.search({})["items"][-1]["ref"])
    skill = docs[str(f.path)]
    assert skill["aliases"] == [str((Path.home() / ".agents/skills") / "linked/SKILL.md")]
    assert skill["scopes"] == ["Project", "User"] and skill["duplicate"]
    assert skill["repository"] == str(f.project)
    assert skill["commit"] == f.git("rev-parse", "HEAD").decode().strip()
    assert docs[str(plugin)]["scopes"] == ["Plugin cache"]
    assert docs[str(system)]["scopes"] == ["System"]
    assert docs[str(override)]["scopes"] == ["Directory"]
    for path in (local_skill, plugin, global_file):
        key = docs[str(path)]["id"]
        assert not docs[str(path)]["tracked"]
        assert f.app.read_source(key, f.refs[0])["text"] == path.read_text()
        with pytest.raises(Problem):
            f.app.preview(f.refs, [], key, "standing")


def test_turn_cutoff_and_private_signals(local):
    f = local
    path = str(f.path)
    insert(
        f, 7, message(f"<skill>\n<name>release</name>\n<path>{path}</path>\nPRIVATE-BODY\n</skill>")
    )
    insert(
        f,
        6,
        message(
            f"# AGENTS.md instructions for Obo\n<INSTRUCTIONS>PRIVATE-GUIDANCE</INSTRUCTIONS>\n- release: test (file: {path})"
        ),
    )
    f.setup()
    turns = f.app.search({})["items"]
    request = turns[-1]["ref"]
    assert [e["event"] for e in rows(f, request)[path]["events"]] == ["Listed"]
    assert [e["event"] for e in rows(f, f.refs[1])[path]["events"]] == ["Listed", "Skill block"]
    assert f.app.catalog([], request)["context"]["guidance"][0]["line"] == 6
    assert not f.app.search({"q": "PRIVATE"})["items"]
    preview = f.preview()
    data = json.loads(preview["data"]["messages"][1]["content"])
    assert data["evidence"][0]["source_signals"][-1] == {"line": 8, "event": "Skill block"}
    assert path not in json.dumps(preview) and "PRIVATE-" not in json.dumps(preview)
    assert b"PRIVATE-" not in (f.home / "private.sqlite").read_bytes()


def test_tool_success_and_rejected_reads(local):
    f = local
    command = ["/bin/bash", "-lc", "cat skills/release/SKILL.md"]

    def run(code, cmd):
        return entry(
            "event_msg", type="exec_command_end", exit_code=code, command=cmd, cwd=str(f.project)
        )

    def call(name):
        return entry(
            "response_item",
            type="function_call",
            name="exec_command",
            call_id=name,
            arguments=json.dumps({"cmd": "cat " + str(f.path)}),
        )

    def result(name, code):
        return entry(
            "response_item",
            type="function_call_output",
            call_id=name,
            output=f"Process exited with code {code}\nOutput:\nSECRET-OUTPUT",
        )

    insert(
        f,
        7,
        run(1, command)
        + run(0, ["echo", str(f.path)])
        + call("bad")
        + result("bad", 1)
        + call("ok"),
    )
    insert(f, 14, result("ok", 0) + run(0, command))
    f.setup()
    assert "events" not in rows(f, f.refs[1])[str(f.path)]
    assert [e["event"] for e in rows(f)[str(f.path)]["events"]] == ["File read", "File read"]
    assert b"SECRET-OUTPUT" not in (f.home / "private.sqlite").read_bytes()


def test_ignore_prompt_mentions_and_never_follow_transcript_paths(local, tmp_path):
    f = local
    outside = write(tmp_path / "outside/SKILL.md", f.path.read_text() + "private")
    link = f.project / ".agents/skills/outside"
    link.parent.mkdir(parents=True)
    link.symlink_to(outside.parent)
    insert(
        f, 7, message(f"Try cat {f.path}") + message(f"## Skills\n- lost: lost (file: {outside})")
    )
    f.setup()
    doc = rows(f)[str(outside)]
    assert doc["missing"] and doc["scopes"] == ["Transcript"]
    assert "events" not in rows(f)[str(f.path)]
    assert str(link) in f.app.catalog(f.refs)["warnings"]
    bridge = Bridge(f.app, lambda: None)
    for key in (str(outside), doc["id"]):
        assert "error" in bridge.invoke("read_source", [key, f.refs[0]])
    assert "error" in bridge.invoke("assess", [doc["id"], "bogus", "Followed"])


def test_snapshot_immutable_rebuild_and_removal(local):
    f = local
    rules = write(f.project / "AGENTS.md", "original")
    f.setup()
    old = f.path.read_bytes()
    before = rows(f)[str(f.path)]
    f.app.assess(f.key, f.refs[0], "Violated")
    f.path.write_bytes(old + b"another rule")
    rules.unlink()
    new = write(f.project / ".agents/skills/new/SKILL.md", f.path.read_text())
    f.app.refresh(True)
    f.app.close()
    f.app = App(f.home)
    docs = rows(f)
    assert docs[str(rules)]["missing"]
    assert docs[str(f.path)]["previous"]["sha256"] == digest(old) == before["sha256"]
    assert docs[str(f.path)]["sha256"] != digest(old)
    assert docs[str(new)]["new"]
    assert docs[str(f.path)]["assessment"] == "Violated"
    assert rows(f, f.refs[1])[str(f.path)]["assessment"] == "Unknown"
    with pytest.raises(Problem):
        f.app.assess(f.key, f.refs[0], "Assume")
    f.app.delete("DELETE")
    for table in ("observations", "assessments", "manifests"):
        assert not f.app.db.execute(f"SELECT * FROM {table}").fetchall()


def test_inventory_without_review_folder_and_custom_plugin(local, tmp_path):
    f = local
    extra = write(tmp_path / "custom/foo/SKILL.md", f.path.read_text())
    for kind, path in [
        ("project", f.project),
        ("source", f.source),
        ("extra", extra.parent.parent),
    ]:
        f.app.choose(kind, path)
    f.app.remove_folder("skills", 0)
    f.app.configure("", CONNECTION, True)
    doc = f.app.catalog([])["skills"][0]
    assert doc["scopes"] == ["Additional"]
    with pytest.raises(Problem):
        f.app.skill(doc["id"])
    f.app.remove_folder("extra", 0)
    f.app.configure("", CONNECTION, False)
    assert not f.app.catalog([])["skills"]


def test_reindex_preexisting_database_and_invalidate_mixed_session(local):
    f = local
    f.setup()
    with f.app.db:
        f.app.db.execute("DROP TABLE instruction_events")
    f.app.close()
    f.app = App(f.home)
    assert f.app.refresh()["report"]["count"] == 3
    assert f.app.catalog(f.refs)["context"]["cwd"] == str(f.project)
    with f.file.open("a") as stream:
        stream.write(entry("turn_context", cwd="/unrelated"))
    assert f.app.refresh()["report"]["count"] == 0
    assert not f.app.db.execute("SELECT * FROM instruction_events").fetchall()
    with pytest.raises(Problem):
        f.app.catalog([], f.refs[0])


def test_compact_listing_current_and_retargeted_symlink(local, tmp_path):
    f = local
    root = Path.home() / ".agents/skills"
    link = root / "release"
    link.symlink_to(f.path.parent)
    insert(
        f,
        7,
        message(
            f"<skills_instructions>\n- `r0` = `{root}`\n- release [r0]\n- older: (file: r0/older/SKILL.md)\n</skills_instructions>"
        ),
    )
    for kind in ("project", "source", "skills"):
        f.app.choose(kind, getattr(f, kind))
    f.app.configure("project", CONNECTION, True)
    f.refs = [t["ref"] for t in f.app.search({})["items"][:2]]
    docs = rows(f)
    f.key = docs[str(f.path)]["id"]
    assert docs[str(f.path)]["events"][0]["event"] == "Listed"
    assert docs[str(root / "older/SKILL.md")]["missing"]
    preview = f.preview()
    assert "via_alias" in preview["data"]["messages"][1]["content"]
    link.unlink()
    dest = write(tmp_path / "kit/release/SKILL.md", f.path.read_text())
    link.symlink_to(dest.parent)
    docs = rows(f)
    assert "events" not in docs[str(dest)] and "events" not in docs[str(f.path)]
    assert docs[str(link / "SKILL.md")]["missing"]
    with pytest.raises(Problem, match="Source evidence"):
        f.app.analyse(preview["token"])
    assert not f.calls


def test_skill_tool_page_requires_matching_call(local):
    f = local
    data = json.dumps(
        {
            "contents": "PRIVATE-PAGE",
            "resource": "skill://release/SKILL.md",
            "skill_root": str(f.path.parent),
        }
    )
    insert(
        f,
        7,
        entry("response_item", type="function_call_output", call_id="invalid", output=data)
        + entry(
            "response_item", type="function_call", call_id="read-1", name="read", namespace="skills"
        )
        + entry("response_item", type="function_call_output", call_id="read-1", output=data),
    )
    f.setup()
    assert rows(f)[str(f.path)]["events"] == [
        {"path": str(f.path), "event": "File read", "line": 9}
    ]
    assert b"PRIVATE-PAGE" not in (f.home / "private.sqlite").read_bytes()
