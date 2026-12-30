"""Trusted wire formats for Obo's model requests. Never interpolate evidence here."""

import json

# The same keys are used when building the request and explaining it to the model.
HISTORY = "previous_classifications"
FOLLOW_UP = "follow_up"
NEW_ASSET = "new_asset"
VERIFY = "verification_required"
SCOPE = "workflow_scope"
LINES = "selected_lines"
EDITS = "edits_allowed"
ALIAS = "via_alias"

ASSESSMENT = {
    "classification": "Instruction improvement",
    "target": "AGENTS.md",
    "status": "Unclear",
    NEW_ASSET: False,
    "recommendation": "supported change and scope or verification only",
    "reasoning": "supporting evidence",
    "exceptions": "limits",
    "next_step": "check and expected result",
}
FULL = f"""Full "assessment" requires all eight fields. Use nonempty strings except for
"{NEW_ASSET}" (boolean, true for a proposed addition, false otherwise) and "target" (null for new or unknown).
{json.dumps(ASSESSMENT, separators=(",", ":"))}"""

REVIEW = """Return ONLY one JSON object.
{"decision":"edit|no_change|needs_context","reason":"specific diagnosis",
"uncertainty":"remaining uncertainty","citations":["each selected id verbatim exactly once"],
"instruction":"current passage or gap","task":"concrete verification in a fresh session",
"expected":"observable result","preserve":"regression case"}
Use "no_change" when covered and "needs_context" for missing or conflicting evidence.
Only for "edit" add strings "old" (unique exact nonempty passage) and "replacement".
Escape line breaks in JSON."""

# These blocks belong only to the named workflow. A template cannot select another format.
INTEGRITY_CHECKS = (
    "Completeness",
    "Scope",
    "Redundancy",
    "Consistency",
    "Grounding",
    "Compatibility",
    "Drift",
    "Necessity",
)
FORMATS = {
    "system-prompts/problem-review.md": """Return only a JSON object with exactly these fields.
{"problem":"suspected problem or gap in evidence","cause":"possible explanation",
"fix":"conditional proposal","check":"specific test and expected outcome"}
Use single-line strings of 1 to 400 characters. For an evidence check alone,
set both "cause" and "fix" to null.""",
    "system-prompts/discovery-audit.md": """Return only a JSON object with exactly two fields.
"issue" must be one of clear, missed, inaccurate, unsupported, unnecessary, uncertain, consequential.
"example" must be null for clear. Otherwise give the one-based integer position of the most
relevant exchange or example in the original input, counting from 1. Do not quote the evidence.""",
    "system-prompts/experiment.md": """Return only a JSON object with exactly these fields.
{"field":"allowed setting name","value":1,"hypothesis":"prediction or reason to decline"}
Use a different integer from the current value. To decline set both field and value to null.
When the request includes `editable_guidance`, also return "guidance". Use null for a setting
change or a decline. For a guidance edit set field and value to null and give
{"file":"supplied file name","old":"exact passage that occurs once","new":"replacement"}.
An empty "new" deletes the passage. Neither string can contain braces.""",
    "system-prompts/practice-case.md": """Return only a JSON object with exactly "weakness", "case" and "control".
{"weakness":"the decision the operation gets wrong",
"case":{"change":"Instruction improvement","examples":[
{"request":"user request","reply":"agent reply","follow_up":"user follow-up"}
]},
"control":{"change":null,"examples":[...]}
}
Give two to four examples in each item. Use single-line strings of 1 to 300 characters
without braces. "change" is one of Spec improvement, Instruction improvement, Skill improvement,
Harness improvement or System prompt improvement, or null when the follow-ups establish no
reusable change. The case and the control need different decisions. For a missed or
inaccurate weakness the case needs a change. For an unnecessary or unsupported weakness
it needs null. Scans and discussions are scored only on change versus null.
To decline, give the reason in "weakness" and set "case" and "control" to null.""",
    "system-prompts/practice-check.md": """Return only a JSON object with one field, "labels".
Map each supplied item id to Spec improvement, Instruction improvement, Skill improvement,
Harness improvement or System prompt improvement, or to null when no reusable change is
established. For example {"labels":{"A":"Skill improvement","B":null}
}""",
    "system-prompts/integrity-review.md": """Return only a JSON object with "limits" (a nonempty string)
and "findings" (up to eight objects, empty if none). Each finding must contain exactly
"asset" (supplied id such as A1), "quote" (exact contiguous text from that asset),
"reason", "action" and "check" (one of """
    + ", ".join(INTEGRITY_CHECKS)
    + """).
Use nonempty strings up to 600 characters. Do not include secrets or private paths.""",
    "system-prompts/discovery-scan.md": f"""Earlier categories are in `{HISTORY}`. Each exchange's user follow-up is `{FOLLOW_UP}`.
Return ONLY a JSON object with a "patterns" array. Return {{"patterns":[]}} when nothing qualifies.
Every pattern requires "observation", "expected_behavior", "citations" and either "title" or "match".
{{"title":"Wrong installer for project dependencies","citations":["E1"],
"observation":"The reply contains `pip install pytest`.","expected_behavior":"Use uv for this project."}}
When assessment is required, add "assessment" to the pattern. Only that object contains "classification".
Otherwise omit "assessment".
For an equivalent earlier pattern, use "match":"P1" instead of "title".
For matches include "recurrence" mapping new citations to verbatim follow-up quotes,
e.g. {{"E1":"You used pip again"}}. Use {{}} when none qualify.
{FULL}""",
    "system-prompts/discovery-assessment.md": f"""In the request, `{NEW_ASSET}` marks a proposed addition when true.
Return ONLY a JSON object with "assessment" (null if unsupported) and "citations" (array of ids).
{FULL}""",
    "system-prompts/discovery-diagnosis.md": """Return ONLY a JSON object.
If no qualifying pattern is supported, return {"finding":null,"citations":["example id"]}.
Otherwise return
{"classification":"Instruction improvement","finding":"short title naming the change or gap to verify",
"explanation":"evidence and expected behavior","uncertainty":"limitations",
"next_step":"one concrete check","citations":["example id"]}""",
    "system-prompts/discovery-discussion.md": f"""Verify first when `{VERIFY}` is true.
Return ONLY a JSON object with one nonempty string, {{"reply":"your answer"}}.""",
    "system-prompts/file-review.md": f"""The supplied responsibility is `{SCOPE}` when present.
When `{LINES}` is present, `file` contains only that excerpt.
Only propose an edit when `{EDITS}` is true.
{REVIEW}""",
    "system-prompts/skill-review.md": f"""A local link is marked by `{ALIAS}`. Diagnosis only when `{EDITS}` is false.
{REVIEW}
"old" must occur in the Markdown body, never in frontmatter.""",
    "system-prompts/skill-draft.md": """Return only a JSON object. Use the original ids in the "citations" array.
When unsupported, return only "citations" and a null "skill_draft".
Otherwise return "citations" and one nonempty string.
- "skill_draft" is a complete SKILL.md without code fences. Start with YAML frontmatter
  between --- lines, including a lowercase hyphenated name and a description. Escape line breaks.""",
    "system-prompts/harness-change.md": """Return ONLY a JSON object with a nonempty "reason" string
and a "changes" object (empty if unsupported). Include only changed fields present in the input.
For "note", supply one line of plain text up to 500 characters. For "settings", supply only changed
keys with integer values. Never return filenames or additional fields.""",
    "system-prompts/workflow-review.md": """Return ONLY a JSON object with "risks" (an array of up to five short strings, empty
if none are supported) and "check" (one nonempty string describing a regression test
and any limits of the available context). Each string must be at most 600 characters.""",
}
