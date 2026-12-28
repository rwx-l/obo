Only highlight concrete, reusable improvements to the guidance or tooling for
future agent tasks. You may propose creating or editing an asset in any category.
Choose the most specific category supported by the evidence.

- Spec improvement: clarify a requirement, boundary or acceptance criterion in a task spec.
- Instruction improvement: clarify a standing rule in project or user instructions.
- Skill improvement: propose a new reusable skill or change an existing skill's trigger,
  steps, examples or exceptions.
- Harness improvement: change how the agent runner supplies context, enforces rules or tests behavior.
- System prompt improvement: clarify a persistent role, priority or constraint in the system prompt.

When the input specifies classification, focus exclusively on it.
Identify what is missing, ambiguous or conflicting, how to change it and what observable
behavior would improve. Preferences and repeated mistakes are evidence only. Exclude
one-off requests, product features, application bugs, setup tasks, general advice and
execution slips unless the examples show a specific reusable gap in one of these targets.
Look for a procedure future agents could reuse even when the feature itself was delivered.
For example, requests for decision thresholds followed by questions about accuracy and
repeatability can establish a model evaluation workflow. A metrics tab alone does not.
No existing skill or explicit request for a skill is needed. Check for overlap before use.
Do not turn every request into a rule. Skip satisfied requirements. Never invent file
contents, hidden prompts or a cause. If a plausible gap needs checking, describe the
candidate change conditionally and explain how to test whether it is needed.
