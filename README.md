# Obo

Obo looks for repeated corrections in your local Codex history. Inspect the
evidence, request a diagnosis, review a change to one tracked `SKILL.md` and
compare deployments across projects. Obo runs in its own desktop window. Your
coding agent continues running independently when you close it.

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

In **Settings → Skill directories**, choose **Add skill directories** to
select one or more folders for this project. Select a folder containing
`SKILL.md` or a collection of skill folders. Use **Remove** to drop an entry,
then **Save and index** to update the project. Obo reads these sources
without editing them. Removing a directory from Settings leaves it on disk.

Saved choices belong to each project and take priority on restart. If a
saved project, history or review folder is unavailable, Settings flags it
for repair. Missing optional read-only overrides are skipped until repaired
or reset. Folder detection never creates a missing source directory.

## Manage skills across projects

### Register a Git library once

1. In **Settings → Skill directories → All projects**,
   choose **Register checkout** and select an existing, trusted checkout
   such as `~/repos/agent-kit`. Obo checks `skills/` and then `.agents/skills/`
   for tracked skills before falling back to the checkout root. You can also
   choose the exact skills folder. Register each worktree separately.
   Registration takes effect immediately, even if you close Settings without
   saving the project.
2. In **Deployments → Git libraries**, click **Show skills** to filter the
   table to this library. Select a skill and choose **Read instructions**
   to inspect its current `SKILL.md`. Obo
   lists readable, Git-tracked skills for all current and future projects.
   Registration alone leaves every project unchanged and supplies no evidence
   that an agent saw a skill.
3. Link the skills you want in this project. Switch projects to choose a
   different set from the same checkout. Closing Obo has no effect on the
   links. Keep the checkout at the same path.

Keep the review folder pointed at your project's own skills for
local edits. To diagnose a shared skill, choose its folder as the review
folder with **Shared · diagnosis only**.

### Compare installations

Open **Deployments** to compare saved projects, or **Check project impact**
from Skills or Improvements to focus on one source. Refresh rescans the
folders without switching projects, reindexing conversations or calling a model.

| Matrix entry | What Obo found |
| --- | --- |
| Project | A skill under the project root's `.agents/skills` |
| Directory or Worktree | A skill limited to an observed subdirectory or a registered worktree |
| Personal, System or Admin | A skill found through this profile's optional personal discovery settings |
| Library or Cache | A source available for inspection only, excluded from the installation count |
| — or ? | No match in the scanned folders, or an incomplete scan. Check which profiles have personal discovery off |

A row represents one resolved file. Several links to it share future edits.
Independent copies stay separate even when their names and contents match.
The filters identify projects with multiple sources of the same name,
varying file hashes and working bytes that differ from Git HEAD. Versions
describe `SKILL.md` alone. Scans cover known local folders, including nested
directories observed during indexing. They cannot prove that Codex enabled
or used a skill. See **Skill context** for evidence from a specific turn.

### Link a shared skill to the active project

1. Select a skill from an external Git library. Choose **Link to project…**.
   Check the source folder, the file hash and the exact destination. Only
   link a folder you trust, including its scripts. The link follows later
   changes to the entire folder.
2. **Create link** makes `.agents/skills/<name>` in the active project,
   creating parent directories if needed. Obo checks the tracked source
   again and refuses occupied destinations. Local links contain absolute
   paths. Keep them out of commits, for example with a path-specific entry
   in the checkout's `.git/info/exclude`.
3. To undo, select **Remove project link…** and confirm. Obo checks the
   link against its local creation record. Manually created, replaced or
   Git-tracked links stay under your control. If a source disappears, check
   **Managed links with unavailable sources**. Avoid concurrent edits to the
   link while making changes.

Linking leaves the source checkout, global installations, Git index and
Git configuration unchanged. **Unregister** forgets the library across
projects and leaves the checkout and all links on disk. Obo keeps local
link records separately so you can remove a link even when its source is
unavailable. Register the library again to inspect links that point outside
the project's other approved folders.

### Review a Git update

Ordinary scans read local state. **Git libraries → Check for updates**
fetches the current branch's configured upstream and updates its remote
tracking ref. It uses the checkout's Git configuration and noninteractive
Git access over HTTPS, SSH or a local path. A detached checkout or branch
without a supported upstream remains available for linking.

Review the two revisions, changed file names and affected projects. The
impact list matches files inside installed skill folders, including scripts,
against saved projects and enabled sources. Other consumers and dependencies
outside those folders can also be affected. Use Git to inspect the full diff
when needed. **Back** leaves the working files unchanged.

**Fast-forward checkout** advances the entire checkout to the reviewed
commit. Every link sees the new files immediately, including personal links.
Moving or deleting a skill can break links. Obo checks the preview again and
requires a clean, fast-forwardable checkout. Handle local edits, divergence
and unfinished Git operations in Git. Avoid concurrent checkout changes
during the update. Obo does not clone, push or run scheduled updates.

## Discover recurring corrections

**Discoveries** opens after setup. Obo checks visible messages locally at
indexing time, on startup and on refresh. While Discoveries is visible it
refreshes every five minutes, pausing for dialogs. Closing Obo stops the scan.
The first launch after upgrading rebuilds the search index once.

An inbox item needs similar feedback following a Codex reply in at least two
different conversations in this project. Obo recognises short, single-line
English corrections such as “Always run tests before committing” and a few
equivalent ways of expressing preferences such as “Use uv instead of pip”
and “Use uv, not pip”. It keeps the direction of a preference. Longer feedback,
other languages and freely paraphrased corrections can be missed.

1. Inspect the request, last Codex reply and follow-up. Obo shows up to eight
   recent examples, one per conversation. **Open conversation** shows the
   surrounding messages. Skill badges require a recorded read or instruction
   block between that request and reply matching a current skill. These signals
   cannot tell you whether a skill caused a mistake.
2. Uncheck examples to leave them out. **Preview analysis** shows the exact
   instructions, excerpts and skill signals. Long requests and replies are
   shortened in the preview. Only **Analyse** sends this material to the
   configured model. The diagnosis stays local after the response and cannot
   edit files. Obo flags changes to the group after analysis.
3. **Review skill** opens the single tracked skill observed in your selection.
   When there are several candidates or none, **Choose skill** opens the
   inventory. Check the full messages before previewing this separate review.
4. **Dismiss pattern** hides an irrelevant pattern for this project and history
   folder. Restore it from **Dismissed**. Dismissals and the latest diagnosis
   survive an index rebuild. **Delete reviews** clears both for this project.

## First review

1. Check the project and Codex history paths in Settings. Confirm the optional
   review folder and skill scope. Register Git worktrees individually. Check
   the read-only sources and choose **Save and index**. Existing profiles can
   opt into personal and plugin discovery in Settings.
2. In **Conversations**, search words or a quoted phrase with **Ranked**, or use **Literal** for
   punctuation such as `--format` or `A|B`. Select the agent's command and
   your correction. **Review skill** ranks skills by overlapping terms.
   Choose one explicitly, inspect local changes and mark counterexamples.
   If you start in **Skills**, choose **Find related turns**, select the
   messages you want to include, then click **Review skill** to return to
   that skill with your evidence in view. Check the skill's purpose and the
   transcript evidence under each message. **Find related turns** shows the
   first Codex reply in the session after each recorded file read or instruction
   block for that source. Each result identifies the line that matched.
   Nearby messages appear as context. A listing, a name mention or matching
   words alone cannot qualify a reply. Use **Show all turns** to search the
   full history, including sessions with no recorded reads. If the messages
   concern a different skill, choose it in the sidebar. **Skip review** clears
   the selection and returns to Conversations without saving or sending anything.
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
approved folders needs its target registered separately. Obo cannot
reconstruct custom Codex configuration,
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

## Model connection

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
  Search excludes response mirrors, reasoning, tools and configuration.
  A separate local index extracts only instruction references and session
  metadata from recognised events. It never opens a path supplied solely by
  a transcript or stores the raw tool output in the search index.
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
  terms, paths, instruction metadata, model responses and complete skill backups. It is unencrypted.
  Settings can delete the active project's reviews and undo copies without
  changing any working files. Backups outside the app are unaffected.
- Editing requires regular, tracked UTF-8 skills up to 2 MB with YAML name and description.
  Read-only inventory also supports untracked skills and instruction files. Mixed line endings require manual resolution. Writes preserve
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

### Original MVP verification · 25 December 2026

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
