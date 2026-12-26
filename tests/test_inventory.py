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
    f.setup()
    view = f.app.catalog(f.refs, f.refs[1])
    assert view["context"]["model"] == "test-model"
    assert view["context"]["cli"] == "0.172.0-alpha.2"
    docs = {s["absolute"]: s for s in f.app.catalog([], f.refs[0], True)["skills"]}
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
    assert skill["scopes"] == ["Registered", "User"] and skill["duplicate"]
    assert skill["repository"] == str(f.project)
    assert skill["commit"] == f.git("rev-parse", "HEAD").decode().strip()
    assert docs[str(plugin)]["scopes"] == ["Plugin cache"]
    assert docs[str(system)]["scopes"] == ["System"]
    assert docs[str(override)]["scopes"] == ["Directory"]
    for path in (local_skill, plugin, global_file):
        key = docs[str(path)]["id"]
        assert not docs[str(path)]["registered"]
        assert f.app.read_source(key, f.refs[0], True)["text"] == path.read_text()
        with pytest.raises(Problem):
            f.app.preview(f.refs, [], key, "standing")


def test_related_turns_require_evidence_for_the_selected_file(local):
    f = local
    f.path.write_text(
        "---\nname: kitted-python\n"
        "description: The rules for writing Python code and tests that work.\n---\nPython rules.\n"
    )
    f.file.write_text(
        f.file.read_text().replace(
            "Build the release SBOM.", "Use kitted-writing-tests to reproduce that failure."
        )
    )
    insert(f, 6, message(f"## Skills\n- kitted-python (file: {f.path})"))
    insert(f, 8, message("<skill><name>kitted-python</name><path>/other/SKILL.md</path>x</skill>"))
    f.setup()
    assert f.app.search({"q": "writing tests that"})["items"]
    assert not f.app.search({"related": {"id": f.key}})["items"]


def test_related_replies_follow_verified_links_once_and_filter_before_paging(local):
    f = local
    link = f.project / ".agents/skills/linked"
    link.parent.mkdir(parents=True)
    link.symlink_to(f.path.parent)
    read = entry(
        "event_msg", type="exec_command_end", command=["cat", str(link / "SKILL.md")], exit_code=0
    )
    insert(f, 7, read + read)
    reply = f.file.read_text().splitlines()[8] + "\n"
    with f.file.open("a") as stream:
        stream.write(reply + (read + reply) * 40)
    f.app.register_library(f.skills)
    for kind in ("project", "source"):
        f.app.choose(kind, getattr(f, kind))
    f.app.configure(CONNECTION)
    query = {"related": {"id": f.app.catalog([])["skills"][0]["id"]}}
    first = f.app.search(query)
    assert first["more"] and len(first["items"]) == 40
    last = f.app.search({**query, "offset": 40})
    assert not last["more"]
    (result,) = last["items"]
    assert result["line"] == 9
    assert result["signal"] == {"event": "File read", "line": 8, "via_alias": True}
    assert not f.app.search({**query, "q": "trivy missing"})["items"]
    link.unlink()
    assert not f.app.search(query)["items"]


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
    usage = f.app.skill(f.key, [request, f.refs[1]])["usage"]
    assert usage[request] == [{"line": 6, "event": "Listed"}]
    assert usage[f.refs[1]] == [*usage[request], {"line": 8, "event": "Skill block"}]
    related = f.app.search({"related": {"id": f.key}})["items"]
    assert [(t["ref"], t["signal"]) for t in related] == [(f.refs[1], usage[f.refs[1]][-1])]
    assert not f.app.search({"related": {"id": f.key}, "role": "user"})["items"]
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
    usage = f.app.skill(f.key, f.refs)["usage"]
    assert usage[f.refs[1]] == "Unknown"
    assert usage[f.refs[0]] == [
        {"line": 14, "event": "File read"},
        {"line": 15, "event": "File read"},
    ]
    assert not f.app.search({"related": {"id": f.key}})["items"]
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


def test_register_transcript_skill_requires_matching_native_selection(local, tmp_path):
    f = local
    external = write(tmp_path / "external/foo/SKILL.md", f.path.read_text())
    insert(
        f,
        7,
        entry("event_msg", type="exec_command_end", command=["cat", str(external)], exit_code=0),
    )
    f.setup()
    ref = f.refs[0]
    item = rows(f)[str(external)]
    assert item["missing"] and not item["registered"]
    args = [item["id"], ref, False]
    choices = iter([None, str(f.skills), str(external.parent)])
    bridge = Bridge(f.app, lambda: next(choices))
    assert "error" in bridge.invoke("register_observed", [*args, str(external.parent)])
    assert "error" in bridge.invoke(
        "register_observed", [item["id"], f.app.search({})["items"][-1]["ref"], False]
    )
    assert bridge.invoke("register_observed", args) == {"value": None}
    assert "error" in bridge.invoke("register_observed", args)
    assert f.app.library_folders() == [str(f.skills)]
    key = bridge.invoke("register_observed", args)["value"]
    current = rows(f)[str(external)]
    assert current["id"] == key and current["registered"] and current["events"] == item["events"]
    assert f.app.skill(key, [ref])["usage"][ref][0]["event"] == "File read"
    assert not (f.project / ".agents/skills/release").exists()
    assert "error" in bridge.invoke("register_observed", [key, ref, False])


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
    root = f.project / ".agents/skills"
    root.mkdir(parents=True)
    link = root / "release"
    link.symlink_to(f.path.parent)
    insert(
        f,
        7,
        message(
            f"<skills_instructions>\n- `r0` = `{root}`\n- release [r0]\n- older: (file: r0/older/SKILL.md)\n</skills_instructions>"
        ),
    )
    f.app.register_library(f.skills)
    for kind in ("project", "source"):
        f.app.choose(kind, getattr(f, kind))
    f.app.configure(CONNECTION)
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
    assert str(dest) not in docs and "events" not in docs[str(f.path)]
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
    (result,) = f.app.search({"related": {"id": f.key}})["items"]
    assert result["signal"] == {"event": "File read", "line": 9}
    assert b"PRIVATE-PAGE" not in (f.home / "private.sqlite").read_bytes()
