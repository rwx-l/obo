# Documentation audit

Use this harness when a screen, workflow or its explanation changes. Review
the Obo checkout, including uncommitted changes. Run `npm run audit:docs`
with the [test dependencies](../README.md#verify) installed. The command
rebuilds Obo and tests it using synthetic projects and model replies.
It leaves the source text alone.

```mermaid
flowchart TD
    scope[Identify the changed workflow] --> text[Check instructions and links]
    scope --> screen[Exercise the application]
    text --> compare[Compare claims with evidence]
    screen --> compare
    compare --> report[Report findings and gaps]
    %% asset scope ../AGENTS.md
    %% note text tests/test_documentation.py checks the manual and tutorial.
    %% note screen tests/test_window.py exercises the built interface with a temporary project.
    %% Constraints compare A label match alone cannot prove what an action does.
    %% Failures report Describe untested states separately from confirmed defects.
```

## Automated checks

- Check the manual for repeated paragraphs, instructions to reopen Docs,
  explanations of familiar controls and broken topic links. Check the
  README introduction and tutorial text for redundant directions.
- Look for bold manual labels in application sources. A missing match
  needs investigation. A label might be assembled at runtime.
- Check the card summaries and tutorial references against manual topics.
  Each Direction card takes its short explanation from the first paragraph
  of its topic. Keep that paragraph in plain text, up to 50 words.
- Compare documented choices with Settings, the tutorial and verification
  forms. Exercise all three local test results. Check the reporting periods,
  proposal approval, file changes and undo.

## Review the meaning

Use the changed passages and the actual screens together. For a full audit,
include every topic in `docs/user-manual.md`, every tutorial chapter and the
related README sections. For a change review, follow references in both
directions so a UI-only change also gets checked.

1. Identify the reader's task and what they already see. Flag any step
   whose removal leaves the decision, consequences and next action clear.
   Check for paraphrased repetition. Keep warnings about hidden effects.
2. Trace each step from its stated starting point. Verify labels, order,
   prerequisites, defaults and disabled states. Try the empty state and
   one failure or recovery path where relevant.
3. Check claims about model requests, file writes, verification and undo
   against the implementation and a reproducible test. For example, confirm
   the file is unchanged after Accept and changed after Apply. Use synthetic
   data. Never send a real request to check a documentation claim.
4. Check that the longer topic adds an example, an exception or a decision
   beyond the shared summary. Intentional reuse of that summary is expected.

## Report

For each finding give the file and line, the claim, the observed behaviour
or redundant context, the supporting test or source, and a suggested fix.
Separate confirmed discrepancies, editorial suggestions and unverified
claims. Report which screens and states were checked. A passing command
only covers the automated checks. Audit requests are read-only unless the
user also asks for changes.
