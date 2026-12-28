---
name: obo-write-spec
description: Create, revise or review an Obo response spec when defining model output fields, allowed values or the Library’s Response format and Source views.
---

# Write an Obo response spec

Use one Markdown document in `obo/agent/specs/` for the model instructions
and the Library table. Check the response contract and its validator first.
Preserve their field meanings, required values and conditions unless the task
changes the contract.

## Template

Replace the sample content below. Keep the blank lines between blocks.

```markdown
**Review decision**

A review decision states whether the selected file needs an edit.

**Decision**

Choose one outcome supported by the current file and cited exchanges.

- Propose an edit
- Keep the file unchanged
- Request more context

**Reasoning**

Explain which requirement the file meets or leaves unmet.

**Proposed edit**

For an edit, give the original passage and its replacement.
```

## Authoring rules

- Start with a bold caption and one paragraph defining the result and its scope.
- Give each topic a unique bold label on its own line and one paragraph
  explaining what to include. State when it applies and how to represent
  uncertainty. Keep observations separate from recommended changes.
- Put any allowed choices after the description as a single list, one choice
  per line starting with a hyphen and a space. For shared categories and
  statuses, copy the standalone list references from
  `obo/agent/specs/assessment.md` so the validator supplies the values.
- Keep serialized keys and data types in the response contract. Keep evidence
  evaluation rules in instructions. The spec describes the output.
- For a new spec, register its Library metadata and include it in the prompts
  that consume it. Update the workflow checks for required dependencies.

## Check the result

Open Library → Specs. Response format should show the caption and one
Topic / What to include row per field, with choices in the corresponding row.
Source should preserve the Markdown and unexpanded references. If the default
view shows prose, check block spacing, repeated labels and list syntax.
Inspect each consuming prompt and test required, conditional and unknown
values against the validator. Confirm that the spec appears once per prompt.
