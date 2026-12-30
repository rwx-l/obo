# Manual review of documentation and configuration

At the end of each task, commit all Markdown (`.md`, `.markdown`), TOML
(`.toml`), JSON (`.json`) and YAML (`.yaml`, `.yml`) changes from that task
in a separate local commit. Keep other file types out of that commit.

The user reviews these changes after the commit. Report the commit hash
and the files it contains. Leave unrelated work untouched.

# Review user-facing guidance in context

Before finishing changes to the manual, tutorial or in-app help, read the
changed text alongside the screen where it appears. Check what the reader
already knows from getting there and what the visible labels already say.

Remove directions to open the page the reader is on and explanations of
familiar controls such as **?**, **Back** and **Done**. Keep steps that
reveal a hard-to-find action, explain a consequence or prevent a mistake.
For example, explain why a fix still needs testing after a file check.

When user-facing behaviour or its documentation changes, follow the
[documentation audit](harnesses/documentation-audit.md). Run
`npm run audit:docs` and review the affected claims against the application.
Report any unverified behaviour separately from confirmed discrepancies.
