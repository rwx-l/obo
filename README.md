# Obo

Obo uses your chosen model to find recurring feedback in your Codex history.
In **Discoveries**, compare the agent’s replies with your corrections, discuss
a fix, review a change to one registered `SKILL.md` and record whether it worked.
Open **More** for Conversations, Skills, Improvement history and Deployments.

Obo runs in its own desktop window. Your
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

Choose **Save and index** to browse conversations without registering any
skills. Use **Change** or **Choose** to select folders. **Use default**
restores the detected history folder. Saved settings belong to each project.
If a saved project or history folder is unavailable, Settings flags it for repair.

Under **Project**, expand **Additional Git worktrees** to include conversations
from other worktrees of the same repository. Adding a worktree does not
register its skills.

Settings no longer includes an external discovery switch. Obo ignores
previous personal folder overrides and extra read-only folders. Existing
registrations and first-scan records are preserved. To manage a folder,
use **Registered skill sources → Add local folder**.

## Manage skills across projects

### Register a skill from a conversation

Open **More → Conversations → Skill context** and select an unregistered skill.
Obo highlights recorded reads and instruction blocks through the selected
turn. The **Unregistered** filter also shows skills that were only listed.
You can also start from an example in **Discoveries**.

Choose **Register with Obo**, check the file path and select **Choose folder
and register**. Pick the original skill folder or a local checkout that
contains the file. Obo checks the path against eligible files from your
selection. A different skill with the same name will not match. Cancelling
or picking the wrong folder leaves the registry unchanged.

Registration includes all eligible skills in that source across projects.
Obo opens the selected skill with your evidence intact. Review, edits and
deployment are separate actions. If the source moved or you need to clone
it, use Settings. Obo cannot assume the new copy is the one Codex saw.

### Register a source in Settings

Only registered skills can enter review, receive approved edits or be
deployed by Obo. In **Settings → Registered skill sources**, pick a trusted
source. Registration takes effect immediately for every saved and future
project. Each project chooses which skills to link.

- **Add repository** accepts GitHub, GitLab and other HTTPS or SSH Git
  URLs. You can also paste a skills.sh repository or skill listing, such as
  `https://skills.sh/vercel-labs/agent-skills/vercel-react-best-practices`.
  Obo maps the owner and repository to GitHub locally. Even for a single
  skill listing, Obo clones the repository and registers its tracked skills.
  Check the Git URL in the preview. Leave credentials out of the URL.
  Git needs noninteractive access.
  **Preview checkout** shows the full destination under
  `~/.local/share/obo/repos/` or `$XDG_DATA_HOME/obo/repos/` when
  `XDG_DATA_HOME` is an absolute path. **Change location** picks a different
  parent for this clone. **Clone and register** creates missing folders and
  a new local checkout, skips submodules and registers the checkout. Existing
  paths are never overwritten. If registration fails, the clone stays on disk.
- **Add local folder** registers one or more folders in place. Obo detects
  Git checkouts automatically. Choose the checkout root or a specific skills
  folder. At the root, Obo checks `skills/` then `.agents/skills/` before
  falling back to the checkout root. Only tracked skills are eligible in Git.
  Register worktrees separately. In plain directories Obo looks for regular
  `SKILL.md` files up to five directories deep, stopping at the first skill
  in each branch. It skips hidden subdirectories and linked children.

Settings and Deployments show the provider and repository name. Other Git
hosts include the hostname. A **via skills.sh** badge identifies a listing
used for registration. Expand a source to see the local paths, branch,
commit and supported remote URL. URLs containing credentials are hidden.
**Open folder** opens the skill directory. GitHub and GitLab sources also
have a button to open the repository in your browser.

Every source needs at least one valid skill. Obo edits the registered file
in place. For remote sources this is the local clone. Nothing is pushed.
Open **Skills → Registered** to review a skill even before linking it.
Use **Deployments → Skill sources → Show skills** to filter by source.
**Read instructions** displays the file. Registration alone supplies no
evidence that Codex saw a skill.

Existing Git registrations remain available after upgrading. A previous
review folder or read-only discovery path does not grant permission to edit
or deploy skills. Register the original checkout explicitly. Start a new
review for pending proposals from the old workflow. To undo an earlier
project edit, register the exact original Git skills folder. Saved reviews
and reverse diffs stay available.

### Compare installations

Open **More → Deployments** to compare saved projects, or **Check project impact**
from Skills or Improvement history to focus on one source. Refresh rescans the
folders without switching projects, reindexing conversations or calling a model.

| Matrix entry | What Obo found |
| --- | --- |
| Project | A skill under the project root's `.agents/skills` |
| Directory or Worktree | A skill limited to an observed subdirectory or a registered worktree |
| — or ? | No match in the scanned folders, or an incomplete scan |

A row represents one resolved file. Several links to it share future edits.
Independent copies stay separate even when their names and contents match.
The filters identify projects with multiple sources of the same name,
varying file hashes and working bytes that differ from Git HEAD. Versions
describe `SKILL.md` alone. Scans cover known local folders, including nested
directories observed during indexing. Personal installations and cached
plugins are outside this count. The matrix cannot prove that Codex enabled
or used a skill. See **Skill context** for evidence from a specific turn.

### Link a shared skill to the active project

1. Select a registered skill in **Deployments**. Choose **Link to project…**.
   Check the source folder, the file hash and the exact destination. Only
   link a folder you trust, including its scripts. The link follows later
   changes to the entire folder.
2. **Create link** makes `.agents/skills/<name>` in the active project,
   creating parent directories if needed. Obo checks the registered source
   again and refuses occupied destinations. Local links contain absolute
   paths. Keep them out of commits, for example with a path-specific entry
   in the checkout's `.git/info/exclude`.
3. To undo, select **Remove project link…** and confirm. Obo checks the
   link against its local creation record. Manually created, replaced or
   Git-tracked links stay under your control. If a source disappears, check
   **Managed links with unavailable sources**. Avoid concurrent edits to the
   link while making changes.

Linking leaves the source files, global installations, Git index and
Git configuration unchanged. **Unregister** forgets the library across
projects and leaves the files and all links on disk. Obo keeps local
link records separately so you can remove a link even when its source is
unavailable. Register the library again to inspect links that point outside
the project's other approved folders.

### Review a Git update

Ordinary scans read local state. **Skill sources → Check for updates**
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
during the update. Obo never pushes or runs scheduled updates.

## Discover recurring feedback

**Discoveries** opens after setup. Choose **Settings → Model connection**,
select **Codex subscription** or a **Chat Completions API**, then **Save and
index**. With the model off, you can still search conversations and inspect
saved discoveries. Only the model identifies patterns.

Obo indexes existing and new history locally. It checks for changes on startup,
on refresh and every five minutes while Discoveries is visible with no dialog
open. Every user follow-up immediately after a Codex reply is eligible when
there is an earlier user request in the same conversation. There is no keyword
or language filter. Indexing and refreshing never send a model request.

1. Choose **Review pending exchanges** in the sidebar. The button shows how
   many exchanges await approval. All are selected by default.
   Use **Older** or **Newer** to inspect pages and uncheck individual exchanges.
   **Clear selection** and **Select all** apply across every page. When all
   exchanges are selected, Obo refreshes the selection before preview and
   flags any change. Partial selections keep only the exchanges you chose.
   Each exchange includes a request, the last Codex reply and a follow-up.
   A follow-up can
   also be the next request. Obo shortens long messages.
2. Select **Preview discovery** to review the selected excerpts, the number of
   model requests and the instructions. By default, the preview also includes
   up to 64 pattern titles from earlier runs in this project and history folder,
   including single examples and dismissed patterns. Uncheck the comparison
   option to omit those earlier titles. **Analyse** approves the entire
   selection once. Obo sends requests sequentially, reusing pattern titles
   generated during the run so it can match feedback across requests.
   Exchanges that arrive later stay pending.
3. The model groups corrections and preferences by meaning. Obo checks the
   citations and saves preferences locally for future matching. A preference
   appears in Discoveries only when it recurs in a second conversation.
   Check the evidence yourself. Shortened excerpts, limited earlier titles
   and model errors can cause missed or incorrect matches.
   Unselected exchanges stay pending.
4. Open a discovery to read its assessment. The sidebar shows a short title.
   The main panel shows the classification, status, observation, recommendation,
   reasoning, exceptions and suggested action. The discovery request generates
   this assessment automatically. **Potentially resolved** can reflect the
   conversations or the current Obo registration check. Verify anything
   outside that check before dismissing a discovery.
5. **View evidence** jumps to up to eight recent examples, one per conversation.
   **Cited in assessment** marks the excerpts used for the recommendation.
   A selected, cited exchange appears beside the observation when available.
   **Open citation** shows an older exchange in place. **Open conversation**
   opens the surrounding messages for a deeper investigation. Skill badges require
   a recorded read or instruction block between the request and reply.
   These signals cannot establish what caused a mistake. For unregistered
   skills Obo can show the folder name from the transcript without opening
   the file. Choose **Register with Obo** to add a trusted source.
6. When the model matches an earlier pattern by title, the assessment uses
   excerpts from the latest matching request. Obo labels this limitation.
   To assess examples together, or to upgrade a discovery saved before this
   feature, select at least two conversations, then choose **Preview assessment**
   and **Analyse**. This replaces the assessment for that discovery and keeps
   any separate diagnosis. Opening an older discovery sends nothing.
7. For a separate diagnosis, select examples, choose **Preview analysis**
   and inspect the excerpts and registered skill signals before **Analyse**.
   Obo flags later changes to the group. **Review skill** opens the single
   registered skill observed in your selection. **Choose skill** lets you
   pick one when there are several candidates or none. Neither discovery
   nor diagnosis edits files.

### Review a fix inside a discovery

Obo looks for shared words in the title, request, reply and follow-up to
focus long messages on relevant text, including commands and code in the
transcript. Use **Show more** for the complete turn. For registered skills
seen in those examples, Obo shows a matching line from the current file or
its description if no line matches. Expand **Surrounding lines** to check
conditions and exceptions. These local matches can miss paraphrases.
The file may have changed since the conversation. Discovery and discussion
requests exclude these local file excerpts.

1. Select examples and choose **Review skill** or **Choose skill**. Check the
   source and **Project impact**. The list covers installations Obo can
   verify in saved projects. Other links also receive edits.
2. Expand **Selected evidence** to omit individual turns or mark counterexamples.
   Save a local exception, request a diagnosis or review a standing rule.
   Before choosing **Analyse**, check **Full request contents** for sensitive
   material. Skill review sends the complete skill and selected turns, including
   text beyond the excerpts. The discussion stays separate.
3. Inspect the diff and verification case. **Accept** records the decision.
   **Apply** writes the file. Test in a fresh session and save the outcome.
   **Undo** is available while the applied file and mode remain unchanged.
4. Reopen a saved review under **Reviews and verification** in the discovery.
   Reviews started outside the discovery remain available in
   **More → Improvement history**. Mark the discovery resolved when satisfied.

### Find discoveries that still need attention

- **Inbox** holds current assessments that identify an outstanding action.
- **Needs assessment** holds discoveries with missing, unclear or outdated
  assessments and possible fixes that Obo could not confirm. Use **Preview
  assessment** to check the evidence again.
- **Awaiting verification** lists applied fixes in this project with an
  **untested** or **inconclusive** outcome. Open a fix, try the suggested
  task in a fresh session and save the outcome. A **worked** or **recurred**
  outcome or an undo removes the fix from this list. Recording a result
  leaves the decision to resolve the discovery with you.

Open **⋯ → Archived discoveries** to search resolved and dismissed discoveries
by title, status or resolution text. Reopen a resolved discovery to reassess
it, or restore a dismissed pattern to see it again.

A model’s **Potentially resolved** label alone sends a discovery to **Needs
assessment**. The model can identify a requirement that Obo can check
locally, such as requiring registration before managing skills or registering
one named source. Obo checks its registration rules or looks for exactly one
available source matching a name in the cited user text. An ambiguous match
cannot confirm a fix. A later registration can satisfy a pending requirement.

Use **Mark resolved** to confirm a fix yourself, or **Reopen** to move a
resolved discovery to **Needs assessment**. Both actions stay local.
A new assessment replaces that decision. If new feedback matches an archived
pattern in an approved scan, a fresh actionable assessment brings it back to
the inbox. Changes that invalidate the evidence move it to **Needs assessment**
unless Obo can still confirm the fix.

### Check current registration

**Registered in Obo** shows the current source folders. Expand **What
registration covers** to see how registration works across projects. If
`agent-kit` is listed and available, you can already manage its eligible skills.
Linking a skill to a project is a separate action.

Scans, assessments, diagnoses and discussions include Obo’s registration rules,
the number of registered sources and the number whose folders failed validation.
Obo includes up to 16 matching source names and their availability from the
selected excerpts, and up to 16 from questions included in a discussion.
Matching uses exact, case-sensitive words such as `agent-kit`. The registry
check adds no paths, remote URLs or file contents. A name alone cannot identify
a specific checkout. The check does not verify project code or deployments.

Obo checks again before sending. If the examples or registry change, review a
fresh preview. Older advice, including advice saved before this check existed,
stays available under **Earlier assessment** or **Earlier diagnosis**. Reassess
with **Preview assessment** or request a new diagnosis with **Preview analysis**.
Opening a discovery never spends model credits or dismisses it automatically.

### Discuss a fix

Open a discovery, select the examples to include and choose **Discuss fix**.
Ask about alternatives, exceptions or a draft change and a test. The discussion
works with the selected excerpts even if the discovery has no assessment.
It cannot read the working tree, edit files, or replace the assessment.
Use **Review skill** separately when you want to propose a change.

**Preview request** shows the instructions, selected context and draft. Opening
the chat and picking a suggested question stay local. Choose **Send** or press
Enter to send the message with that context to your configured model.
Shift + Enter adds a line. Each message uses one model request. Usage limits
or API charges apply.

Obo includes an assessment or diagnosis only when it is current and all its
cited examples are selected. It sends up to eight recent question and reply
pairs that fit the request limit and share the same evidence and model settings.
Changing that context can leave earlier messages visible only on this device.
Obo saves successful exchanges in the local project history for this discovery.
**Clear chat** removes the thread after confirmation. **Delete reviews** removes
all discovery chats for the project.

### Check discovery progress

The sidebar shows how many exchanges are awaiting approval. After
analysis, a brief message reports how many exchanges were analysed and how
many new discoveries appeared. Obo opens the first new discovery, giving
priority to the Inbox. An analysis can also update an existing discovery
or save an observation for future matching without creating a new discovery.

During analysis the dialog shows the current step and elapsed time. Obo
fits up to 12 exchanges into each request and saves the results after each
successful response. For longer selections, a progress bar tracks saved
exchanges across requests. **Stop after this request** lets the current
request finish and leaves the rest pending.

Open **⋯ → Analysis history** to check the total number of eligible exchanges
analysed. Obo keeps the last 20 attempts per project and history folder
locally. Each entry shows start time, provider, selection size, saved count, duration,
distinct pattern count and outcome when available. It excludes conversation
text, model responses and raw provider logs.

If a request fails, Obo stops the queue. Completed results stay saved. Review
the message and preview the remaining selection before retrying. Obo shows
a usage limit when Codex reports one. It cannot measure remaining subscription
quota. Interrupted runs appear after restart. The provider may still count a
request sent before interruption.

Obo saves scan progress, model titles, assessments, citations, resolutions,
dismissals and the latest diagnosis locally. These survive index rebuilds. Previous rule-based
groups and their decisions do not carry over to semantic results. Existing
history starts pending. **Dismiss pattern** hides a result until you restore
it from **Archived discoveries**. **Delete reviews** in Settings clears discovery data
along with all other review data for the project.

## Start a review manually

1. Check the project and Codex history paths in Settings. Register the skill
   source and choose **Save and index**.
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
   case, or mark a standing rule for all linked projects. Use **Check project
   impact** to see which projects could be affected.
   Preview the complete request. Go back to remove sensitive turns. Only
   **Analyse** starts a review. Obo never applies the recommendation automatically.
4. Check the citations, current instruction, proposed diff and verification
   case. **Accept** saves the decision. **Apply** writes the registered file. All links see the change immediately.
   Revising clears acceptance. The app never stages or commits. Avoid editing
   that file concurrently with the final replacement. **Undo** requires
   unchanged applied bytes and mode. A conflict leaves a reverse diff for
   manual resolution.
5. Record **worked**, **recurred** or **inconclusive** after a fresh test.
   Select one later turn in Conversations and link it from Improvement history, or
   enter an observation. Unchecked changes remain **untested**.

## Inspect skills and instructions

In **Conversations**, use **Skill context** for the focused result or **View
context** on any turn. In **Skills**, use the turn selector to compare selected
evidence from different times or directories. Filter by name, path or scope,
or choose a group such as **In transcript** or **Duplicate names**. Select
a source to inspect the current file and expand **Source and version**.

Choose **Inspect external instructions** on the turn overview to check for
conflicts. This optional scan reads current files, including linked personal
skills. Use the **External instructions** filter to see additional files.
**Hide external instructions**, switching turns or refreshing clears the
view. Obo does not add these files to the registry, first-scan records or
deployment counts. Any assessment you explicitly save stays local.

| Source | What Obo checks |
| --- | --- |
| Project or registered worktree | Each directory from the root through the recorded working directory, including its `.agents/skills` and first nonempty `AGENTS.override.md` or `AGENTS.md` |
| Personal, on demand | `~/.agents/skills`, `$CODEX_HOME/skills`, its `.system` directory, global instructions in `$CODEX_HOME`, and `/etc/codex/skills`. The default Codex home is `~/.codex` |
| Plugins, on demand | Local skills under `$CODEX_HOME/plugins/cache`. Cached versions may be disabled or obsolete |
| Transcript | Paths recorded through the selected turn, even when no current file is available |
| Registered | Skills from registered directories and tracked files from registered Git checkouts |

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

**Analyse** and **Send** pass their instructions and selected context over stdin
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
responses and `max_completion_tokens`. Each request has a 45-second timeout,
without tools, redirects or retries. Discovery scans allow up to 6,000 output
tokens for multiple assessments. Other requests allow 1,800 output tokens.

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
  terms, paths, instruction metadata, chat messages, model responses and complete skill backups. It is unencrypted.
  Settings can delete the active project's reviews and undo copies without
  changing any working files. Backups outside the app are unaffected.
- Editing requires regular, registered UTF-8 skills up to 2 MB with YAML name and description.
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
deterministic model. The native smoke test selects the project and history folders in GTK,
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
