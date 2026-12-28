import json
import stat
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from obo import model, skills
from obo.app import App
from obo.common import Problem
from obo.desktop import Bridge

from .support import CONNECTION, NEW, OLD, Fixture

if sys.version_info >= (3, 14):
    from compression import zstd
else:
    from backports import zstd


@pytest.fixture
def f(tmp_path):
    fixture = Fixture(tmp_path)
    fixture.setup()
    try:
        yield fixture
    finally:
        fixture.app.close()


def event(text, kind="UserMessage", stamp="2026-12-02T00:00:00Z"):
    item = {"id": "more", "type": kind, "content": [{"type": "text", "text": text}]}
    return (
        json.dumps(
            {
                "timestamp": stamp,
                "type": "event_msg",
                "payload": {"type": "item_completed", "item": item},
            }
        )
        + "\n"
    )


def append(f, text):
    with f.file.open("a") as stream:
        stream.write(text)


def matches(f, query="", **kwargs):
    return f.app.search({"q": query, **kwargs})["items"]


def test_refresh_and_search(f):
    original = f.file.read_bytes()
    f.app.refresh()
    assert len(matches(f)) == 3 and original == f.file.read_bytes()
    assert [t["native"] for t in matches(f, '"release SBOM"')] == ["request"]
    assert len(matches(f, "spdx-json")) == 1
    assert len(matches(f, "--format", literal=True)) == 1
    assert (
        len(matches(f, role="user", after="2026-12-01", before="2026-12-01", session="release"))
        == 2
    )
    assert not matches(f, "injected-config") and not matches(f, session="other")
    assert not matches(f, after="2026-12-02")
    assert f.app.db.execute("SELECT body FROM words LIMIT 1").fetchone()[0] is None
    assert b"Build the release SBOM." not in (f.home / "private.sqlite").read_bytes()
    assert stat.S_IMODE(f.home.stat().st_mode) == 0o700
    assert f.app.catalog(f.refs)["skills"][0]["matched"]


def test_zstd_rollout_search_and_evidence(f):
    archive = f.source / "2026/09/18/rollout.jsonl.zst"
    archive.parent.mkdir(parents=True)
    compressed = zstd.compress(f.file.read_bytes())
    archive.write_bytes(compressed)
    f.file.unlink()

    report = f.app.refresh()["report"]
    assert not report["notes"]
    assert report["count"] == 3
    (command,) = matches(f, "spdx-json")
    assert command["path"] == "2026/09/18/rollout.jsonl.zst"
    assert matches(f, "--format", literal=True) == [command]
    assert [t["native"] for t in f.app.context(command["ref"])] == [
        "request",
        "command",
        "correction",
    ]
    assert f.app.evidence([command["ref"]])[0]["text"] == OLD
    context = f.app.catalog([command["ref"]])["context"]
    assert context["path"] == command["path"]
    assert context["cwd"] == str(f.project)
    assert context["observed"]
    assert archive.read_bytes() == compressed


def test_zstd_guardian_review_is_not_a_user_conversation(f):
    lines = f.file.read_bytes().splitlines(keepends=True)
    header = json.loads(lines[0])
    header["payload"].update(
        thread_source="guardian_review", session_id="parent", parent_thread_id="parent"
    )
    lines[0] = json.dumps(header).encode() + b"\n"
    (f.source / "guardian.jsonl.zst").write_bytes(zstd.compress(b"".join(lines)))
    assert f.app.refresh()["report"]["notes"] == {"Internal Codex approval review": 1}
    assert len(matches(f)) == 3


def test_zstd_refresh_after_append_rewrite_and_corruption(f):
    archive = f.source / "rollout.jsonl.zst"
    original = zstd.compress(f.file.read_bytes())
    archive.write_bytes(original)
    f.file.unlink()
    f.app.refresh()
    (command,) = matches(f, "spdx-json")

    with archive.open("ab") as stream:
        stream.write(zstd.compress(event("additional").encode()))
    assert f.app.refresh()["report"]["count"] == 4
    assert matches(f, "spdx-json") == [command]
    archive.write_bytes(original)
    assert f.app.refresh()["report"]["count"] == 3
    assert not matches(f, "additional")

    archive.write_bytes(b"bad frame")
    with pytest.raises(Problem, match="Evidence changed"):
        f.app.evidence([command["ref"]])
    assert f.app.refresh()["report"]["notes"] == {"Unreadable or unsafe source": 1}
    assert not matches(f)


@pytest.mark.parametrize("suffix", [zstd.compress(b"more")[:-1], b"bad frame"])
def test_zstd_incomplete_or_corrupt_frame_drops_partial_results(f, suffix):
    data = zstd.compress(f.file.read_bytes().replace(b"session-release", b"second-session"))
    (f.source / "broken.jsonl.zst").write_bytes(data + suffix)
    report = f.app.refresh()["report"]
    assert report["notes"] == {"Unreadable or unsafe source": 1}
    assert report["count"] == 3
    assert not matches(f, session="second-session")


def test_partial_replacement_truncation_delete_unavailable(f):
    original = f.file.read_bytes()
    raw = event("A|B")
    append(f, raw[:-1])
    assert "Incomplete session" in f.app.refresh()["report"]["notes"]
    assert not matches(f, "A|B", literal=True)
    append(f, "\n")
    f.app.refresh()
    assert len(matches(f, "A|B", literal=True)) == 1
    append(f, raw)
    f.app.refresh()
    assert len(matches(f, "A|B", literal=True)) == 2
    f.file.write_bytes(original)
    f.app.refresh()
    assert not matches(f, "A|B", literal=True)
    temp = f.file.with_suffix(".tmp")
    temp.write_bytes(original.replace(b"spdx-json", b"other-fmt"))
    temp.replace(f.file)
    f.app.refresh()
    assert not matches(f, "spdx-json") and matches(f, "other-fmt")
    f.file.unlink()
    assert not f.app.refresh()["report"]["count"]
    f.source.rmdir()
    assert not f.app.refresh()["report"]["available"]


def test_scope_and_unsupported_records(f):
    copy = f.file.read_text()
    (f.source / "sibling.jsonl").write_text(copy.replace(str(f.project), str(f.project) + "2"))
    (f.source / "broken.jsonl").write_text("not-json\n")
    (f.source / "ambiguous.jsonl").write_text(event("unscoped"))
    (f.source / "compressed.jsonl.gz").write_bytes(b"ignored")
    (f.source / "link.jsonl").symlink_to(f.file)
    append(f, "bad json\n" + event("hidden", "Reasoning") + event("raw-tool", "CommandExecution"))
    report = f.app.refresh()["report"]
    assert report["count"] == 3
    assert {
        "Outside project",
        "Invalid project metadata",
        "Malformed records",
        "Missing session metadata",
        "Unsupported file format",
        "Unreadable or unsafe source",
    } <= report["notes"].keys()
    append(f, json.dumps({"type": "turn_context", "payload": {"cwd": "/elsewhere"}}) + "\n")
    assert not f.app.refresh()["report"]["count"]
    assert not matches(f, "spdx-json")


def test_registered_worktree(f, tmp_path):
    work = tmp_path / "checkout"
    f.git("worktree", "add", "--detach", "-q", str(work))
    f.file.write_text(f.file.read_text().replace(str(f.project), str(work)))
    assert not f.app.refresh()["report"]["count"]
    f.app.choose("worktree", work)
    f.app.configure(CONNECTION)
    assert len(matches(f)) == 3
    f.app.choose("worktree", f.source)
    with pytest.raises(Problem):
        f.app.configure(CONNECTION)


def test_legacy_event_only(f):
    meta = f.file.read_text().splitlines()[0]
    messages = [
        {
            "timestamp": "2026-12-02T00:00:00Z",
            "type": "event_msg",
            "payload": {"type": kind, "message": "hello"},
        }
        for kind in ("user_message", "agent_message")
    ]
    f.file.write_text(meta + "\n" + "".join(json.dumps(m) + "\n" for m in messages))
    f.app.refresh()
    assert {t["role"] for t in matches(f, "hello")} == {"assistant", "user"}


def test_cancel_scan_and_keep_using_database(f, monkeypatch):
    read = f.app.history.read

    def cancel(config, row):
        f.app.cancel.set()
        return read(config, row)

    with monkeypatch.context() as m:
        m.setattr(f.app.history, "read", cancel)
        assert f.app.search({"q": "unlikely", "literal": True})["cancelled"]
    assert len(matches(f)) == 3


def test_preview_and_local_exception(f):
    f.app.configure({"endpoint": "", "model": "", "secret": ""})
    assert len(matches(f)) == 3
    with pytest.raises(Problem, match="Configure"):
        f.preview()
    rid = f.preview("exception")["saved"]
    assert f.app.get(rid)["status"] == "exception"
    with pytest.raises(Problem):
        f.app.decide(rid, "accept")
    f.app.configure(CONNECTION)
    preview = f.preview()
    assert preview["data"]["model"] == "test" and "tools" not in preview["data"]
    assert preview["data"]["max_completion_tokens"] > 0
    f.app.discard()
    with pytest.raises(Problem):
        f.app.analyse(preview["token"])
    assert not f.calls


def test_diagnosis_only(f):
    rid = f.proposal("uncertain")
    r = f.app.get(rid)
    assert r["status"] == "needs_context" and "replacement" not in r["proposal"]
    with pytest.raises(Problem):
        f.app.decide(rid, "accept")
    f.path.write_text(f.path.read_text().replace(OLD, NEW))
    rid = f.proposal()
    assert f.app.get(rid)["status"] == "no_change"
    with pytest.raises(Problem):
        f.app.change(rid)


@pytest.mark.parametrize(
    "patch",
    [
        {"citations": ["invented"]},
        {"old": "not in skill"},
        {"old": "name: release"},
        {"old": "the"},
        {"file": "/tmp/forbidden"},
        {"decision": "run"},
        {"replacement": OLD},
        {"replacement": False},
        {"task": ""},
    ],
)
def test_bad_recommendation(f, patch):
    f.app.sender = lambda s, d: {**f.fake(s, d), **patch}
    preview = f.app.preview(f.refs, [f.refs[-1]], f.key, "standing")
    data = json.loads(preview["data"]["messages"][1]["content"])
    assert data["evidence"][1]["contrary"]
    with pytest.raises(Problem):
        f.app.analyse(preview["token"])
    with pytest.raises(Problem):
        f.app.analyse(preview["token"])
    assert len(f.calls) == 1 and not f.app.reviews() and OLD in f.path.read_text()


def test_accept_restart_rebuild_apply_undo(f):
    original = f.path.read_bytes().replace(b"\n", b"\r\n") + b"\r\nStaged change.\r\n"
    f.path.write_bytes(original)
    f.git("add", ".")
    original += b"An unrelated local edit."
    f.path.write_bytes(original)
    f.path.chmod(0o640)
    index = f.git("ls-files", "--stage")
    rid = f.accept()
    assert f.app.get(rid)["status"] == "accepted"
    f.app.close()
    f.app = App(f.home, f.fake)
    f.app.refresh(True)
    assert f.path.read_bytes() == original
    assert f.app.context(f.refs[0])[-1]["native"] == "correction"
    assert f.app.skill(f.key)["dirty"] and f.app.skill(f.key)["staged"]
    append(f, event("The check passed."))
    f.app.change(rid)
    assert f.path.read_bytes() == original.replace(b"spdx-json", b"cyclonedx")
    assert f.git("ls-files", "--stage") == index
    f.app.follow(rid, "worked", "", matches(f, "passed")[0]["ref"])
    assert f.app.get(rid)["outcome"] == "worked"
    f.app.change(rid, True)
    assert f.path.read_bytes() == original
    assert stat.S_IMODE(f.path.stat().st_mode) == 0o640 and f.git("ls-files", "--stage") == index


def test_revocation_reject_and_delete(f):
    rid = f.accept()
    f.app.decide(rid, "revise", NEW + " --quiet")
    assert f.app.get(rid)["acceptance"] is None
    with pytest.raises(Problem):
        f.app.change(rid)
    f.app.decide(rid, "reject", "Keep the original output.")
    assert f.app.get(rid)["status"] == "rejected"
    with pytest.raises(Problem):
        f.app.delete("x")
    f.app.delete("DELETE")
    assert not f.app.reviews() and len(matches(f)) == 3


@pytest.mark.parametrize(
    "kind", ["evidence", "deleted", "registration", "file", "mode", "moved", "untracked"]
)
def test_revalidate(f, kind):
    rid = f.accept()
    f.app.refresh(True)
    if kind == "evidence":
        f.file.write_bytes(f.file.read_bytes().replace(b"Keep Trivy", b"Drop Trivy"))
    elif kind == "deleted":
        f.file.unlink()
    elif kind == "registration":
        f.app.unregister_library(f.app.deployments()["libraries"][0]["id"])
    elif kind == "file":
        f.path.write_text(f.path.read_text() + "External edits\n")
    elif kind == "mode":
        f.path.chmod(0o600)
    elif kind == "moved":
        outside = f.project / "outside"
        f.path.parent.rename(outside)
        f.path.parent.symlink_to(outside)
    else:
        f.git("rm", "--cached", str(f.path))
    with pytest.raises((OSError, Problem)):
        f.app.change(rid)
    assert OLD in f.path.read_text() and f.app.inspect(rid)["errors"]


def test_external_changes_before_undo(f):
    rid = f.accept()
    f.app.change(rid)
    external = f.path.read_bytes() + b"unrelated change"
    f.path.write_bytes(external)
    with pytest.raises(Problem):
        f.app.change(rid, True)
    assert f.path.read_bytes() == external and NEW in f.app.inspect(rid)["review"]["reverse"]


@pytest.mark.parametrize(
    ("content", "expected"),
    [("original", "accepted"), ("result", "applied"), ("other", "conflict")],
)
def test_interrupted_write(f, content, expected):
    rid = f.accept()
    r = f.app.get(rid)
    r.update(status="applying", result_digest=skills.digest(r["after"].encode()))
    f.app.save(r)
    f.app.close()
    if content != "original":
        f.path.write_text(r["after"] + ("other" if content == "other" else ""))
    f.app = App(f.home, f.fake)
    assert f.app.get(rid)["status"] == expected


def test_bridge_and_state(f):
    bridge = Bridge(f.app, lambda: None)
    assert "error" in bridge.invoke("choose", ["skills", "/tmp"])
    assert "error" in bridge.invoke("save", [{}])
    assert "error" in bridge.invoke("skill", ["../../bad"])
    assert "error" in bridge.invoke("shell", ["ls"])
    with pytest.raises(Problem):
        App(f.home)
    with pytest.raises(Problem):
        App(f.project / "state")
    assert not (f.project / "state").exists()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.org/chat/completions",
        "file:///chat/completions",
        "https://key@api.test/chat/completions",
        "https://api.test/chat/completions?key=x",
    ],
)
def test_bad_endpoint(url):
    with pytest.raises(Problem):
        model.validate({**CONNECTION, "endpoint": url})


@pytest.mark.parametrize(
    "mode", ["success", "scan", "redirect", "timeout", "malformed", "quota", "limited"]
)
def test_http(f, mode, monkeypatch):
    requests = []
    ready = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append((self.path, body, self.headers.get("Authorization")))
            if mode == "timeout":
                ready.wait(2)
                return
            if mode in ("quota", "limited"):
                self.send_response(429)
                self.end_headers()
                code = "insufficient_quota" if mode == "quota" else "rate_limit_exceeded"
                self.wfile.write(
                    json.dumps({"error": {"code": code, "message": "private-example"}}).encode()
                )
                return
            self.send_response(307 if mode == "redirect" else 200)
            if mode == "redirect":
                self.send_header("Location", "/again")
            self.end_headers()
            content = json.dumps(f.fake({}, body)) if mode == "success" else "bad json"
            if mode == "scan":
                content = '{"patterns":[]}'
            self.wfile.write(
                json.dumps(
                    {
                        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 200, "completion_tokens": 12},
                    }
                ).encode()
            )

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        try:
            monkeypatch.setattr(model, "TIMEOUT", 0.15 if mode == "timeout" else 3)
            monkeypatch.setenv("OBO_TEST_KEY", "private-example")
            f.app.configure(
                {
                    **CONNECTION,
                    "secret": "OBO_TEST_KEY",
                    "endpoint": f"http://127.0.0.1:{server.server_port}/v1/chat/completions",
                },
            )
            f.app.sender = model.send
            preview = (
                f.app.preview_scan(f.app.scan_batch()["refs"]) if mode == "scan" else f.preview()
            )
            if mode == "scan":
                f.app.analyse_scan(preview["token"])
                p = f.app.metrics()["performance"]
                assert p["metered"] == 1 and p["inputs"] == 200 and p["outputs"] == 12
            elif mode == "success":
                assert f.app.analyse(preview["token"])
            else:
                messages = {"quota": "quota", "limited": "rate limit", "timeout": "timed out"}
                with pytest.raises(Problem, match=messages.get(mode)) as exc:
                    f.app.analyse(preview["token"])
                assert "private-example" not in str(exc.value)
                assert not f.app.reviews()
            assert requests == [("/v1/chat/completions", preview["data"], "Bearer private-example")]
            assert "private-example" not in json.dumps(preview)
            assert b"private-example" not in (f.home / "private.sqlite").read_bytes()
        finally:
            ready.set()
            server.shutdown()
            thread.join()


def test_ambiguous_sources_recover_on_refresh(f):
    copy = f.source / "copy.jsonl"
    copy.write_bytes(f.file.read_bytes())
    assert f.app.refresh()["report"]["notes"]["Duplicate session ID"] == 2
    assert not matches(f)
    copy.unlink()
    assert f.app.refresh()["report"]["count"] == 3
    lines = f.file.read_text().splitlines()
    header = json.loads(lines[0])
    header["payload"]["runtime_workspace_roots"] = [str(f.project), "/other-project"]
    f.file.write_text(json.dumps(header) + "\n" + "\n".join(lines[1:]) + "\n")
    assert f.app.refresh()["report"]["count"] == 0


def test_failed_refresh_rolls_back_both_tables(f, monkeypatch):
    before = f.app.db.execute("SELECT pos FROM sources").fetchone()[0]
    append(f, event("just appended"))
    add = f.app.history.add

    def fail(*args):
        add(*args)
        raise ArithmeticError

    with monkeypatch.context() as m:
        m.setattr(f.app.history, "add", fail)
        with pytest.raises(ArithmeticError):
            f.app.refresh()
    assert f.app.db.execute("SELECT pos FROM sources").fetchone()[0] == before
    assert not matches(f, "appended")
    f.app.refresh()
    assert len(matches(f, "appended")) == 1


def test_oversize_or_changed_preview_never_sends(f):
    preview = f.preview()
    f.path.write_text(f.path.read_text() + "Local edit")
    with pytest.raises(Problem):
        f.app.analyse(preview["token"])
    append(f, event("A" * 66000))
    f.app.refresh()
    with pytest.raises(Problem, match="64 KiB"):
        f.app.preview([matches(f)[0]["ref"]], [], f.key, "standing")
    assert not f.calls


def test_project_switch_isolates_reviews_and_search(f, tmp_path):
    rid = f.accept()
    other = tmp_path / "other"
    other.mkdir()
    f.app.choose("project", other)
    f.app.choose("source", f.source)
    f.app.configure(CONNECTION)
    assert not matches(f) and not f.app.reviews()
    with pytest.raises(Problem):
        f.app.change(rid)
    f.app.switch(str(f.project))
    assert len(matches(f)) == 3 and f.app.get(rid)["status"] == "accepted"


def test_missing_bundle_reports_rebuild_instructions(tmp_path, monkeypatch):
    from obo import desktop

    monkeypatch.setattr(desktop, "__file__", str(tmp_path / "desktop.py"))
    with pytest.raises(Problem, match="npm run build"):
        desktop.document()


def test_fresh_launch_uses_private_obo_state(tmp_path, monkeypatch):
    import os

    from obo import desktop

    def check(app):
        try:
            assert app.home == tmp_path / "obo"
            assert not app.config
            assert not app.reviews()
        finally:
            app.close()

    previous = os.umask(0o077)
    try:
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
        monkeypatch.setattr(desktop, "launch", check)
        desktop.main()
        assert (tmp_path / "obo/private.sqlite").stat().st_mode & 0o077 == 0
    finally:
        os.umask(previous)


def test_local_verification_queue_checks_active_project_without_claiming_success(f):
    rid = f.accept()
    f.app.change(rid)
    f.calls.clear()
    scope = [str(f.project), str(f.source)]
    bridge = Bridge(f.app, lambda: None)
    assert "error" in bridge.invoke("verification_queue", [str(f.project), "other"])
    result = bridge.invoke("verification_queue", scope)["value"]
    (review,) = result["reviews"]
    assert result["checked"] and review["matches"] and review["id"] == rid
    assert review["outcome"] == "untested"
    f.path.write_text(f.path.read_text() + "Edited elsewhere.\n")
    (changed,) = bridge.invoke("verification_queue", scope)["value"]["reviews"]
    assert not changed["matches"]
    assert f.app.get(rid)["outcome"] == "untested" and not f.calls
