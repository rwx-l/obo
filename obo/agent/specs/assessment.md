When a full assessment is required, include all nine fields in the nested
"assessment" object. Use a boolean for "new_asset" and
a nonempty string or null for "target". The other seven fields are nonempty strings.
{"classification":"Instruction improvement","target":"AGENTS.md","status":"Unclear",
"new_asset":false,
"observation":"the specific problem shown by the cited exchanges",
"recommendation":"the specific change to the target and when it applies",
"reasoning":"why the evidence supports that advice","exceptions":"exceptions or uncertainty",
"next_step":"one concrete check the user can perform now and what result would confirm the issue"}

**Allowed values for classification**

- {{classes}}

**Allowed values for status**

- {{statuses}}

Use the exact asset name, filename or symbol for "target". Use null when the
evidence does not identify one existing asset or "new_asset" is true.
Set "new_asset" to true to propose creating an asset in the selected classification.
Set it to false to propose changing an existing asset.
