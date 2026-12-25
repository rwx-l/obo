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
        self.skills = self.project / "skills"
        self.path = self.skills / "release/SKILL.md"
        self.home = root / "state"
        self.source.mkdir()
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes((FIXTURES / "SKILL.md").read_bytes())
        self.file.write_text(SAMPLE.replace("/example/obo", str(self.project)))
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

    def setup(self, scope="project"):
        for field in ("project", "skills", "source"):
            self.app.choose(field, getattr(self, field))
        self.app.configure(scope, CONNECTION)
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


def upstream_change(f, path=None):
    file = path or f.path
    file.parent.mkdir(exist_ok=True, parents=True)
    with file.open("a") as out:
        out.write("\nNew upstream content.\n")
    git(f.project, "add", str(file))
    git(f.project, "commit", "-qm", "Change the library")
    return git(f.project, "rev-parse", "HEAD")
