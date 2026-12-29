"""Local, read-only conversations about one discovery."""

from dataclasses import dataclass
from typing import Any

from . import contracts, discovery, guidance, model
from . import discovery_harness as harness
from .common import digest, require

SCHEMA = """
CREATE TABLE IF NOT EXISTS discussions(
 id INTEGER PRIMARY KEY, project TEXT, source TEXT, pattern TEXT, context TEXT,
 created TEXT, model TEXT, question TEXT, reply TEXT);
CREATE INDEX IF NOT EXISTS discussion_by_pattern ON discussions(project,source,pattern,id);
"""

PROMPT = guidance.text(harness.PROMPTS["discussion"])


def evidence(detail, refs, assets=None):
    context = discovery.context(detail, refs, assets)
    if not detail["confirmed"]:
        context[contracts.VERIFY] = True
        return context
    # A summary can describe an excluded conversation. Only send it when all
    # of its sources are selected and the underlying pattern is still current.
    for name in ("assessment", "diagnosis"):
        report = detail[name]
        if (
            report
            and report["version"] == detail["version"]
            and set(report["citations"]) <= set(refs)
            and (not report.get("asset_context") or report["asset_context"] == digest(assets))
        ):
            context[name] = {
                k: v
                for k, v in report.items()
                if k
                not in ("version", "model", "created", "dependencies", "rating", "asset_context")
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
    asset_selection: list[dict[str, object]] | None = None


def payload(context, question):
    return {**context, "question": question}


def prepare(db, config, key, context, *, measure_to=None, trial=None):
    settings = config["connection"]
    prompt = guidance.compose(harness.PROMPTS["discussion"], context)
    if settings and context.get("current_assets"):
        # Reject an oversized selection while the picker is still open.
        model.request(settings, payload({**context, "previous": []}, ""), prompt)
    fingerprint = digest([settings, context])
    rows = db.execute(
        """SELECT id, context, created, model, question, reply FROM discussions
           WHERE project=? AND source=? AND pattern=? ORDER BY id""",
        (config["project"], config["source"], key),
    ).fetchall()
    messages = [{k: row[k] for k in ("created", "model", "question", "reply")} for row in rows]
    limit = harness.effective(config)["discussion_turns"]
    depth = max(limit, measure_to or 0)
    available = recent(config, context, rows, fingerprint, prompt, limit=depth)
    # The wider suffix stays local unless a live trial explicitly permits it.
    previous = available[-limit:] if limit else []
    state = {"messages": messages, "context": {**context, "previous": previous}, "prompt": prompt}
    if depth > limit:
        state["history_fit"] = {"limit": depth, "extra": len(available) - len(previous)}
        if trial and len(available) > limit:
            state["trial"] = trial
            state["context"]["previous"] = available
    signature = digest(
        [
            fingerprint,
            rows[-1]["id"] if rows else None,
            state.get("trial"),
            state["context"]["previous"],
        ]
    )
    return state, signature, fingerprint


def recent(config, context, rows, fingerprint, prompt, *, limit=None):
    settings = config["connection"]
    if limit is None:
        limit = harness.effective(config)["discussion_turns"]
    # Keep the local thread intact. Give the model only a recent, contiguous
    # suffix with identical context and provider, leaving room for a question.
    previous = []
    for row in reversed(rows[-limit:] if limit else []):
        if row["context"] != fingerprint or not settings:
            break
        candidate = [{"question": row["question"], "reply": row["reply"]}, *previous]
        try:
            model.request(settings, payload({**context, "previous": candidate}, "x" * 8000), prompt)
        except model.InputTooLarge:
            break
        previous = candidate
    return previous


def validate(result):
    require(
        isinstance(result, dict)
        and set(result) == {"reply"}
        and isinstance(result["reply"], str)
        and result["reply"].strip(),
        "Invalid discussion reply. Review your message and try again.",
    )
    return result["reply"].strip()


def save(db, config, key, fingerprint, created, question, result):
    reply = validate(result)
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
                reply,
            ),
        )
