# ADR 0001 — Use TOML frontmatter for Markdown instructions

## Status

Proposed · 2026-12-28

## Context

Obo’s [Discovery scan](../../obo/agent/system-prompts/discovery-scan.md) and
[assessment](../../obo/agent/system-prompts/discovery-assessment.md) prompts
both include the same [evidence rules](../../obo/agent/instructions/discovery-evidence.md).
Today, the prompt names a Markdown file and Obo expands its contents into the prompt.

When instructions are shared across harnesses, the Library needs a way to
identify them and check compatibility before a model request. A rule such as
“Distinguish observed facts from inferences” still requires judgment.

## Decision

Keep behavioural guidance in Markdown and use optional TOML frontmatter for
metadata that Obo reads before assembling a prompt.

## Example

This example illustrates the proposed format. The current loader does not
interpret these fields.

```markdown
+++
id = "evidence-quality"
version = "1.0.0"
priority = 100
enabled = true
applies_to = ["scan", "assessment", "diagnosis"]
depends_on = ["discovery-scope"]
conflicts_with = ["assume-unmet-needs"]
+++

# Evidence quality

Only recommend changes supported by observed evidence.
If the evidence is insufficient, explain what remains unknown
and suggest a check that would resolve the uncertainty.
```

## Why

- The Library can inspect identity, scope and dependencies without asking a
  model to infer them from prose.
- The harness can check whether selected instructions apply and report
  missing dependencies or conflicts before sending a request.
- Authors can review metadata and guidance together. The model receives
  only the Markdown body, including examples and exceptions.

## Alternatives considered

| Alternative | Reason to set it aside |
| --- | --- |
| Markdown alone | Obo would need a separate source for compatibility and activation rules. |
| TOML alone | Encoding each rule as a setting requires code to interpret it. Storing the prose in multiline strings adds quoting work for authors. |
| Separate manifest per instruction | Authors would have to keep two files in sync when moving or sharing one instruction. |

## Trade-offs

Obo must parse and validate the metadata before expanding references.
Existing Markdown files without frontmatter should continue to render unchanged.
An instruction packaged with its harness can inherit the package version.

The harness still needs explicit rules for ordering instructions and handling
conflicts. A priority number alone cannot resolve contradictory guidance.
Python can check declared dependencies and citation IDs. Evaluating whether
the evidence supports a recommendation still requires judgment.

## Related formats

The same split could apply to system prompts and behavioural specs. Skills
would retain YAML frontmatter and Markdown. Harnesses already combine Markdown,
TOML settings and Mermaid diagrams. Using JSON Schema for structured model
responses is a separate proposal.

## References

- [Prompt composition and harness settings](../../obo/guidance.py)
- [Discovery harness](../../obo/agent/harnesses/discovery.md)
- [Harness packaging research](../agent-package-managers-research.md)
