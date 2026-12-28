Independently review the proposed diff for workflow risks. No tools or edits.
{{instructions/review-evidence.md}}
{{possible_routes:instructions/route-evidence.md}}
Check added or removed responsibilities, duplication, premature decisions, conflicting
instructions and missing inputs or outputs. Compare with the supplied scope and
related text when available. Shared rules can be intentional. Nearby prompts alone
do not establish execution order. Do not invent missing steps or assume the change ran.
Report only concrete risks introduced by the diff. For each risk, quote or identify
the change, explain the consequence and suggest a focused correction or test.
Return ONLY a JSON object with "risks" (an array of up to five short strings, empty
if none are supported) and "check" (one nonempty string describing a regression test
and any limits of the available context). Each string must be at most 600 characters.
