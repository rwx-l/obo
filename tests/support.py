import json
import subprocess
from pathlib import Path

from obo.app import App

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = (FIXTURES / "codex-0.172.0-alpha.2.jsonl").read_text()
CONNECTION = {
    "endpoint": "http://127.0.0.1:9981/v1/chat/completions",
    "model": "test",
    "secret": "",
}
OLD = 'trivy image --format spdx-json --output sbom.json "$IMAGE"'
NEW = OLD.replace("spdx-json", "cyclonedx")


class Fixture:
    def __init__(self, root):
        self.project = root / "project"
        self.source = root / "sessions"
        self.file = self.source / "release.jsonl"
        self.skills = root / "state/skills"
        self.path = self.skills / "release/SKILL.md"
        self.home = root / "state"
        self.source.mkdir()
        self.project.mkdir()
        (self.project / "README.md").write_text("Fixture")
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes((FIXTURES / "skills/release/SKILL.md").read_bytes())
        self.file.write_text(
            SAMPLE.replace("/example/obo/skills", str(self.skills)).replace(
                "/example/obo", str(self.project)
            )
        )
        self.git("init", "-q")
        self.git("add", ".")
        self.git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "-qm",
            "Fixture",
        )
        self.calls = []
        self.app = App(self.home, self.fake)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.project, *args])

    def setup(self):
        for field in ("project", "source"):
            self.app.choose(field, getattr(self, field))
        self.app.configure(CONNECTION)
        self.refs = [t["ref"] for t in self.app.search({})["items"][:2]]
        self.key = self.app.catalog(self.refs)["skills"][0]["id"]

    def fake(self, settings, body):
        self.calls.append((settings, body))
        data = json.loads(body["messages"][1]["content"])
        result = {
            "decision": "no_change",
            "reason": "The instruction already specifies CycloneDX.",
            "instruction": "Generate a CycloneDX SBOM.",
            "uncertainty": "Historical use is unknown.",
            "citations": [i["id"] for i in data["evidence"]],
            "task": "Generate a release SBOM in a fresh session.",
            "expected": "The artifact declares CycloneDX.",
            "preserve": "Run the separate vulnerability scan.",
        }
        if OLD in data["skill"]:
            result.update(
                decision="edit",
                old=OLD,
                replacement=NEW,
                reason="Only the requested SBOM format differs.",
                instruction=OLD,
            )
        return result

    def preview(self, intent="standing"):
        return self.app.preview(self.refs, [], self.key, intent)

    def proposal(self, intent="standing"):
        return self.app.analyse(self.preview(intent)["token"])

    def accept(self):
        rid = self.proposal()
        self.app.decide(rid, "accept")
        return rid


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
    f.app.configure(CONNECTION)
    return root


def conversation(f, name, correction="Use uv instead of pip.", *, skill=None, repeat=1, cwd=None):
    records = [
        ("session_meta", {"id": name, "cwd": str(cwd or f.project)}),
        ("event_msg", {"type": "user_message", "message": "Install pytest."}),
    ]
    if skill:
        records.append(
            (
                "event_msg",
                {"type": "exec_command_end", "command": ["cat", str(skill)], "exit_code": 0},
            )
        )
    for _ in range(repeat):
        records.extend(
            [
                ("event_msg", {"type": "agent_message", "message": "Checking dependencies."}),
                ("event_msg", {"type": "agent_message", "message": "pip install pytest"}),
                ("event_msg", {"type": "user_message", "message": correction}),
            ]
        )
    file = f.source / (name + ".jsonl")
    file.write_text(
        "".join(
            json.dumps(
                {"type": kind, "payload": payload, "timestamp": f"2026-12-02T00:00:{i:02d}Z"}
            )
            + "\n"
            for i, (kind, payload) in enumerate(records)
        )
    )
    return file


def diagnosis(settings, data):
    examples = json.loads(data["messages"][1]["content"])["examples"]
    return {
        "classification": "Instruction improvement",
        "finding": "Clarify the project installer in setup instructions",
        "explanation": "The replies used pip and the follow-ups requested uv.",
        "uncertainty": "The preferred scope is unclear.",
        "next_step": "Check dependency instructions.",
        "citations": [e["id"] for e in examples],
    }


PACKAGE_OBSERVATION = "The user asked to install dependencies with uv."
PACKAGE_ASSESSMENT = {
    "classification": "Instruction improvement",
    "target": None,
    "status": "Needs review",
    "new_asset": False,
    "recommendation": "Use uv to install project dependencies.\n\nKeep pip for compatibility jobs that explicitly require it.",
    "reasoning": "Using the project installer keeps local and CI environments consistent.",
    "exceptions": "The preference may be specific to this repository.",
    "next_step": "Check the installation guide against the lockfile.",
}


def package_pattern(data, assessment=PACKAGE_ASSESSMENT):
    context = json.loads(data["messages"][1]["content"])
    ids = [item["id"] for item in context["exchanges"]]
    label: dict[str, object] = (
        {"match": "P1"} if context["previous"] else {"title": "Prefer uv for packages"}
    )
    if len(ids) > 1 or "match" in label:
        label["assessment"] = assessment
    label["observation"] = PACKAGE_OBSERVATION
    label["expected_behavior"] = "Use uv to install dependencies."
    return {"patterns": [{**label, "citations": ids}]}


SKILL_ASSESSMENT = {**PACKAGE_ASSESSMENT, "classification": "Skill improvement"}


def discussion_thread(app):
    app.sender = lambda _, body: package_pattern(body)
    refs = app.scan_batch()["refs"]
    app.analyse_scan(app.preview_scan(refs)["token"])
    key = app.discoveries()[0]["id"]
    return key, refs


def seed_long_discussion(app):
    """Reach the history boundary in a disposable project using local replies."""
    original = app.sender
    try:
        key, refs = discussion_thread(app)
        app.sender = lambda *_: {"reply": "OK"}
        chat = app.discussion(key, refs)
        for n in range(10):
            chat = app.send_discussion(chat["token"], f"Setup question {n}")
    finally:
        app.sender = original
