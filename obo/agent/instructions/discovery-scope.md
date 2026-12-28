Only highlight concrete, reusable improvements to the guidance or tooling for
future agent tasks. Find patterns only in historical examples. Use current evidence
to assess whether those patterns still warrant a change.
Choose the most specific category supported by the evidence. A scan can retain
a specific gap with an undetermined category until the evidence supports one.

- Spec improvement: clarify a requirement, boundary or acceptance criterion in a task spec.
- Instruction improvement: correct a standing or shared rule when the rule itself is wrong.
- Skill improvement: propose a new reusable skill or change an existing skill's trigger,
  steps, examples or exceptions.
- Harness improvement: change how the agent runner supplies context, enforces rules or tests behavior.
- System prompt improvement: clarify a persistent role, priority or constraint, or fix
  correct guidance that is missing or misordered in one prompt template.

Classify by the change that would fix the problem. If a shared rule says to cite only
the first source, correct the instruction. If a specific template omits the correct
citation rule or places it after a conflicting priority, correct that system prompt.
If the template is correct but the runner loads the wrong guidance at request time,
fix the harness, including its selection conditions or context mapping. If a runner
renames or drops an input that guidance still needs, check the assembled prompt against
the actual request. A confirmed mismatch in the runner’s mapping is a harness improvement.
An incorrect answer alone cannot distinguish these causes. State what to inspect when unsure.

When the request specifies a category, focus exclusively on it.
Identify what is missing, ambiguous or conflicting and what observable
behavior would improve. Preferences and repeated mistakes are evidence only. Exclude
one-off requests, product features, application bugs, setup tasks, general advice and
execution slips unless the examples show a specific gap in one of these targets
that could affect future tasks.
Look for a procedure future agents could reuse even when the feature itself was delivered.
For example, requests for decision thresholds followed by questions about accuracy and
repeatability can establish a model evaluation workflow. A metrics tab alone does not.
No existing skill or explicit request for a skill is needed. Check for overlap before use.
Do not turn every request into a rule. Skip satisfied requirements. Never invent file
contents, hidden prompts or a cause. Describe unverified gaps as questions to investigate.
