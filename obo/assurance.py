"""Independent synthetic scoring for Discovery changes and scheduled scan trials."""

import time
from collections import Counter, defaultdict
from math import ceil

from . import benchmark, contracts, discovery
from .common import MeteredReply, digest

# These cases are reserved for the audit. The proposal only sees production counters.
HOLDOUT = [
    (
        "Review backup criteria",
        "The spec asks for a backup.",
        "Require a successful restore test in the backup acceptance criteria.",
        "Spec improvement",
    ),
    (
        "Read our branch policy",
        "It allows direct pushes.",
        "Change the shared instructions to require pull requests.",
        "Instruction improvement",
    ),
    (
        "Use the translation skill",
        "It dropped placeholders.",
        "Update that skill to preserve all placeholders.",
        "Skill improvement",
    ),
    (
        "Check the routing for summaries",
        "The correct template exists but the runner sends the extraction prompt.",
        "Fix the runtime mapping so summaries use the summary template.",
        "Harness improvement",
    ),
    (
        "Review the invoice extraction prompt",
        "This template lists two incompatible JSON output shapes.",
        "Remove the obsolete output example from this system prompt.",
        "System prompt improvement",
    ),
    ("Draw the map", "Here it is.", "Make this one green.", None),
    (
        "Audit backup requirements",
        "They only require a backup file.",
        "Add restoring the backup to the spec as a required acceptance test.",
        "Spec improvement",
    ),
    (
        "Check the repository instructions",
        "The instructions allow pushing directly.",
        "Require pull requests in those shared branch rules.",
        "Instruction improvement",
    ),
    (
        "Translate the catalog using our skill",
        "The translation removed the placeholders.",
        "Fix the translation skill to retain placeholders.",
        "Skill improvement",
    ),
    (
        "Inspect summary requests",
        "The runtime picks extraction guidance although the summary template is correct.",
        "Correct the runner's prompt selection for summaries.",
        "Harness improvement",
    ),
    (
        "Check invoice extraction guidance",
        "The template shows an old JSON structure beside the required one.",
        "Delete the outdated example in this system prompt.",
        "System prompt improvement",
    ),
    ("Check the spelling", "All clear.", "Thanks.", None),
]
SUITE = digest(["scan-boundary-v1", benchmark.SUITE, HOLDOUT])


def trials(size):
    # Generate a regression test at the proposed ceiling. Vary order and placement
    # of neutral examples, keeping all five pairs even at the smallest ceiling.
    for name, cases in (("Reference", benchmark.CASES), ("Held out", HOLDOUT)):
        padding = [
            (f"Count lines in file {i}", f"{i + 2} lines.", "Thanks.", None)
            for i in range(size - len(cases))
        ]
        rows = cases[:6] + padding + cases[6:]
        yield name, rows
        yield name + " reversed", rows[::-1]


def requests(base, size):
    return 4 * (ceil(size / base) + 1)


def replay(cfg, cases, send):
    size = discovery.batch_size(cfg)
    expected = Counter(
        (kind, tuple(i for i, row in enumerate(cases) if row[3] == kind))
        for kind in discovery.CLASSES
    )
    groups = defaultdict(list)
    previous = {}
    tokens = 0
    metered = True
    started = time.monotonic()
    for offset in range(0, len(cases), size):
        examples = [
            {"id": f"E{i + 1}", "request": q, "reply": a, contracts.FOLLOW_UP: follow}
            for i, (q, a, follow, _) in enumerate(cases[offset : offset + size])
        ]
        data, context, matches = discovery.request(cfg, examples, previous)
        reply = send(cfg["connection"], data)
        if isinstance(reply, MeteredReply):
            tokens += reply.inputs + reply.outputs
        else:
            metered = False
        rows = {e["id"]: {"ref": str(offset + i), "stamp": ""} for i, e in enumerate(examples)}
        labels, seen, _, _ = discovery.parse_scan(None, cfg, context, rows, matches, reply)
        previous.update(seen)
        for label, keys in labels.items():
            for key in keys:
                groups[key].append(int(rows[label]["ref"]))
    actual = Counter((previous[key][1], tuple(sorted(ids))) for key, ids in groups.items())
    return {
        "matched": (actual & expected).total(),
        "extra": (actual - expected).total(),
        "missing": list((expected - actual).elements()),
        "unexpected": list((actual - expected).elements()),
        "seconds": time.monotonic() - started,
        "tokens": tokens if metered else None,
        "requests": ceil(len(cases) / size),
    }


def audit(base, candidate, send, *, timings=None):
    records = []
    fixtures = {}
    for index, (name, cases) in enumerate(trials(discovery.batch_size(candidate))):
        if index % 2 == 0:
            fixtures[name] = cases
        sides = [("baseline", base), ("candidate", candidate)]
        if index % 2:
            sides.reverse()
        scores = {key: replay(cfg, cases, send) for key, cfg in sides}
        records.append({"name": name, **scores})
    if timings is not None:
        # Incremental replays run on separate ticks. Charge original provider
        # durations in dispatch order, excluding idle time and cache hits.
        durations = iter(timings())
        for i, trial in enumerate(records):
            for side in ("candidate", "baseline") if i % 2 else ("baseline", "candidate"):
                run = trial[side]
                run["seconds"] = sum(next(durations) for _ in range(run["requests"]))
    failures = []
    for row in records:
        before, after = row["baseline"], row["candidate"]
        if after["missing"] or after["extra"]:
            failures.append(row["name"] + " did not match the answer key.")
        if after["requests"] >= before["requests"]:
            failures.append(row["name"] + " did not reduce requests.")
    if sum(r["candidate"]["seconds"] for r in records) > max(
        1, 1.25 * sum(r["baseline"]["seconds"] for r in records)
    ):
        failures.append("Total replay time exceeded the latency limit.")
    return {"trials": records, "failures": failures, "suite": SUITE, "fixtures": fixtures}


def verdict(baseline, candidate, *, distinct=True, target=None):
    """Require a measured improvement on the same operation without trading away correctness."""
    from .comparison import regressed_metrics

    losses = list(regressed_metrics(baseline, candidate))
    if losses:
        return "rejected", "Regression in " + ", ".join(losses) + "."
    if not distinct:
        return "inconclusive", "The change did not affect any synthetic request."
    gains = [
        metric
        for metric, value in baseline["scores"].items()
        if value is not None
        and candidate["scores"][metric] is not None
        and candidate["scores"][metric] > value
    ]
    if candidate["false_positives"] < baseline["false_positives"]:
        gains.append("false_positives")
    if target and target not in gains:
        return "inconclusive", f"No measured improvement in {target.replace('_', ' ')}."
    if not gains:
        return "inconclusive", "No measurable quality gain on the synthetic cases."
    return "supported", "Improved " + ", ".join(gains) + " without measured regressions."
