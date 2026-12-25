# Obo

Search local Codex history, inspect the skills and instructions around a turn,
and review a change to one tracked `SKILL.md`. Obo runs in its own desktop window. Your coding agent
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

## Folder settings

On first launch, Obo fills in readable folders it can identify. It waits for
**Save and index** before reading conversations. Launch Obo from inside a
checkout to suggest that project, or choose one in Settings.

| Setting | How Obo chooses a default for a new project |
| --- | --- |
| Project | The Git worktree containing the launch directory. Outside Git, the launch directory must contain `AGENTS.md` or `.agents/skills` |
| Codex history | `$CODEX_HOME/sessions`, usually `~/.codex/sessions`. An explicit `CODEX_HOME` keeps the search within that profile |
| Review folder | The first folder containing a readable Git-tracked `SKILL.md` in `.agents/skills`, `skills`, then `.codex/skills` under the project. Otherwise Obo checks personal skills, including links to a single shared skills checkout |
| Skill scope | Project only for folders in the same checkout. A separate checkout or personal library defaults to shared, which allows diagnosis only |

Use **Change** or **Choose** to select folders. **Use default** restores a
detected history or review folder. Remove the review folder to browse
without selecting an edit target. Expand **Personal and system folders**
to change the paths for global instructions, personal skills, Codex skills,
system skills, admin skills and the plugin cache individually. Reset an
override with **Use default** or **Clear override**.

Saved choices belong to each project and take priority on restart. If a
saved project, history or review folder is unavailable, Settings flags it
for repair. Missing optional read-only overrides are skipped until repaired
or reset. Obo never creates a missing source directory.

## First review

1. Check the project and Codex history paths in Settings. Confirm the optional
   review folder and skill scope. Register Git worktrees individually. Check
   the read-only sources and choose **Save and index**. Existing profiles can
   opt into personal and plugin discovery in Settings.
2. Search words or a quoted phrase with **Ranked**, or use **Literal** for
   punctuation such as `--format` or `A|B`. Select the agent's command and
   your correction. **Review skill** ranks skills by overlapping terms.
   Choose one explicitly, inspect local changes and mark counterexamples.
   You can also start in **Skills** and find related turns.
3. Record a one-off exception locally, request a diagnosis for an uncertain
   case, or mark a standing rule. Shared skills permit diagnosis only.
   Preview the complete request. Go back to remove sensitive turns. Only
   **Analyse** sends it, once. No tool access, redirects or automatic retry.
4. Check the citations, current instruction, proposed diff and verification
   case. **Accept** saves the decision. **Apply** writes the working file.
   Revising clears acceptance. The app never stages or commits. Avoid editing
   that file concurrently with the final replacement. **Undo** requires
   unchanged applied bytes and mode. A conflict leaves a reverse diff for
   manual resolution.
5. Record **worked**, **recurred** or **inconclusive** after a fresh test.
   Select one later turn in Conversations and link it from Improvements, or
   enter an observation. Unchecked changes remain **untested**.

## Inspect skills and instructions

In **Conversations**, use **Skill context** for the focused result or **View
context** on any turn. In **Skills**, use the turn selector to compare selected
evidence from different times or directories. Filter by name, path or scope,
or choose a group such as **In transcript** or **Duplicate names**. Select
a source to inspect the current file and expand **Source and version**.

| Source | What Obo checks |
| --- | --- |
| Project or registered worktree | Each directory from the root through the recorded working directory, including its `.agents/skills` and first nonempty `AGENTS.override.md` or `AGENTS.md` |
| Personal, when enabled | `~/.agents/skills`, `$CODEX_HOME/skills`, its `.system` directory, global instructions in `$CODEX_HOME`, and `/etc/codex/skills`. The default Codex home is `~/.codex` |
| Plugins | Local skills under `$CODEX_HOME/plugins/cache` when personal sources are enabled. Cached versions may be disabled or obsolete |
| Additional folders | Read-only skill directories selected through Settings, including a separate skills checkout |
| Review folder | Tracked Git skills. The existing project-only edit and shared diagnosis rules still apply |

For example, link individual skills from a personal checkout into
`~/.agents/skills`. Obo combines aliases of the same file while keeping
distinct files with the same name separate. A project link outside the
approved folders needs its target registered separately. Obo does not install
or activate skills. It cannot reconstruct custom Codex configuration,
unavailable remote installations or every historical plugin state.

### Reading the evidence

Obo records the model and CLI version when present. Signals cover the start
of the session through the selected line. **Listed** means a path appeared in
a recognised catalog. **Skill block** means the transcript contains a skill
instruction block. **File read** covers a successful simple `cat` command
or a recognised `skills.read` result with a local skill root. Combined
`AGENTS.md` blocks have their own line numbers and hashes. A transcript
can contain pasted or ambiguous content. Missing signals remain **Unknown**.
No signal proves that an instruction caused a response or remained in context.

Use **Your assessment** to record your own judgement for that source and
turn. Assessments stay local. The preview for a review includes only the
selected skill's signal types, lines and alias flags alongside the existing
evidence. Obo checks the signals again before analysis and application.
Changing a symlink target can invalidate a review.

Obo preserves its first local scan per project, history folder, session file,
session ID and working directory. This records resolved paths, aliases,
scopes, file hashes and checkout revisions. The first scan can be much
later than the conversation. It is a baseline for detecting changed, newly
discovered or missing files. It cannot recover earlier file contents.
A changed inventory can also reflect a change to Settings.
Rebuilding search preserves these snapshots. **Delete reviews** also clears
the project's assessments and snapshots. A future refresh can create a new
baseline for sessions still on disk.

### Optional model

In Settings, supply the full Chat Completions URL ending in
`/chat/completions`, a model ID and, when required, an environment variable
name such as `OBO_API_KEY`. Set the variable before launching. Leave the
three fields blank for offline use. HTTP is limited to loopback. Remote
HTTPS calls may incur charges. There is no account or subscription fallback.

Use a model supporting system messages, JSON object responses and
`max_completion_tokens`. Requests are capped at 64 KiB of JSON input, 1,800
completion tokens and a 64 KiB response, with a 45-second network timeout.
A malformed or failed response leaves the selection available for revision.
Treat suggestions as untrusted and inspect the complete change.

### Data and compatibility

- The app reads uncompressed JSONL in place. The [sample](tests/fixtures/codex-0.172.0-alpha.2.jsonl)
  follows Codex CLI `0.172.0-alpha.2` recorded with synthetic content and
  a loopback stub. It has shortened metadata and an added correction.
  The reader uses completed UserMessage and AgentMessage text. Separate
  legacy event files with user_message / agent_message are fixture-tested.
  Search excludes response mirrors, reasoning, tools and configuration.
  A separate local index extracts only instruction references and session
  metadata from recognised events. It never opens a path supplied solely by
  a transcript or stores the raw tool output in the search index.
  Unknown or mixed formats appear in the report. Other versions are unverified.
- Refresh checks the indexed prefix hash before parsing new complete lines.
  This costs a sequential read of the prefix and catches in-place edits.
  Literal matching reads original messages. Ranked search uses SQLite FTS5
  contentless-delete with the default BM25 rank. Rebuilding replaces only
  search tables. A citation binds the session, relative file, byte offset and
  content digest. Moving a file or shifting a turn may require reselection.
- The private directory is `$XDG_STATE_HOME/obo` or
  `~/.local/state/obo`, outside checkouts. Its SQLite file can reveal
  terms, paths, instruction metadata, model responses and complete skill backups. It is unencrypted.
  Settings can delete the active project's reviews and undo copies without
  changing any working files. Backups outside the app are unaffected.
- Editing requires regular, tracked UTF-8 skills up to 2 MB with YAML name and description.
  Read-only inventory also supports untracked skills and instruction files. Mixed line endings require manual resolution. Writes preserve
  the original LF or CRLF convention and mode. Recovery compares both known
  versions after an interrupted write. Custom ACLs and extended attributes
  are outside the replacement guarantee.

## Verify

After building, install the test extras in the same environment.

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

### Original MVP verification · 25 December 2026

The production TypeScript and Vite build, Ruff, strict ty and 46 pytest
cases passed in a clean checkout. An isolated Python process loaded the
installed launcher and the bundled interface from the wheel. The offline
test used a temporary Git checkout and a deterministic reviewer. It checked
that cancelling sent no request, accepting left the original bytes in place,
applying changed the Trivy format, and undo restored the original file.
The [desktop workflow](https://github.com/rwx-l/obo/actions/workflows/desktop.yml)
also runs the GTK check on Ubuntu 24.04.

## Live check

Pending on the target desktop. Use an authorised Codex session and a
disposable Git checkout of the [release skill](tests/fixtures/SKILL.md).
Keep a native session running. Search for `spdx-json`, select the command
and a standing CycloneDX correction, then explicitly approve one real
request. Check that only the format changes. Accept, restart, apply and undo.
Review and apply again before asking a fresh session for an SBOM without
naming a format. Inspect the artifact and the separate vulnerability scan,
link the later turn and record the outcome. Close Obo and confirm that
the original Codex session continues.
