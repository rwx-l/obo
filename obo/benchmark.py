"""Isolated discovery replay on paired synthetic sessions with local answer keys."""

import json
import time
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from statistics import median

from . import discovery, guidance
from .common import MeteredReply, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS benchmarks(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, suite TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS discovery_ratings(
 project TEXT, source TEXT, pattern TEXT, version TEXT, rating TEXT,
 PRIMARY KEY(project, source, pattern));
"""


def load_cases():
    rows = []
    for line in guidance.read("harnesses/discovery-benchmark.md").splitlines():
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            require(len(cells) == 4, "Expected four columns in discovery-benchmark.md.")
            rows.append(cells)
    cases = []
    for request, reply, follow_up, category in rows[2:]:
        require(
            request and reply and follow_up and category in (*discovery.CLASSES, ""),
            "Invalid discovery benchmark case.",
        )
        cases.append((request, reply, follow_up, category or None))
    expected = Counter([*discovery.CLASSES, None])
    half = len(cases) // 2
    require(
        all(Counter(row[3] for row in part) == expected for part in (cases[:half], cases[half:])),
        "Invalid discovery benchmark pairs.",
    )
    return cases


CASES = load_cases()
SUITE = digest(["paired-v1", CASES])
ORDER = list(range(len(CASES)))
HALF = len(CASES) // 2
TRIALS = [[ORDER], [ORDER], [ORDER[::-1]], [ORDER[:HALF], ORDER[HALF:]]]
REQUESTS = sum(map(len, TRIALS))


def examples(batch):
    return [
        {"id": f"E{i}", "request": CASES[n][0], "reply": CASES[n][1], "follow_up": CASES[n][2]}
        for i, n in enumerate(batch, 1)
    ]


def reference():
    return [{**e, "expected": CASES[i][3]} for i, e in enumerate(examples(ORDER))]


def ratio(n, d):
    return n / d if d else None


def signature(groups):
    # Titles can be paraphrased. Keep multiplicity so duplicates cost precision.
    return Counter((kind, tuple(sorted(ids))) for kind, ids in groups)


def categories(groups):
    return [{kind for kind, ids in groups if n in ids} for n in ORDER]


def agreement(first, other):
    a, b = signature(first), signature(other)
    return ratio((a & b).total(), (a | b).total())


def score(trials):
    base, repeat, reversed_order, split = trials
    expected = [(kind, [i for i in ORDER if CASES[i][3] == kind]) for kind in discovery.CLASSES]
    truth, predicted = signature(expected), signature(base)
    matched = (truth & predicted).total()
    actual, wanted, repeated = categories(base), categories(expected), categories(repeat)
    pairs = {pair for _, ids in base for pair in combinations(sorted(ids), 2)}
    correct_pairs = {pair for _, ids in expected for pair in combinations(ids, 2)}
    citations = [(kind, n) for kind, ids in base for n in ids]
    return {
        "matched": matched,
        "expected": len(expected),
        "predicted": len(base),
        "precision": ratio(matched, len(base)),
        "recall": matched / len(expected),
        "f1": 2 * matched / (len(base) + len(expected)),
        "classification": sum(a == b for a, b in zip(actual, wanted, strict=True)) / len(ORDER),
        "citations": ratio(sum(CASES[i][3] == k for k, i in citations), len(citations)),
        "duplicates": ratio(len(base) - len(predicted), len(base)),
        "false_merges": ratio(len(pairs - correct_pairs), len(pairs)),
        "matching": len(pairs & correct_pairs) / len(correct_pairs),
        "repeatability": agreement(base, repeat),
        "stability": sum(a == b for a, b in zip(actual, repeated, strict=True)) / len(ORDER),
        "order": agreement(base, reversed_order),
        "batch": agreement(base, split),
        "split_recall": (truth & signature(split)).total() / len(expected),
        "passed": [kind for kind, ids in expected if (kind, tuple(ids)) in predicted],
    }


def run(config, send, progress):
    trials = []
    details = []
    count = inputs = outputs = metered = 0
    started = time.monotonic()
    for batches in TRIALS:
        previous = {}
        groups = defaultdict(list)
        for batch in batches:
            progress(count)
            data, context, matches = discovery.request(config, examples(batch), previous, [])
            reply = send(config["connection"], data)
            count += 1
            if isinstance(reply, MeteredReply):
                inputs += reply.inputs
                outputs += reply.outputs
                metered += 1
            rows = {f"E{i}": {"ref": str(n), "stamp": ""} for i, n in enumerate(batch, 1)}
            labels, seen, _, _ = discovery.parse_scan(
                None, config, context, rows, matches, reply, []
            )
            for label, keys in labels.items():
                for key in keys:
                    groups[key].append(int(rows[label]["ref"]))
            previous.update(seen)
        trials.append([(previous[key][1], sorted(ids)) for key, ids in groups.items()])
        details.append(
            [
                {
                    "category": previous[key][1],
                    "title": previous[key][0],
                    "cases": [f"E{i + 1}" for i in sorted(ids)],
                }
                for key, ids in groups.items()
            ]
        )
    return {
        "model": config["connection"]["model"],
        "prompt": digest([discovery.SCAN_PROMPT, discovery.current_obo([], [])])[:10],
        "seconds": time.monotonic() - started,
        "requests": count,
        "metered": metered,
        "inputs": inputs,
        "outputs": outputs,
        "scores": score(trials),
        "details": details,
    }


def save(db, config, result):
    scope = config["project"], config["source"]
    with db:
        db.execute(
            "INSERT INTO benchmarks(project,source,suite,data) VALUES(?,?,?,?)",
            (*scope, SUITE, json.dumps(result)),
        )
        db.execute(
            """DELETE FROM benchmarks WHERE id IN (
                   SELECT id FROM benchmarks WHERE project=? AND source=?
                   ORDER BY id DESC LIMIT -1 OFFSET 20)""",
            scope,
        )


def history(db, config):
    return [
        {"id": key, **json.loads(data)}
        for key, data in db.execute(
            """SELECT id,data FROM benchmarks WHERE project=? AND source=? AND suite=?
               ORDER BY id DESC""",
            (config["project"], config["source"], SUITE),
        )
    ]


def quality(db, config, cards, reviews):
    resolved = {c["id"] for c in cards if c["bucket"] == "resolved"}
    times = []
    for key, start, finish in db.execute(
        """SELECT d.pattern,json_extract(a.data,'$.created'),d.decided
           FROM discovery_decisions d JOIN discovery_assessments a USING(project,source,pattern)
           WHERE d.project=? AND d.source=? AND d.resolved=1""",
        (config["project"], config["source"]),
    ):
        if key in resolved and start and finish:
            seconds = (
                datetime.fromisoformat(finish) - datetime.fromisoformat(start)
            ).total_seconds()
            if seconds >= 0:
                times.append(seconds)
    # Show earlier model and manual ratings separately while the evidence still matches.
    versions = {c["id"]: c["rating_version"] for c in cards}
    manual = Counter(
        rating
        for key, version, rating in db.execute(
            "SELECT pattern,version,rating FROM discovery_ratings WHERE project=? AND source=?",
            (config["project"], config["source"]),
        )
        if rating and versions.get(key) == version
    )
    statuses = Counter(r["status"] for r in reviews)
    return {
        "manual_ratings": manual,
        "ratings": Counter(c["legacy_rating"] for c in cards if c["legacy_rating"]),
        "accepted": sum(statuses[s] for s in ("accepted", "applied", "undone")),
        "rejected": statuses["rejected"],
        "resolution_seconds": median(times) if times else None,
        "resolutions": len(times),
    }
