"""Isolated discovery replay on paired synthetic sessions with local answer keys."""

import json
import time
from collections import Counter, defaultdict
from datetime import datetime
from itertools import combinations
from pathlib import Path
from statistics import median

from . import contracts, discovery, guidance, journal
from . import discovery_harness as harness
from .common import MeteredReply, digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS benchmarks(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, suite TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS discovery_ratings(
 project TEXT, source TEXT, pattern TEXT, version TEXT, rating TEXT,
 PRIMARY KEY(project, source, pattern));
"""


DATASET = Path(__file__).with_name("evaluation") / "discovery.json"
VERSION = "paired-v1"


def load_cases(path=DATASET):
    suite = json.loads(path.read_text(encoding="utf-8"))
    require(
        isinstance(suite, dict)
        and suite.keys() == {"version", "cases"}
        and suite["version"] == VERSION
        and isinstance(suite["cases"], list),
        "Invalid or unsupported discovery benchmark dataset.",
    )
    cases = []
    fields = ("request", "reply", "follow_up")
    for row in suite["cases"]:
        require(
            isinstance(row, dict)
            and row.keys() == {*fields, "expected"}
            and all(isinstance(row[k], str) and row[k].strip() for k in fields)
            and row["expected"] in (*discovery.CLASSES, None),
            "Invalid discovery benchmark case.",
        )
        cases.append((row["request"], row["reply"], row["follow_up"], row["expected"]))
    expected = Counter([*discovery.CLASSES, None])
    half = len(cases) // 2
    require(
        all(Counter(row[3] for row in part) == expected for part in (cases[:half], cases[half:])),
        "Invalid discovery benchmark pairs.",
    )
    return cases


CASES = load_cases()
# Hash the ordered case values so existing runs survive changes to the file format.
SUITE = digest([VERSION, CASES])
ORDER = list(range(len(CASES)))
HALF = len(CASES) // 2
TRIALS = [[ORDER], [ORDER], [ORDER[::-1]], [ORDER[:HALF], ORDER[HALF:]]]


def examples(batch):
    return [
        {
            "id": f"E{i}",
            "request": CASES[n][0],
            "reply": CASES[n][1],
            contracts.FOLLOW_UP: CASES[n][2],
        }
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
        "citations": ratio(
            sum(k is not None and CASES[i][3] == k for k, i in citations), len(citations)
        ),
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


def replay_batches(config):
    size = discovery.batch_size(config)
    return [
        [batch[i : i + size] for batch in batches for i in range(0, len(batch), size)]
        for batches in TRIALS
    ]


def run(config, send, progress):
    trials = []
    details = []
    count = inputs = outputs = metered = 0
    started = time.monotonic()
    for batches in replay_batches(config):
        previous = {}
        groups = defaultdict(list)
        for batch in batches:
            progress(count)
            data, context, matches = discovery.request(config, examples(batch), previous)
            reply = send(config["connection"], data)
            count += 1
            if isinstance(reply, MeteredReply):
                inputs += reply.inputs
                outputs += reply.outputs
                metered += 1
            rows = {f"E{i}": {"ref": str(n), "stamp": ""} for i, n in enumerate(batch, 1)}
            labels, seen, _, _ = discovery.parse_scan(None, config, context, rows, matches, reply)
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
        "harness": harness.snapshot(config, discovery.current_obo()),
        "prompt": digest([discovery.SCAN_PROMPT, discovery.current_obo()])[:10],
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
        journal.experiment(
            db,
            config,
            result["created"],
            "Scan benchmark",
            "quality",
            [result],
            suite=SUITE,
            candidate=result["harness"]["version"],
            scores=result["scores"],
        )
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


def selection_experiment(job, flag, data):
    """Learn one optional section's usefulness per context from paired outcomes.

    Only rows where the current harness includes the section are eligible. Train
    and score in memory. This function has no access to requests or application state.
    """
    name = f"system-prompts/{job}.md"
    rule = guidance.CONDITIONS.get(flag)
    require(rule and name in rule[1], "Select an optional section for this workflow.")
    require(isinstance(data, str) and len(data) <= 256_000, "Enter up to 256,000 characters.")
    seen = set()
    train = defaultdict(list)
    test = []
    for number, line in enumerate(data.splitlines(), 1):
        if not line.strip():
            continue
        cells = line.split()
        require(
            len(cells) == 5
            and cells[0] in ("train", "test")
            and all(v in ("0", "1") for v in cells[-2:])
            and all(len(v) <= 80 and v.isprintable() for v in cells[1:3]),
            f"Invalid experiment row {number}. Use split, case ID, context, with and without.",
        )
        split, key, group, present, absent = cells
        require(key not in seen, "Case IDs must be unique across training and test sets.")
        seen.add(key)
        if split == "train":
            train[group].append(int(absent) - int(present))
        else:
            test.append((group, int(present), int(absent)))
    require(
        len(seen) - len(test) >= 20 and len(test) >= 10,
        "Use at least 20 training pairs and 10 independent test pairs.",
    )
    # Ties and sparse or unseen contexts keep the deterministic baseline.
    skip = {group for group, deltas in train.items() if len(deltas) >= 5 and sum(deltas) > 0}
    changes = [absent - present for group, present, absent in test if group in skip]
    baseline = sum(present for _, present, _ in test)
    return {
        "training": len(seen) - len(test),
        "tested": len(test),
        "baseline": baseline,
        "candidate": baseline + sum(changes),
        "wins": changes.count(1),
        "losses": changes.count(-1),
        "skipped": len(changes),
        "unseen": sum(group not in train for group, _, _ in test),
        "groups": sorted(skip),
    }
