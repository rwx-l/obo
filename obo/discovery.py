"""Discover patterns in previewed exchanges and keep model labels with local citations."""

import json
import re
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import ceil
from operator import itemgetter
from pathlib import Path
from statistics import median

from . import contracts, guidance, model, skills
from . import discovery_harness as harness
from .common import MeteredReply, Problem, digest, require
from .guidance import CLASSES, STATUSES

INDEX = """
DROP TRIGGER IF EXISTS forget_correction;
DROP TABLE IF EXISTS corrections;
CREATE TABLE IF NOT EXISTS discovery_feedback(
 project TEXT, source TEXT, pattern TEXT, dismissed INTEGER DEFAULT 0, diagnosis TEXT,
 PRIMARY KEY(project,source,pattern));
CREATE TABLE IF NOT EXISTS discovery_assessments(
 project TEXT, source TEXT, pattern TEXT, data TEXT, PRIMARY KEY(project,source,pattern));
CREATE TABLE IF NOT EXISTS discovery_attempts(
 project TEXT, source TEXT, pattern TEXT, version TEXT, created TEXT, error TEXT,
 PRIMARY KEY(project,source,pattern));
CREATE TABLE IF NOT EXISTS discovery_decisions(
 project TEXT, source TEXT, pattern TEXT, version TEXT, resolved INTEGER, action TEXT,
 basis TEXT, decided TEXT, recurrence TEXT, previous_action TEXT,
 PRIMARY KEY(project,source,pattern));
CREATE TABLE IF NOT EXISTS discovery_scans(
 project TEXT, source TEXT, question TEXT, answer TEXT, ref TEXT, pattern TEXT, title TEXT,
 classification TEXT, observation TEXT, expected_behavior TEXT,
 PRIMARY KEY(project,source,ref,question,answer,pattern));
CREATE TABLE IF NOT EXISTS discovery_runs(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, started TEXT, provider TEXT, size INTEGER,
 state TEXT, duration REAL, patterns INTEGER, error TEXT, completed INTEGER DEFAULT 0, trigger_reason TEXT,
 requests INTEGER, metered INTEGER, inputs INTEGER, outputs INTEGER);
UPDATE discovery_runs SET state='interrupted' WHERE state='running';
"""

BATCH = harness.DEFAULTS["scan_batch"]


def batch_size(config):
    return config["discovery"]["scan_batch"] if "discovery" in config else BATCH


LEGACY_CLASSES = ("User preference", "Product requirement", "Agent execution", "Other")
ASSESS_PROMPT = guidance.text(harness.PROMPTS["assessment"])
SCAN_PROMPT = guidance.text(harness.PROMPTS["scan"])
PROMPT = guidance.text(harness.PROMPTS["diagnosis"])
# This file ships alongside the UI built from the same navigation definition.
_navigation = Path(__file__).with_name("assets") / "navigation.json"
NAVIGATION = json.loads(_navigation.read_text()) if _navigation.is_file() else None


def current_obo():
    return {guidance.MENU: NAVIGATION}


def exchanges(db, config):
    # Keep the previous visible reply and previous user request in the same file.
    # Join all three references so edits to any one invalidate a cached scan.
    return db.execute(
        """WITH messages AS (
             SELECT path,session,stamp,line,role,ref,lag(ref) OVER w AS answer,
                    lag(role) OVER w AS previous
             FROM turns WINDOW w AS (PARTITION BY path ORDER BY pos)
           ), users AS (
             SELECT *, lag(ref) OVER (PARTITION BY path ORDER BY line) AS question
             FROM messages WHERE role='user'
           )
           SELECT u.*, s.pattern, s.title, s.classification, s.observation, s.expected_behavior
           FROM users u
           LEFT JOIN discovery_scans s ON s.project=? AND s.source=? AND s.ref=u.ref
               AND s.question=u.question AND s.answer=u.answer
           WHERE previous='assistant' AND u.question IS NOT NULL
           ORDER BY u.stamp DESC,u.line DESC,u.ref,s.pattern""",
        (config["project"], config["source"]),
    )


def proposes_skill(report):
    return bool(
        report and report.get("new_asset") and report["classification"] == "Skill improvement"
    )


def new_skill_keys(db, config):
    # A new skill proposal changes the unit of evidence to exchanges.
    return {
        row["pattern"]
        for row in db.execute(
            """SELECT pattern FROM discovery_assessments WHERE project=? AND source=?
               AND json_extract(data,'$.classification') = 'Skill improvement'
               AND (coalesce(json_extract(data,'$.new_asset'),json_extract(data,'$.new_skill')) = 1
                    OR json_extract(data,'$.skill_draft') IS NOT NULL)""",
            (config["project"], config["source"]),
        )
    }


def pending(db, config, offset, recheck=False):
    items = []
    refs = []
    scanned = set()
    proposals = new_skill_keys(db, config)
    first = {}
    recurring = set()
    for row in exchanges(db, config):
        if row["pattern"] is not None:
            scanned.add(row["ref"])
            key = row["pattern"]
            unit = row["ref"] if key in proposals else row["session"]
            if key and first.setdefault(key, unit) != unit:
                recurring.add(key)
        if row["pattern"] != ("" if recheck else None):
            continue
        if offset <= len(refs) < offset + batch_size(config):
            items.append(row)
        refs.append(row["ref"])
    return items, refs, len(scanned), len(first) - len(recurring)


def runs(db, config):
    return [
        dict(row)
        for row in db.execute(
            """SELECT started, provider, size, state, duration, patterns, error, completed, trigger_reason,
                      requests, metered, inputs, outputs FROM discovery_runs
               WHERE project=? AND source=? ORDER BY id DESC LIMIT 20""",
            (config["project"], config["source"]),
        )
    ]


def run_provider(config):
    return "Codex" if config["connection"].get("provider") == "codex" else "API"


def scan_metrics(db, config, today, backlog):
    # Runs are stored in UTC. Only completed selections provide comparable timings.
    provider = run_provider(config) if config.get("connection") else None
    first = (today - timedelta(days=6)).isoformat()
    last = today.isoformat()
    daily = defaultdict(float)
    durations = []
    exchanges = failures = limits = 0
    requests = counted = metered = inputs = outputs = 0
    for run in runs(db, config):
        day = run["started"][:10]
        if not first <= day <= last or (provider and run["provider"] != provider):
            continue
        if run["state"] == "failed":
            failures += 1
            error = (run["error"] or "").lower()
            if any(term in error for term in ("usage limit", "rate limit", "quota")):
                limits += 1
        elif run["state"] == "complete" and run["completed"] and run["duration"] is not None:
            durations.append(run["duration"])
            exchanges += run["completed"]
            daily[day] += run["duration"]
            if run["requests"] is not None:
                counted += run["completed"]
                requests += run["requests"]
                metered += run["metered"]
                inputs += run["inputs"]
                outputs += run["outputs"]

    seconds = sum(durations)
    return {
        "provider": provider,
        "completed": len(durations),
        "failures": failures,
        "limits": limits,
        "exchanges": exchanges,
        "median_seconds": median(durations) if durations else None,
        "p95_seconds": sorted(durations)[ceil(len(durations) * 0.95) - 1] if durations else None,
        "requests": requests,
        "counted": counted,
        "metered": metered,
        "inputs": inputs,
        "outputs": outputs,
        "peak_seconds": max(daily.values(), default=0),
        "per_minute": 60 * exchanges / seconds if seconds else None,
        "pending_requests": ceil(backlog / batch_size(config)),
    }


def start_run(db, config, started, size, reason=None):
    scope = (config["project"], config["source"])
    provider = run_provider(config)
    with db:
        run = db.execute(
            """INSERT INTO discovery_runs(project,source,started,provider,size,state,trigger_reason,
                                          requests,metered,inputs,outputs)
               VALUES(?,?,?,?,?,'running',?,0,0,0,0)""",
            (*scope, started, provider, size, reason),
        ).lastrowid
        db.execute(
            """DELETE FROM discovery_runs WHERE id IN (
                 SELECT id FROM discovery_runs WHERE project=? AND source=?
                 ORDER BY id DESC LIMIT -1 OFFSET 20)""",
            scope,
        )
    return run, time.monotonic()


def count_request(db, run, reply):
    usage = (1, reply.inputs, reply.outputs) if isinstance(reply, MeteredReply) else (0, 0, 0)
    db.execute(
        """UPDATE discovery_runs SET requests=requests+1, metered=metered+?,
           inputs=inputs+?, outputs=outputs+? WHERE id=?""",
        (*usage, run[0]),
    )


def update_run(db, run, state, completed, patterns, error=None):
    key, started = run
    db.execute(
        "UPDATE discovery_runs SET state=?,duration=?,completed=?,patterns=?,error=? WHERE id=?",
        (state, time.monotonic() - started, completed, patterns if completed else None, error, key),
    )


def groups(db, config, proposals=None):
    if proposals is None:
        proposals = new_skill_keys(db, config)
    examples = defaultdict(dict)
    for row in exchanges(db, config):
        if key := row["pattern"]:
            unit = row["ref"] if key in proposals else row["session"]
            examples[key].setdefault(unit, row)
    return {key: list(rows.values()) for key, rows in examples.items() if len(rows) >= 2}


@dataclass
class Part:
    refs: list[str]
    signature: str
    recheck: bool = False


@dataclass
class Plan:
    token: str
    scope: str
    parts: list[Part]
    previous: dict[str, tuple[str, str | None]]
    asset_selection: list[dict[str, object]] | None = None


def selected_rows(db, config, refs, recheck=False):
    wanted = set(refs)
    available = {}
    prior = {}
    for row in exchanges(db, config):
        if row["pattern"] == ("" if recheck else None) and row["ref"] in wanted:
            available[row["ref"]] = row
        # An older unclassified example must not erase a later classification.
        elif (key := row["pattern"]) and (key not in prior or prior[key][1] is None):
            prior[key] = (row["title"], row["classification"])
    require(len(available) == len(refs), "Evidence changed. Select exchanges again.")
    # Keep broad and rejected findings from earlier versions out of matching hints.
    for report in db.execute(
        """SELECT a.pattern, json_extract(a.data,'$.classification') AS classification,
                  json_extract(a.data,'$.rating') AS rating, d.pattern AS decided, f.dismissed
           FROM discovery_assessments a
           LEFT JOIN discovery_decisions d USING(project,source,pattern)
           LEFT JOIN discovery_feedback f USING(project,source,pattern)
           WHERE a.project=? AND a.source=?""",
        (config["project"], config["source"]),
    ):
        if report["classification"] not in CLASSES or (
            report["rating"] not in (None, "Valid")
            and not report["decided"]
            and not report["dismissed"]
        ):
            prior.pop(report["pattern"], None)
        elif report["pattern"] in prior:
            prior[report["pattern"]] = (prior[report["pattern"]][0], report["classification"])
    return available, prior


def read_exchanges(config, history, rows):
    def read(ref):
        return excerpt(history.resolve(config, ref)["text"], 1000)

    return [
        {
            "id": f"E{i}",
            "request": read(row["question"]),
            "reply": read(row["answer"]),
            contracts.FOLLOW_UP: read(row["ref"]),
        }
        for i, row in enumerate(rows, 1)
    ]


def request(config, examples, previous, assets=None):
    # New pattern titles can grow the context during a run. Keep every approved
    # exchange and trim only the oldest optional titles if the request grows.
    keys = list(previous)[: harness.effective(config)["previous_pattern_limit"]]
    while True:
        matches = {f"P{i}": key for i, key in enumerate(keys, 1)}
        context = {
            "previous": {label: previous[key][0] for label, key in matches.items()},
            contracts.HISTORY: {label: previous[key][1] for label, key in matches.items()},
            "exchanges": examples,
            guidance.SETUP: current_obo(),
        }
        if assets:
            context["current_assets"] = assets
        try:
            data = model.request(
                config["connection"],
                context,
                guidance.compose(harness.PROMPTS["scan"], context, sources=harness.sources(config)),
                output_tokens=harness.effective(config)["scan_output_tokens"],
            )
            return data, context, matches
        except model.InputTooLarge:
            if not keys:
                raise
            keys = keys[: len(keys) // 2]


def preview(
    db,
    config,
    history,
    refs,
    include_previous,
    token,
    scope,
    max_parts=None,
    *,
    recheck=False,
    assets=None,
):
    available, prior = selected_rows(db, config, refs, recheck)
    previous = (
        {k: prior[k] for k in list(prior)[: harness.effective(config)["previous_pattern_limit"]]}
        if include_previous
        else {}
    )
    parts = []
    approved = {}
    requests = []
    offset = 0
    while offset < len(refs) and (max_parts is None or len(parts) < max_parts):
        subset = refs[offset : offset + batch_size(config)]
        rows = [available[ref] for ref in subset]
        examples = read_exchanges(config, history, rows)
        while True:
            try:
                data, _, matches = request(config, examples, previous, assets)
                break
            except model.InputTooLarge:
                if len(examples) == 1:
                    raise
                examples = examples[: len(examples) // 2]
        size = len(examples)
        parts.append(
            Part(
                subset[:size],
                digest([full_version(rows[:size]), NAVIGATION, examples, assets]),
                recheck,
            )
        )
        approved.update({key: previous[key] for key in matches.values()})
        requests.append(data)
        offset += size
    # Authorise only earlier titles that appeared in the preview.
    return Plan(token, scope, parts, approved), {
        "token": token,
        "endpoint": config["connection"]["endpoint"],
        "allowed": False,
        "data": requests[0],
        "additional": [data["messages"][1]["content"] for data in requests[1:]],
    }


def prepare_part(db, config, history, part, previous, assets=None):
    available, current = selected_rows(db, config, part.refs, part.recheck)
    rows = {f"E{i}": available[ref] for i, ref in enumerate(part.refs, 1)}
    examples = read_exchanges(config, history, rows.values())
    require(
        digest([full_version(rows.values()), NAVIGATION, examples, assets]) == part.signature,
        "Evidence changed. Review the request again.",
    )
    allowed = {key: title for key, title in previous.items() if current.get(key) == title}
    data, context, matches = request(config, examples, allowed, assets)
    return data, context, rows, matches


def check_assessment(value):
    fields = contracts.ASSESSMENT.keys()
    require(
        isinstance(value, dict)
        and set(value) == fields
        and all(
            isinstance(v, str) and v.strip()
            for k, v in value.items()
            if k not in ("target", "new_asset")
        )
        and isinstance(value["new_asset"], bool)
        and (
            value["target"] is None
            or (
                not value["new_asset"]
                and isinstance(value["target"], str)
                and 0 < len(value["target"]) <= 255
                and value["target"] == value["target"].strip()
                and value["target"].isprintable()
                and not re.search(r"[/\\]", value["target"])
                and value["target"] not in (".", "..")
            )
        )
        and value["classification"] in CLASSES
        and value["status"] in STATUSES,
        "Invalid discovery assessment. Review the selection and try again.",
    )
    return value


def draft_name(text):
    _, body, meta = skills.split(text)
    name = meta["name"]
    require(
        re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) and len(name) <= 64 and body.strip(),
        "Invalid skill draft. Review the selection and try again.",
    )
    return name


def distinct_requests(examples):
    texts = (e.get(contracts.FOLLOW_UP) or e.get("feedback", "") for e in examples)
    return len({" ".join(text.casefold().split()) for text in texts if text.strip()}) >= 2


def assessment_attempt(db, config, key, version):
    row = db.execute(
        """SELECT created,error FROM discovery_attempts
           WHERE project=? AND source=? AND pattern=? AND version=?""",
        (config["project"], config["source"], key, version),
    ).fetchone()
    return dict(row) if row else None


def record_attempt(db, config, key, version, created, error=None):
    # A validated null assessment is distinct from a failed request. Neither replaces advice.
    with db:
        db.execute(
            "INSERT OR REPLACE INTO discovery_attempts VALUES(?,?,?,?,?,?)",
            (config["project"], config["source"], key, version, created, error),
        )


def assessment(db, config, key):
    row = db.execute(
        "SELECT data FROM discovery_assessments WHERE project=? AND source=? AND pattern=?",
        (config["project"], config["source"], key),
    ).fetchone()
    if not row:
        return None
    report = json.loads(row[0])
    report.setdefault("target", None)
    # Earlier reports omitted false and sometimes stored the navigation hint twice.
    report.setdefault("new_asset", report.pop("new_skill", bool(report.get("skill_draft"))))
    if "dependencies" in report:
        report.pop("navigation_check", None)
    return report


def navigation_scope(text):
    """Track the parts of Obo's navigation mentioned in a finding or its evidence."""
    text = text.casefold()
    # "Open more files" does not refer to the More menu.
    end = r"(?=\s*(?:$|[.,:;!?→>])|\s+(?:and|then|to)\b)"
    home = bool(
        re.search(
            r"\b(main tabs?|primary tabs?|top[- ]level tabs?|tab bar|main navigation|home view|primary interface)\b",
            text,
        )
    )
    more = bool(
        re.search(rf"\bmore menu\b|\bmore\s*[→>]|\b(?:in|under|open|select|click) more{end}", text)
    )
    for area, labels in (NAVIGATION or {}).items():
        for label in labels if isinstance(labels, list) else [labels]:
            name = re.escape(label.casefold())
            if re.search(rf"\b{name} tab\b|\b(?:open|select|choose|go to) {name}{end}", text):
                if area == "more":
                    more = True
                else:
                    home = True
    if home and more:
        return "both"
    if home or more:
        return "home" if home else "more"
    return "both" if re.search(r"\bnavigation\b", text) else None


def dependencies(title, report, examples=(), *, observation=None):
    """Keep a local list of facts that can change the result of this check."""
    report = report or {}
    text = title + " " + (observation or report.get("observation", ""))
    navigation_text = "\n".join(
        [
            text,
            report.get("recommendation", ""),
            report.get("next_step", ""),
            *(
                e[k]
                for e in examples
                for k in ("request", "feedback", contracts.FOLLOW_UP)
                if k in e
            ),
        ]
    )
    nav = navigation_scope(navigation_text)
    return {"navigation": nav}


def implementation(scope):
    facts = {}
    for field in ("home", "more"):
        if scope["navigation"] in (field, "both"):
            facts[field] = (NAVIGATION or {}).get(field)
    if "home" in facts and NAVIGATION:
        for tab in ("discoveries", "terminal", "metrics", "evolution"):
            if tab in NAVIGATION:
                facts[tab] = NAVIGATION[tab]
    return facts


def decision(db, config, key):
    return db.execute(
        "SELECT * FROM discovery_decisions WHERE project=? AND source=? AND pattern=?",
        (config["project"], config["source"], key),
    ).fetchone()


def basis(title, report):
    scope = (report or {}).get("dependencies") or dependencies(title, report)
    return json.dumps({"scope": scope, "facts": implementation(scope)})


def upgrade_decisions(db, config):
    # Keep older decisions and track their individual dependencies from this upgrade.
    if config:
        for key, rows in groups(db, config).items():
            report = assessment(db, config, key)
            if not report or "dependencies" in report:
                continue
            report["dependencies"] = dependencies(rows[0]["title"], report)
            if legacy_nav := report.pop("navigation_check", None):
                report["dependencies"]["navigation"] = legacy_nav
            current = version(rows, report)
            legacy = full_version(rows)
            scope = (config["project"], config["source"], key)
            db.execute(
                """UPDATE discovery_feedback SET diagnosis=json_set(diagnosis,'$.version',?)
                   WHERE project=? AND source=? AND pattern=? AND json_extract(diagnosis,'$.version')=?""",
                (current, *scope, legacy),
            )
            if report["version"] == legacy:
                report["version"] = current
            db.execute(
                "UPDATE discovery_assessments SET data=? WHERE project=? AND source=? AND pattern=?",
                (json.dumps(report), *scope),
            )
    for row in db.execute(
        """SELECT d.*, (SELECT title FROM discovery_scans s WHERE s.project=d.project
           AND s.source=d.source AND s.pattern=d.pattern LIMIT 1) AS title
           FROM discovery_decisions d WHERE basis IS NULL"""
    ).fetchall():
        key = row["pattern"]
        report = assessment(db, row, key)
        db.execute(
            """UPDATE discovery_decisions SET basis=?, decided=?
               WHERE project=? AND source=? AND pattern=?""",
            (
                basis(row["title"] or "", report),
                datetime.now(UTC).isoformat(),
                row["project"],
                row["source"],
                key,
            ),
        )


def cited_target(name, examples):
    """Only use names in this finding's approved evidence, never the whole batch."""
    if not name:
        return None
    literal = re.compile(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])")
    for example in examples:
        if any(
            literal.search(example.get(k, ""))
            for k in ("request", "reply", "feedback", contracts.FOLLOW_UP)
        ):
            return name
        if any(skill.get("name") == name for skill in example.get("observed_skills", [])):
            return name
    return None


def save_assessment(
    db, config, key, value, refs, rows, created, examples, *, matched=False, assets=None
):
    # A different exchange in the same batch cannot supply a source for this pattern.
    value = value.copy()
    name = value["target"]
    value["target"] = cited_target(name, examples)
    if assets:
        value["asset_context"] = digest(assets)
        # A name-only listing does not establish responsibility. An explicitly shared
        # definition can support a target even when the conversation omitted its name.
        candidates = [
            item
            for item in assets["items"]
            if item["name"] == name and item["kind"] + " improvement" == value["classification"]
        ]
        if len(candidates) == 1 and candidates[0].get("text", "").strip():
            value["target"] = name
    if proposes_skill(value):
        require(distinct_requests(examples), "Select two distinct requests for a new skill.")
    observation = rows[0]["observation"]
    # Preserve a legacy observation before reassessment replaces its only copy.
    if (
        not observation
        and (previous := assessment(db, config, key))
        and previous.get("observation")
        and previous["version"] == version(rows, previous)
    ):
        observation = previous["observation"]
        db.executemany(
            """UPDATE discovery_scans SET observation=?
               WHERE project=? AND source=? AND pattern=? AND ref=? AND observation IS NULL""",
            [
                (observation, config["project"], config["source"], key, ref)
                for ref in previous["citations"]
            ],
        )
    value["dependencies"] = dependencies(rows[0]["title"], value, examples, observation=observation)
    result = {
        **value,
        "citations": refs,
        "version": version(rows, value),
        "created": created,
        "model": config["connection"]["model"],
        "matched": matched,
    }
    db.execute(
        "INSERT OR REPLACE INTO discovery_assessments VALUES(?,?,?,?)",
        (config["project"], config["source"], key, json.dumps(result)),
    )
    db.execute(
        "DELETE FROM discovery_attempts WHERE project=? AND source=? AND pattern=?",
        (config["project"], config["source"], key),
    )
    db.execute(
        """DELETE FROM discovery_decisions WHERE project=? AND source=? AND pattern=?
           AND resolved=0 AND action IS NULL AND previous_action IS NULL""",
        (config["project"], config["source"], key),
    )
    return result


def title_reference(text, title):
    """A copied discovery title, optionally wrapped in a request to review it."""

    def words(value):
        return " ".join(re.findall(r"\w+", value.casefold()))

    message = words(text)
    if re.fullmatch(
        r"(?:(?:can you|could you|please) )?(?:check|review|explain|discuss|help me with) "
        r"(?:(?:the|this|these|my) )?(?:\d+ )?(?:discoveries|discovery|findings?|needs assessment|needs review|action needed|verification queue|suggested improvements|problems encountered)",
        message,
    ):
        return True
    label = words(title)
    if not label:
        return False
    return bool(
        re.fullmatch(
            r"(?:(?:can you |could you )?(?:please )?(?:help me with|check|explain|review|"
            r"discuss|look at|what about|what does) )?(?:(?:this |the )?(?:discovery|finding) )?"
            + re.escape(label)
            + r"(?: mean| please)?",
            message,
        )
    )


def fresh_correction(stamp, decided, quote, text, title):
    # The model must point to the user's own words, outside a quoted title.
    if not quote or quote not in text or quote.casefold() in title.casefold():
        return False
    if not decided:
        return True
    try:
        return datetime.fromisoformat(stamp) > datetime.fromisoformat(decided)
    except (ValueError, TypeError):
        return False


def parse_scan(db, config, context, rows, matches, result):
    error = "Invalid discovery patterns or citations. Review the request and try again."
    require(isinstance(result, dict) and set(result) == {"patterns"}, error)
    patterns = result["patterns"]
    require(isinstance(patterns, list) and len(patterns) <= 32, error)
    labels = defaultdict(dict)
    follow_ups = {e["id"]: e[contracts.FOLLOW_UP] for e in context["exchanges"]}
    references = {
        i
        for i, text in follow_ups.items()
        if any(title_reference(text, title) for title in context["previous"].values())
    }
    seen = {}
    reports = {}
    recurrences = {}
    for pattern in patterns:
        require(isinstance(pattern, dict), error)
        ids = pattern.get("citations")
        require(
            isinstance(ids, list)
            and ids
            and all(isinstance(i, str) and i in rows for i in ids)
            and len(set(ids)) == len(ids),
            error,
        )
        fields = set(pattern) - {"observation", "expected_behavior"}
        report = pattern.get("assessment")
        if isinstance(report, dict) and report.get("classification") in LEGACY_CLASSES:
            # Ignore a broad label without losing valid findings in the same batch.
            continue
        if "assessment" in pattern:
            report = check_assessment(report)
            fields.remove("assessment")
            category = report["classification"]
        else:
            category = None
        observation = pattern.get("observation")
        expected = pattern.get("expected_behavior")
        require(all(isinstance(s, str) and s.strip() for s in (observation, expected)), error)
        if fields - {"recurrence"} == {"match", "citations"}:
            match = pattern["match"]
            require(isinstance(match, str) and match in matches, error)
            key, title = matches[match], context["previous"][match]
            require(
                context[contracts.HISTORY][match] in (None, category),
                "Invalid discovery assessment. Preserve the earlier category.",
            )
            proof = pattern.get("recurrence", {})
            require(
                isinstance(proof, dict)
                and all(
                    i in pattern["citations"] and isinstance(quote, str)
                    for i, quote in proof.items()
                ),
                error,
            )
            saved = decision(db, config, key) if db is not None else None
            protected = saved and (saved["resolved"] or saved["action"])
            decided = saved["decided"] if saved and protected else None
            ids = [i for i in ids if i not in references]
            if decided or "recurrence" in pattern:
                ids = [
                    i
                    for i in ids
                    if fresh_correction(
                        rows[i]["stamp"],
                        decided,
                        proof.get(i, "").strip(),
                        follow_ups[i],
                        title,
                    )
                ]
                if ids and protected:
                    recurrences[key] = max(rows[i]["stamp"] for i in ids)
            if not ids:
                continue
        else:
            require(fields == {"title", "citations"} and (not report or len(ids) >= 2), error)
            title = pattern["title"]
            require(
                isinstance(title, str) and title.isprintable() and 0 < len(title.strip()) <= 240,
                error,
            )
            title = title.strip()
            ids = [i for i in ids if i not in references]
            if not ids:
                continue
            key = digest([category, title, sorted(rows[i]["ref"] for i in ids)])
        require(key not in seen, error)
        seen[key] = (title, category)
        # Never attribute a mixed summary to just the surviving citations.
        if ids != pattern["citations"]:
            observation = expected = None
        elif report:
            reports[key] = (
                report,
                [rows[i]["ref"] for i in ids],
                "match" in pattern,
                [e for e in context["exchanges"] if e["id"] in ids],
            )
        for i in ids:
            labels[i][key] = (title, category, observation, expected)

    return labels, seen, reports, recurrences


def save_scan(db, config, context, rows, matches, result, created, *, recheck=False):
    labels, seen, reports, recurrences = parse_scan(db, config, context, rows, matches, result)
    if recheck:
        # Replace only the approved negatives, atomically with their new results.
        db.executemany(
            """DELETE FROM discovery_scans WHERE project=? AND source=? AND pattern=''
               AND ref=? AND question=? AND answer=?""",
            [
                (config["project"], config["source"], r["ref"], r["question"], r["answer"])
                for r in rows.values()
            ],
        )
    # Save negative results too, so a later retry skips every completed exchange.
    db.executemany(
        """INSERT INTO discovery_scans(project,source,question,answer,ref,pattern,title,
               classification,observation,expected_behavior) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        [
            (
                config["project"],
                config["source"],
                row["question"],
                row["answer"],
                row["ref"],
                key,
                *finding,
            )
            for label, row in rows.items()
            for key, finding in (labels[label] or {"": ("", None, None, None)}).items()
        ],
    )
    if reports:
        proposals = new_skill_keys(db, config)
        for key, (report, _, _, examples) in reports.items():
            if proposes_skill(report):
                if distinct_requests(examples):
                    proposals.add(key)
                else:
                    report["new_asset"] = False
        recurring = groups(db, config, proposals)
        for key, (report, refs, matched, examples) in reports.items():
            # A title match with limited evidence cannot revoke a prior proposal.
            if key in proposals and not proposes_skill(report):
                continue
            if key in recurring:
                save_assessment(
                    db,
                    config,
                    key,
                    report,
                    refs,
                    recurring[key],
                    created,
                    examples,
                    matched=matched,
                    assets=context.get("current_assets"),
                )
    for key, stamp in recurrences.items():
        db.execute(
            """UPDATE discovery_decisions SET recurrence=?
               WHERE project=? AND source=? AND pattern=?""",
            (stamp, config["project"], config["source"], key),
        )
    return seen


def feedback(db, config, key):
    row = db.execute(
        "SELECT dismissed, diagnosis FROM discovery_feedback WHERE project=? AND source=? AND pattern=?",
        (config["project"], config["source"], key),
    ).fetchone()
    if not row:
        return False, None
    return bool(row[0]), json.loads(row[1]) if row[1] else None


def placement(saved, current, report, rows):
    if (
        not report
        and not saved
        and any(row["classification"] is None and row["observation"] for row in rows)
    ):
        return "verify", "The asset category is undetermined. Assess the supporting examples.", None
    # Keep rejected legacy findings out of the queue without overriding user decisions.
    if not saved and report and report.get("rating") not in (None, "Valid"):
        return "earlier", "Earlier evidence did not support this finding as proposed.", None
    # A changed local fact may invalidate a resolution, but cannot establish scope.
    if saved or report:
        result = _check_resolution(saved, current, report, rows)
        if result[0] == "resolved" or (report and report.get("classification") in CLASSES):
            return result
    return "earlier", "Reassess these examples to check for a specific improvement.", None


def _check_resolution(saved, current, report, rows):
    if saved:
        if saved["recurrence"]:
            return (
                "verify",
                f"A follow-up on {saved['recurrence'][:10]} may report the problem again. Check the new evidence.",
                None,
            )
        baseline = json.loads(saved["basis"])
        facts = implementation(baseline["scope"])
        for field in ("home", "discoveries", "terminal", "metrics", "more"):
            if facts.get(field) != baseline["facts"].get(field):
                return "verify", "Obo’s navigation changed. Check the current interface.", None
        if any(k == "policy" or k.startswith("source:") for k in baseline["facts"]):
            return "verify", "The previous source check is obsolete. Reassess this finding.", None
        if saved["resolved"]:
            return "resolved", "You confirmed this was resolved.", None
        if saved["action"] and report and report.get("new_asset"):
            kind = report["classification"].removesuffix(" improvement").lower()
            return "inbox", f"You confirmed the need for this {kind}.", saved["action"]
        if saved["action"]:
            return "inbox", "You confirmed the problem still exists.", saved["action"]
        return "verify", "Reopened for verification.", None
    fresh = report["version"] == current
    if not fresh:
        return "verify", "The assessment needs a fresh check.", None
    if report.get("new_asset"):
        kind = report["classification"].removesuffix(" improvement").lower()
        return "verify", f"Check whether an existing {kind} already covers this need.", None
    return "verify", "The conversations don’t establish whether this still happens.", None


def cards(db, config):
    cards = []
    for key, rows in groups(db, config).items():
        title = rows[0]["title"]
        dismissed, diagnosis = feedback(db, config, key)
        report = assessment(db, config, key)
        current = version(rows, report)
        saved = decision(db, config, key)
        if dismissed:
            status, bucket, reason, action = "dismissed", "dismissed", "", None
        else:
            bucket, reason, action = placement(saved, current, report, rows)
            status = "analysed" if diagnosis else "new"
            if any(r and r["version"] != current for r in (report, diagnosis)):
                status = "changed"
        # Older ratings used the observation saved inside the assessment.
        rating_fields = [
            (report or {}).get("classification"),
            (report or {}).get("observation", rows[0]["observation"]),
            (report or {}).get("recommendation"),
            (report or {}).get("citations"),
        ]
        if report and report.get("new_asset"):
            # Preserve the fingerprint of earlier manual skill ratings.
            rating_fields.append("new_skill" if proposes_skill(report) else "new_asset")
        if report and report.get("target"):
            rating_fields.append(report["target"])
        cards.append(
            {
                "id": key,
                "title": title,
                "count": len({row["session"] for row in rows}),
                "status": status,
                "bucket": bucket,
                "reason": reason,
                "action": action,
                "previous_action": (saved["action"] or saved["previous_action"])
                if saved and bucket in ("verify", "earlier")
                else None,
                "classification": report.get("classification") if report else None,
                "target": report["target"] if report and report["version"] == current else None,
                "version": current,
                "legacy_rating": report.get("rating")
                if report and report["version"] == current
                else None,
                "rating_version": digest([current, key, title, rating_fields]),
            }
        )
    return sorted(cards, key=itemgetter("count"), reverse=True)


def exchange_refs(rows):
    return [[row["question"], row["answer"], row["ref"]] for row in rows]


def full_version(rows):
    return digest(exchange_refs(rows))


def version(rows, report):
    if report and "dependencies" not in report:
        return full_version(rows)
    scope = report["dependencies"] if report else dependencies(rows[0]["title"], None)
    return digest([exchange_refs(rows), implementation(scope)])


def focus(text, tokens):
    """Find a dense match even when a logged reply is a single long line."""
    if not tokens:
        return None
    best, position = 0, None
    for start in range(0, len(text), 90):
        window = text[start : start + 180]
        matches = tokens & skills.terms(window)
        if len(matches) > best:
            best = len(matches)
            position = start + min(window.casefold().index(word) for word in matches)
    return position


def highlight(example, title):
    turns = [example[key] for key in ("request", "reply", "correction")]
    for turn in turns:
        text = turn["text"]
        if len(text) <= 420:
            continue
        tokens = skills.terms(title + " " + " ".join(t["text"] for t in turns if t is not turn))
        position = focus(text, tokens)
        if position is None:
            turn["excerpt"] = excerpt(text, 400)
        else:
            start = min(max(0, position - 130), len(text) - 420)
            turn["excerpt"] = (
                ("…" if start else "")
                + text[start : start + 420]
                + ("…" if start + 420 < len(text) else "")
            )


def instruction(text, tokens):
    head, body, meta = skills.split(text)
    return passage(body, tokens, head.count("\n"), excerpt(meta["description"], 300))


def passage(body, tokens, offset_lines=0, description=""):
    lines = body.splitlines()
    if not lines:
        return {"description": description}
    index = max(range(len(lines)), key=lambda i: len(skills.terms(lines[i]) & tokens))
    best = lines[index]
    offset = focus(best, tokens)
    if offset is None:
        return {"description": description}
    start = min(max(0, offset - 100), max(0, len(best) - 420))
    passage = (
        ("…" if start else "")
        + best[start : start + 420]
        + ("…" if start + 420 < len(best) else "")
    )
    before = "\n".join(lines[max(0, index - 3) : index])[-500:]
    after = "\n".join(lines[index + 1 : index + 4])[:500]
    return {
        "line": offset_lines + index + 1,
        "passage": passage,
        "context": f"{before}\n{passage}\n{after}".strip(),
        "description": description,
    }


def excerpt(text, limit=1600):
    if len(text) <= limit:
        return text
    return text[: limit // 2] + "\n[… excerpt shortened …]\n" + text[-limit // 2 :]


def context(detail, refs, assets=None):
    examples = [
        {
            "id": item["correction"]["ref"],
            "request": excerpt(item["request"]["text"]),
            "reply": excerpt(item["reply"]["text"]),
            "feedback": excerpt(item["correction"]["text"]),
            "observed_skills": [
                {k: skill[k] for k in ("name", "event", "line", contracts.ALIAS) if k in skill}
                for skill in item["skills"]
                if skill["managed"]
            ],
        }
        for item in detail["examples"]
        if item["correction"]["ref"] in refs
    ]
    if not examples or len(examples) != len(refs):
        raise Problem("Choose examples from the current discovery.")
    result = {"examples": examples, guidance.SETUP: current_obo()}
    if assets:
        result["current_assets"] = assets
    category = (detail["assessment"] or {}).get("classification")
    if category in CLASSES:
        result["classification"] = category
    if (detail["assessment"] or {}).get("new_asset"):
        result[contracts.NEW_ASSET] = True
    return result


def valid_citations(citations, refs):
    return (
        isinstance(citations, list)
        and all(isinstance(item, str) for item in citations)
        and sorted(citations) == sorted(refs)
    )


def validate_assessment(value, refs):
    require(
        isinstance(value, dict)
        and set(value) == {"assessment", "citations"}
        and valid_citations(value["citations"], refs),
        "Invalid assessment or missing citations. Review the examples and try again.",
    )
    if value["assessment"] is None:
        return None
    return check_assessment(value["assessment"])


def validate(value, refs):
    if (
        isinstance(value, dict)
        and set(value) == {"finding", "citations"}
        and value["finding"] is None
        and valid_citations(value["citations"], refs)
    ):
        return None
    fields = {"classification", "finding", "explanation", "uncertainty", "next_step"}
    if not (
        isinstance(value, dict)
        and set(value) == fields | {"citations"}
        and value["classification"] in CLASSES
        and all(isinstance(value[k], str) and value[k].strip() for k in fields)
        and valid_citations(value["citations"], refs)
    ):
        raise Problem("Invalid diagnosis or missing citations. Review the examples and try again.")
    return value
