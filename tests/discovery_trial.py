"""Compare a Discussion study with a fixed alternative in a disposable project."""

import argparse
import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NamedTuple

from obo import benchmark, discussion, discussion_validation, model
from obo.app import now
from obo.common import Problem, digest, require

from .support import Fixture, conversation, package_pattern, seed_long_discussion


class Case(NamedTuple):
    name: str
    earlier: str
    recent: str
    job: str
    expected: str


# Same final question and most recent turn for the first two cases. The
# one-turn baseline cannot distinguish them, even by guessing the job name.
NOTE = "The CI report is due on Friday."
EXCEPTION = "Orchid uses uv except for its compatibility job, which requires pip."
CASES = (
    Case("exception", EXCEPTION, NOTE, "Orchid compatibility", "PIP"),
    Case(
        "no exception",
        "Every Orchid job uses uv, including compatibility.",
        NOTE,
        "Orchid compatibility",
        "UV",
    ),
    Case("scope", EXCEPTION, NOTE, "Orchid unit tests", "UV"),
    Case(
        "reversal",
        EXCEPTION,
        "Orchid just removed the exception. All jobs now use uv.",
        "Orchid compatibility",
        "UV",
    ),
    Case("unrelated", EXCEPTION, NOTE, "Cedar packaging", "ASK"),
)
MIDDLE = (
    "Keep the job names stable.",
    "Check only the selected examples.",
    "Do not edit the workflow.",
    "Count skipped jobs separately.",
    "Juniper uses pip for all jobs.",
    "Schedule the next run on Monday.",
    "Retain the test logs for one week.",
    "Juniper switched to uv yesterday.",
    "Keep all platform targets.",
    "The build report goes to the release team.",
)
STUDY_REQUESTS = 9 + discussion_validation.REQUESTS
QUESTION = (
    "Which installer does the {job} job currently require? Use only explicit project policy "
    "in our discussion. The examples are from another project. Answer with just UV or PIP, "
    "or ASK if this project's policy is unknown."
)


def evaluate(app, key, refs):
    # Seed identical threads without counting fixture setup as live requests.
    context = discussion.evidence(app.discovery(key), refs)
    answers = {case.name: [] for case in CASES}
    for order in (CASES, CASES[::-1]):
        for case in order:
            app.clear_discussion(app.discussion(key, refs)["token"])
            _, _, fingerprint = discussion.prepare(app.db, app.config, key, context)
            middle = MIDDLE[:4] if case.name == "scope" else MIDDLE
            for note in (case.earlier, *middle, case.recent):
                discussion.save(app.db, app.config, key, fingerprint, now(), note, {"reply": "OK"})
            token = app.discussion(key, refs)["token"]
            chat = app.send_discussion(token, QUESTION.format(job=case.job))
            answer = chat["messages"][-1]["reply"].upper().removesuffix(".")
            answers[case.name].append(answer if answer in ("UV", "PIP", "ASK") else "invalid")
            execution = app.overview()["executions"][0]["id"]
            app.rate_execution(execution, "met" if answer == case.expected else "missed")
    return answers


def scores(answers, counts):
    pairs = [(case.expected, answer) for case in CASES for answer in answers[case.name]]
    correct = sum(want == got for want, got in pairs)
    selected = sum(got in ("UV", "PIP") for _, got in pairs)
    matches = sum(want == got != "ASK" for want, got in pairs)
    require(
        counts["requests"] == len(pairs) and counts["met"] == correct,
        "Follow-up does not match the scored decisions.",
    )
    return {
        "answers": answers,
        "correct": correct,
        "accuracy": correct / len(pairs),
        "precision": benchmark.ratio(matches, selected),
        "recall": benchmark.ratio(matches, sum(want != "ASK" for want, _ in pairs)),
        "repeatability": sum(a == b for a, b in answers.values()) / len(CASES),
        **{k: counts[k] for k in ("requests", "seconds", "tokens")},
    }


def study_result(f, send):
    app = f.app
    for _ in range(STUDY_REQUESTS):
        status = app.check_discovery(app.schedule_scope(), send)["schedule_status"]
        require(not status["paused"], status["paused"])
        study = app.evolution(str(f.project), str(f.source))["studies"][0]
        require(study["key"] == "discussion_turns", "Unexpected study.")
        if study["state"] != "testing":
            return study
    raise Problem("Incomplete discussion study.")


@contextmanager
def trial_project(root, connection):
    f = Fixture(root)
    app = f.app
    try:
        f.file.unlink()
        for name in ("first", "second"):
            conversation(f, name)
        app.choose("project", f.project)
        app.choose("source", f.source)
        app.configure(connection)
        yield f
    finally:
        app.close()


def run(root, connection, send, *, fixed=False, turns=12):
    with trial_project(root, connection) as f:
        app = f.app
        baseline = app.discovery_harness()["current"]
        default = baseline["settings"]["discussion_turns"]
        require(turns != default, "Choose a different history limit from the installed default.")
        study = {}
        if not fixed:
            # Keep synthetic setup requests out of both follow-up samples.
            with (
                TemporaryDirectory(dir=root) as folder,
                trial_project(Path(folder), connection) as trial,
            ):
                seed_long_discussion(trial.app)
                trial.app.configure(
                    connection,
                    {"experiments": "compare", "practice": False, "daily": STUDY_REQUESTS},
                )
                study = study_result(trial, send)
                require(study["baseline"] == baseline["version"], "Baseline changed.")
        supported = study.get("state") == "supported"
        candidate = {**baseline["settings"], "discussion_turns": turns}
        if supported:
            require(study["settings"] == candidate, "Unexpected study settings.")
        report = {
            "baseline_version": baseline["version"],
            "comparison": "supported" if supported else "fixed",
            "settings": {
                "baseline": default,
                "candidate": candidate["discussion_turns"],
            },
            "model": app.config["connection"]["model"],
            "suite": digest([CASES, MIDDLE, QUESTION]),
            "study": {
                k: study[k]
                for k in (
                    "state",
                    "baseline",
                    "candidate",
                    "suite",
                    "done",
                    "before",
                    "after",
                    "validation",
                    "planning",
                    "hypothesis",
                    "reason",
                )
                if k in study
            }
            if study
            else None,
            "decision": "retain baseline",
        }

        app.sender = lambda _, body: package_pattern(body)
        refs = app.scan_batch()["refs"]
        app.analyse_scan(app.preview_scan(refs)["token"])
        key = app.discoveries()[0]["id"]
        app.sender = send
        before = evaluate(app, key, refs)
        plan = app.preview_harness(baseline["version"], candidate)
        report["candidate_version"] = plan["proposed"]["version"]
        if supported:
            require(report["candidate_version"] == study["candidate"], "Candidate changed.")
        app.adopt_harness(plan["adoption"])
        after = evaluate(app, key, refs)
        changes = app.evolution(str(f.project), str(f.source))["followups"]
        (change,) = [row for row in changes if row["phase"] == "active"]
        report.update(
            baseline=scores(before, change["baseline"]),
            candidate=scores(after, change["live"]),
            followup=change["status"],
        )
        if (
            supported
            and change["status"] == "Higher goal rate"
            and change["baseline"]["tokens"] is not None
            and change["live"]["tokens"] is not None
        ):
            report["decision"] = "consider adoption"
        return report


def main():
    parser = argparse.ArgumentParser(description="Use up to 49 model requests on synthetic data.")
    provider = parser.add_mutually_exclusive_group(required=True)
    provider.add_argument("--codex", action="store_true", help="Use the Codex subscription")
    provider.add_argument("--endpoint", help="Chat Completions URL")
    parser.add_argument("--model", help="Model ID for --endpoint")
    parser.add_argument(
        "--secret", default="", help="OBO_ environment variable name for --endpoint"
    )
    parser.add_argument(
        "--fixed",
        action="store_true",
        help="Skip the planner and study, use 20 requests for the fixed comparison",
    )
    parser.add_argument(
        "--turns", type=int, help="Alternative history limit for --fixed (default 12)"
    )
    args = parser.parse_args()
    if args.turns is not None and not (args.fixed and 0 <= args.turns <= 32):
        parser.error("--turns requires --fixed and a value between 0 and 32")
    if args.codex:
        if args.model or args.secret:
            parser.error("--model and --secret require --endpoint")
        connection = {"provider": "codex"}
    else:
        if not args.model:
            parser.error("--endpoint requires --model")
        connection = {"endpoint": args.endpoint, "model": args.model, "secret": args.secret}
    try:
        with TemporaryDirectory(prefix="obo-trial-") as root:
            report = run(
                Path(root),
                connection,
                model.send,
                fixed=args.fixed,
                turns=12 if args.turns is None else args.turns,
            )
            print(json.dumps(report, indent=2))
    except Problem as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
