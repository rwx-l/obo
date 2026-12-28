"""Local, read-only conversations about one discovery."""

from dataclasses import dataclass
from typing import Any

from . import discovery, guidance, model
from .common import digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discussions(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, pattern TEXT, context TEXT,
 created TEXT, model TEXT, question TEXT, reply TEXT);
CREATE INDEX IF NOT EXISTS discussion_by_pattern ON discussions(project,source,pattern,id);
"""

PROMPT = guidance.text("system-prompts/discovery-discussion.md")


def evidence(detail, refs):
    context = discovery.context(detail, refs)
    if not detail["confirmed"]:
        context["verification_required"] = True
        return context
    # A summary can describe an excluded conversation. Only send it when all
    # of its sources are selected and the underlying pattern is still current.
    for name in ("assessment", "diagnosis"):
        report = detail[name]
        if (
            report
            and report["version"] == detail["version"]
            and set(report["citations"]) <= set(refs)
        ):
            context[name] = {
                k: v
                for k, v in report.items()
                if k not in ("version", "model", "created", "dependencies", "rating")
            }
    draft = detail.get("draft")
    if draft and "assessment" in context and set(draft["citations"]) <= set(refs):
        context["skill_draft"] = draft["skill_draft"]
    return context


@dataclass
class Plan:
    token: str
    key: str
    refs: list[str]
    signature: str
    context: dict[str, Any]
    sources: list[dict[str, Any]]


def payload(context, sources, question):
    questions = [question, *(pair["question"] for pair in context["previous"])]
    matches = discovery.mentioned(sources, questions)
    result = {**context, "question": question}
    if matches:
        result["question_registered_sources"] = matches
    return result


def prepare(db, config, key, context, sources):
    settings = config["connection"]
    fingerprint = digest([settings, context, sources])
    rows = db.execute(
        """SELECT id, context, created, model, question, reply FROM discussions
           WHERE project=? AND source=? AND pattern=? ORDER BY id""",
        (config["project"], config["source"], key),
    ).fetchall()
    messages = [{k: row[k] for k in ("created", "model", "question", "reply")} for row in rows]
    # Keep the local thread intact. Give the model only a recent, contiguous
    # suffix with identical context and provider, leaving room for a question.
    previous = []
    for row in reversed(rows[-guidance.REQUESTS["discussion_turns"] :]):
        if row["context"] != fingerprint or not settings:
            break
        candidate = [{"question": row["question"], "reply": row["reply"]}, *previous]
        try:
            model.request(
                settings, payload({**context, "previous": candidate}, sources, "x" * 8000), PROMPT
            )
        except model.InputTooLarge:
            break
        previous = candidate
    state = {"messages": messages, "context": {**context, "previous": previous}, "prompt": PROMPT}
    return state, digest([fingerprint, rows[-1]["id"] if rows else None]), fingerprint


def save(db, config, key, fingerprint, created, question, result):
    require(
        isinstance(result, dict)
        and set(result) == {"reply"}
        and isinstance(result["reply"], str)
        and result["reply"].strip(),
        "Invalid discussion reply. Review your message and try again.",
    )
    with db:
        db.execute(
            """INSERT INTO discussions(project,source,pattern,context,created,model,question,reply)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                config["project"],
                config["source"],
                key,
                fingerprint,
                created,
                config["connection"]["model"],
                question,
                result["reply"].strip(),
            ),
        )
