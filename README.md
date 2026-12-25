# Obo

Search local Codex history, choose a correction, and review a change to one
tracked `SKILL.md`. Obo runs in its own desktop window. Your coding agent
continues running independently when you close it.

## Install on Linux

Use Python 3.11+ linked against SQLite 3.43+ with FTS5, Git, GTK 3,
WebKitGTK 4.1 and Node 22.12+ with npm. On Ubuntu 24.04, install the GTK
bindings for the system interpreter. Run the following from the repository
root with Node already installed.

```sh
sudo apt-get install git python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
/usr/bin/python3 -m venv --system-site-packages .venv
npm ci
npm run build
.venv/bin/python -m pip install .
.venv/bin/obo
```

The build bundles React, TypeScript and CSS in the Python wheel. Repeat
the build and installation after source changes. The desktop app uses
pywebview's GTK bridge and an inline local document. No web server or
Node process is needed at runtime.

## First review

1. Pick the project root, Codex history folder (usually `~/.codex/sessions`)
   and a Git folder with tracked skills. Confirm the resolved locations and
   whether the skills are project-specific or shared. Register additional Git
   worktrees individually. Save and index. The project menu switches between
   saved configurations. The status bar opens the import report.
2. Search words or a quoted phrase with **Ranked**, or use **Literal** for
   punctuation such as `--format` or `A|B`. Select the agent's command and
   your correction. **Review skill** ranks skills by overlapping terms.
   Choose one explicitly, inspect local changes and mark counterexamples.
   If you start in **Skills**, choose **Find related turns**, select the
   messages you want to include, then click **Review skill** to return to
   that skill with your evidence in view.
3. Record a one-off exception locally, request a diagnosis for an uncertain
   case, or mark a standing rule. Shared skills permit diagnosis only.
   Preview the complete request. Go back to remove sensitive turns. Only
   **Analyse** starts a review. Obo never applies the recommendation automatically.
4. Check the citations, current instruction, proposed diff and verification
   case. **Accept** saves the decision. **Apply** writes the working file.
   Revising clears acceptance. The app never stages or commits. Avoid editing
   that file concurrently with the final replacement. **Undo** requires
   unchanged applied bytes and mode. A conflict leaves a reverse diff for
   manual resolution.
5. Record **worked**, **recurred** or **inconclusive** after a fresh test.
   Select one later turn in Conversations and link it from Improvements, or
   enter an observation. Unchecked changes remain **untested**.

### Model connection

Choose a connection in Settings and click **Save and index**. The choice is
saved per project. **Off · local only** keeps search, skill inspection and
one-off exceptions available without a model.

**Codex subscription** uses your local [Codex CLI](https://developers.openai.com/codex/cli/)
and your ChatGPT plan’s usage limits. Make sure `codex` is on Obo’s PATH.
Run `codex login` and sign in with ChatGPT, then select **Check again**.
Obo checks `codex login status` when you select this option and again before
analysis. An API-key login is rejected. Obo never reads your token file or
falls back to an API endpoint.

**Analyse** passes the previewed instructions, skill and evidence over stdin
to [`codex exec`](https://developers.openai.com/codex/noninteractive/).
Obo uses the CLI’s default model in an ephemeral, read-only session in a
temporary directory. It skips user configuration, disables shell commands,
web search, apps, plugins and hooks, and waits up to two minutes. Use a recent
CLI with these options (tested with 0.180.0). Codex may add its own system
instructions. The review uses the same citation and approval checks as the API.

**Chat Completions API** requires a URL ending in `/chat/completions`, a
model ID and, when needed, an environment variable name such as `OBO_API_KEY`.
Set the variable before launching. HTTP is limited to loopback. Remote HTTPS
calls may incur charges. Use a model supporting system messages, JSON object
responses and `max_completion_tokens`. Obo sends one request with a 45-second
timeout and a 1,800-token completion limit, without tools, redirects or retries.

Both options limit review input and the final response to 64 KiB each. A failed
review leaves the selection available for revision. Inspect the complete change
before accepting it.

### Data and compatibility

- The app reads plain `.jsonl` and Zstandard-compressed `.jsonl.zst` files
  in place. It skips internal Codex approval reviews (`guardian_review`).
  The [sample](tests/fixtures/codex-0.172.0-alpha.2.jsonl)
  follows Codex CLI `0.172.0-alpha.2` recorded with synthetic content and
  a loopback stub. It has shortened metadata and an added correction.
  The reader uses completed UserMessage and AgentMessage text. Separate
  legacy event files with user_message / agent_message are fixture-tested.
  It ignores response_item mirrors, reasoning, tools and configuration.
  Unknown or mixed formats appear in the report. Other versions are unverified.
- Refresh checks the indexed prefix hash before parsing new complete lines.
  This costs a sequential read of the prefix and catches in-place edits.
  Literal matching reads original messages. Ranked search uses SQLite FTS5
  contentless-delete with the default BM25 rank. Rebuilding replaces only
  search tables. A citation binds the session, relative file, byte offset in
  the uncompressed JSONL and content digest. Moving a file or shifting a turn
  may require reselection.
- The private directory is `$XDG_STATE_HOME/obo` or
  `~/.local/state/obo`, outside checkouts. Its SQLite file can reveal
  terms, paths, model responses and complete skill backups. It is unencrypted.
  Settings can delete the active project's reviews and undo copies without
  changing any working files. Backups outside the app are unaffected.
- Only regular, tracked UTF-8 skills up to 2 MB with YAML name and description
  are supported. Mixed line endings require manual resolution. Writes preserve
  the original LF or CRLF convention and mode. Recovery compares both known
  versions after an interrupted write. Custom ACLs and extended attributes
  are outside the replacement guarantee.

## Verify

After building, install the test extras in the same environment. On Python
3.14 or newer, use `ty check --python-version 3.14` so ty resolves the
standard library Zstandard module.

```sh
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m playwright install --only-shell chromium
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/ty check
.venv/bin/python -m pytest -q
NO_AT_BRIDGE=1 WEBKIT_DISABLE_COMPOSITING_MODE=1 dbus-run-session -- xvfb-run -a .venv/bin/python -m tests.native_smoke
```

The last command requires D-Bus, Xvfb and xauth. The browser test connects the
packaged interface to the real Python actions with a synthetic chooser and
deterministic model. The native smoke test selects all three folders in GTK,
loads the synthetic session and checks that navigation is blocked. No personal transcripts or model credentials are required.

### Verification record · 25 December 2026

The production TypeScript and Vite build, Ruff, strict ty and 60 pytest
cases passed locally. An isolated Python process loaded the
installed launcher and the bundled interface from the wheel. The offline
test used a temporary Git checkout and a deterministic reviewer. It checked
that cancelling sent no request, accepting left the original bytes in place,
applying changed the Trivy format, and undo restored the original file.
A separate live check ran the same synthetic correction through Codex CLI
0.180.0 using ChatGPT sign-in. The recommendation cited both selected turns,
changed only the Trivy output format and passed the apply and undo checks.
The [desktop workflow](https://github.com/rwx-l/obo/actions/workflows/desktop.yml)
also runs the GTK check on Ubuntu 24.04.

## Full desktop check

Pending on the target desktop. Use an authorised Codex session and a
disposable Git checkout of the [release skill](tests/fixtures/SKILL.md).
Keep a native session running. Search for `spdx-json`, select the command
and a standing CycloneDX correction, then explicitly approve one real
request. Check that only the format changes. Accept, restart, apply and undo.
Review and apply again before asking a fresh session for an SBOM without
naming a format. Inspect the artifact and the separate vulnerability scan,
link the later turn and record the outcome. Close Obo and confirm that
the original Codex session continues.
