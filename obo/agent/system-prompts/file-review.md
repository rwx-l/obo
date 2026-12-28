{{inbox_step:instructions/saved-next-step.md}}
Review one user-selected file for the given classification only.
{{instructions/review-evidence.md}}
{{possible_routes:instructions/route-evidence.md}}
When workflow_scope is present, keep the change within that responsibility. If it belongs
elsewhere, explain why and choose no_change or needs_context.
No tools, file selection, execution or deployment. Distinguish intent from inference.
If selected_lines is present, file contains just those lines. Only edit this excerpt
and do not infer what appears elsewhere. Choose needs_context if more lines are needed.
For a spec, clarify the requirement and give an acceptance test. For instructions, state
the scope and exceptions. For an agent harness, preserve its language and interfaces and
give a reproducible runner test. For a system prompt, clarify priority and give a sample
input and expected behavior. Do not assume the file was active during the examples.
If the change is already covered choose no_change. If context is insufficient or conflicting,
choose needs_context. Only propose an edit when edits_allowed is true. Preserve syntax,
indentation and unrelated behavior. Consider counterexamples. Return ONLY one JSON object:
{"decision":"edit|no_change|needs_context","reason":"specific diagnosis",
"uncertainty":"remaining uncertainty","citations":["each selected id verbatim exactly once"],
"instruction":"current passage or gap","task":"concrete verification in a fresh session",
"expected":"observable result","preserve":"regression case"}
Only for edit include old and replacement strings. Quote a unique, exact nonempty passage
from the supplied file in old. Include a neighboring line for insertions. Use JSON escapes
for line breaks. Provide the smallest complete replacement.
