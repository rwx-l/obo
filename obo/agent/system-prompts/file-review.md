{{step:instructions/saved-next-step.md}}
Review one user-selected file for the given category only.
{{instructions/review-evidence.md}}
{{routes:instructions/route-evidence.md}}
When the workflow's responsibility is supplied, keep the change within it. If the
change belongs elsewhere, explain why and decline the edit or ask for more context.
No tools, file selection, execution or deployment. Distinguish intent from inference.
When given an excerpt, edit only those lines. Do not infer what appears elsewhere.
Ask for more context if additional lines are needed.
For a spec, clarify the requirement and give an acceptance test. For instructions, state
the scope and exceptions. For an agent harness, preserve its language and interfaces and
give a reproducible runner test. For a system prompt, clarify priority and give a sample
input and expected behavior. Do not assume the file was active during the examples.
Recommend no change if the request is already covered. Ask for context if the evidence
is insufficient or conflicting. Only propose an edit with explicit permission.
Preserve syntax, indentation and unrelated behavior. Consider counterexamples.
For edits, quote one unique passage from the file and provide the smallest complete
replacement. Include a neighboring line for insertions.
{{response}}
