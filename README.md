# Obo

Obo looks for recurring opportunities to improve specs, instructions, skills,
agent harnesses and system prompts in your Codex history.
In **Discoveries**, compare the agent’s replies with your corrections, discuss
a fix, review a change to one file at a time and record whether it worked.
Open **More** for Conversations, Agent Configuration, Improvement history,
Deployments and Git.

Open **Codex** beside Discoveries to run the interactive CLI in a full-width
tab. Closing Obo leaves any coding agents you started outside Obo running.

Open **Metrics** to see the active project's conversation activity over the
last 7 or 30 days. Select a bar to open that day's turns in Conversations.
The period only changes the chart. Analysis coverage and discovery counts
use the full indexed history. Fix outcomes include all currently applied
changes in the project's improvement history. Viewing metrics uses local
data and requires no model connection.

### Evaluate discovery

Open **Metrics → Performance** to see whether discovery is keeping
up. Obo checks the last seven UTC calendar days within the 20 attempts
retained for this project and history folder. It filters by provider
(Codex or API) when connected. Only completed scans contribute to timings.

**Benchmark MiniLM** appears when any of these suggested thresholds is met.

- Completed scans that started on one UTC day took at least five minutes in total.
- Clearing pending exchanges would take at least five minutes at the measured
  rate (total exchanges divided by total scan time, after five completed scans).
- At least two scans failed because of provider quota or rate limits.

The estimate assumes similar batches and excludes waiting for a daily reset.
The minimum request count assumes full batches of 12 where possible.
Obo's automatic request allowance is separate from provider quota and charges.
The flag suggests comparing speed, request volume and
missed discoveries on the same exchanges before adopting a local filter.
It never changes how Obo analyses exchanges.

P95 uses the nearest rank among completed scans. Request counts and token
totals start with new scans. Older attempts still contribute to timings.
The panel shows how many exchanges have request counts and how many requests
reported token usage. Missing usage stays unknown. Tokens can include cached
input and do not establish cost.

**Metrics → Quality** shows review and fix outcomes. Use **Benchmarks** to
compare discoveries against labelled examples. **Earlier ratings** keeps
historical model and manual ratings separate while the evidence still matches.

Scans omit unsupported findings. Reassessment returns no new assessment
when the selected examples are insufficient, preserving the saved result.
Older findings the model rejected remain in **Earlier analysis** unless
you already made a decision about them.

Acceptance counts decided edits across the project,
including undone edits. Fix outcomes cover currently applied edits with a
conclusive result. Resolution time uses the latest assessment and the recorded
resolution for currently resolved discoveries with both timestamps.

### Benchmark a model or prompt

Open **Metrics → Benchmarks → Preview benchmark**. Check the 12 synthetic
exchanges and expected labels before running. The two examples for each of
the five improvement categories should form a pair. Two examples should
produce no finding. Each exchange stands for a different session.

Each run uses five manual requests to the configured provider, outside the
automatic discovery limit. Charges or subscription limits can apply.
Obo sends the discovery prompt, synthetic examples and built-in context.
It keeps the answer key, project history and skill registry local.
The first two requests are identical. The third reverses the order.
The final two split the cases in half and pass predicted titles and
categories from the first half to the second. You can stop after a request.
Only complete runs enter the comparison. Benchmarks do not change discoveries,
scan coverage, ratings or fix outcomes.

The first pass scores exact groups by category and citation set, ignoring
title wording. Singletons and duplicates count as extra predictions.
Repeatability compares the first two predictions by intersection over union,
including multiplicity. Order and batch agreement compare the corresponding
replays to the first pass. Two empty predictions give no agreement score.
Use **How scoring works** and expand the predictions to inspect errors.

Obo keeps the latest 20 completed runs per project and history folder,
including model label, prompt fingerprint, time, reported usage, predicted
titles, categories and synthetic case IDs. Compare against a previous run
on the same suite after switching models or updating Obo. Codex identifies
the subscription connection, which may use different underlying models.
**Delete reviews** also clears ratings and benchmark history.

These scores check grouping and classification on a small reference set.
They cannot establish project recall, judge the meaning of a recommendation
or predict MiniLM savings. With only five expected groups, one miss changes
recall by 20 percentage points. Before adopting a filter, compare both
strategies on a larger set of independently labelled project examples,
including missed findings, request counts and elapsed time.

### Test optional instructions offline

Open **Metrics → Benchmarks → Instruction selection experiment**. Choose
one workflow and one optional section. Use cases where Obo normally includes
that section. Score the same case with and without it, keeping the provider,
model, prompt version, settings and success criteria fixed. Choose a context
tag observable before the request. Keep related examples together when
splitting the data so test examples are independent of training.

Paste five space-separated columns per row. The following two rows illustrate
the format. A score of 1 means pass and 0 means fail.

```text
train case01 short 1 0
test case02 long 0 1
```

The columns are split, unique case ID, context tag, score with the section
and score without it. Supply at least 20 training pairs and 10 test pairs.
For each tag with at least five training pairs, the experiment tries skipping
the section if that helped more often than it hurt. Ties, rare tags and new
tags keep the section. The comparison shows held-out passes, wins, regressions
and skipped sections. These exploratory minimums establish no statistical
guarantee. Inspect the losses and repeat with new data before considering a
policy change. The experiment uses only the pasted scores, stores no rows,
calls no model and cannot change live selection. Mandatory rules are excluded.

## Install on Linux

Use Python 3.11+ linked against SQLite 3.43+ with FTS5, Git, GTK 3,
WebKitGTK 4.1 and Node 22.12+ with npm. On Ubuntu 24.04, install the GTK
bindings for the system interpreter. Run the following from the repository
root with Node already installed.

```sh
sudo apt-get install git python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 gir1.2-vte-2.91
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

## Edit the running Obo window

After setup, close the installed app once and run `npm run dev` from this
checkout. It uses your usual Obo data and keeps the desktop window and
Codex terminals open as files change. Only run this in a trusted checkout.
Saved code runs with Obo’s permissions and can access your local Obo data.

Open **Codex** and choose **Edit Obo** in the status bar to work in this
checkout without changing the project you’re reviewing. Choose **Project Codex**
to return to the project session. If Obo itself is the active project,
**Codex** opens the checkout directly.
Codex still uses its normal permissions and approval prompts.

- CSS changes update in place. TypeScript and React changes rebuild the
  interface. Python and `obo/agent/` Markdown changes reload the application
  and bridge actions. Restart to apply native terminal settings.
- A reload returns to the same tab. Filters and selections can reset.
  **Reload pending** means you may need to finish an action, close a dialog
  or menu, leave a text field or switch away from a page with a text area.
- If a build or import fails, check the terminal running `npm run dev`.
  Fix the error and save again to retry.
- Restart development mode for changes to the native GTK window, terminal
  implementation, launcher or dependencies. To update the installed app,
  build and reinstall as described above.

## Use Codex inside Obo

With `codex` on your PATH, select **Codex** to start an interactive session in
the active project. Use **Ctrl+Shift+C** to copy a selection and **Ctrl+Shift+V**
to paste. You can switch tabs or projects and return to the same session.
Exit the CLI to end that session. **Start Codex again** opens a fresh one.
Obo asks before closing any running terminals when you quit.

The tab uses your CLI configuration, sign-in, permissions and approval prompts.
It can edit project files independently of Obo’s review and undo workflow.
Obo sends no initial prompt or review excerpts. CLI sessions saved in your
configured history folder are eligible for indexing like other conversations.
The tab works with Obo analysis turned off. The VTE package is optional if
you only use the review tools.

### Check Codex usage

Open **Codex usage** at the bottom right of any project window, including
the Codex tab. When the project uses **Codex subscription**, the bottom
bar shows the lowest remaining percentage among the reported Codex windows
and a countdown to its reset. It refreshes about every five minutes while
visible. For other connections the check runs only when you open the panel.
**Refresh usage** requests a new reading. Closing the panel restores the
terminal without restarting it.

Obo uses the signed-in CLI's [app server](https://developers.openai.com/codex/app-server/)
to read rate limits and token activity. These requests send no conversations
and start no model turns. The panel shows reported windows, local reset
times, credits and available resets. The pace estimate assumes usage
continues at the average rate since the start of the window. It cannot
predict changes in workload or convert your allowance into remaining tokens.
Missing measurements appear as dashes. Obo never redeems a reset.

**Daily** shows seven UTC days including today. **Weekly** groups the last
28 days into four seven-day periods. The account total includes activity
outside Obo. The project count covers newly recorded Codex replies to Obo
requests, including benchmarks and reviews, and excludes interactive terminal
sessions. Obo keeps daily project totals locally for up to 31 days of activity.
Deleting the project's reviews clears these counts. Account readings stay
in memory. The seven-day share appears only with seven reported dates and
complete token counts for recorded replies. It assumes a single account,
may undercount when tracking first starts and can differ from billing.

**Quota protection** defaults to off. For a project using Codex, save a
reserve of 1–99% to check limits before each automatic discovery request.
Obo pauses when any Codex window reaches the reserve or limits are unavailable.
Requests already underway can cross the threshold. Manual requests are
unaffected. Use **Resume automatic discovery** in Discoveries to retry.
Saving 0 disables protection.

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

To review, edit or link an existing skill, register its source first. In **Settings → Registered skill sources**, pick a trusted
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
in place. For remote sources this is the local clone. Registration and edits stay local.
Under **More → Agent Configuration → Skills**, select a registered skill and
choose **Open in Skills** to review it even before linking it.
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

### Consolidate identical skills

**More → Agent Configuration → Skills** marks identical skill folders automatically.
Obo compares file contents, executable flags and directory structure, including
hidden files. It skips folders containing links, nested Git checkouts or special
files, and limits each comparison to 512 entries, 16 levels and 16 MB per folder.

Choose **Consolidate…** to review the registered source and an untracked
`.agents/skills/<name>` copy in the active project. **Replace copy with link**
rechecks both folders, moves the original to a private `skill-backup-*` folder
in Obo's state directory and creates a managed symbolic link. This requires
the project and backup to share a filesystem. The confirmation result shows
the backup location. Changes through the link affect the shared skill.
Keep the local link out of commits. To restore the original, remove the
managed link from **Deployments** and move the saved folder back.

### Manage skills in Git

Open **More → Git** to see the active project's `.agents/skills` and all
registered Git skill folders. **Register checkout** adds a local repository
or its skills folder. **Add repository** previews a clone by URL.
**Refresh** reads local changes and the last known upstream state.

- **Review changes** compares a new or edited `SKILL.md` with the current
  commit. **Commit skill** saves just that file. Other staged and unstaged
  changes stay in place. For deletions, conflicts, mode changes or different
  staged and working copies of the same file, use your usual Git tools.
- **Commit and push** is available on a branch in sync with a single
  upstream. After committing locally, **Review push** can publish the
  same Obo commit if it is the only commit ahead and the file still matches.
  Obo commits the reviewed bytes directly and skips hooks and filters.
- **Share a project skill** copies a project skill into a writable Git
  library. If the destination already tracks it, **Review changes or merge**
  lets you select additions and preserve the library's instructions.
  The original project file stays in place.
- **Skill drafts** opens current discovery drafts. Publishing one here
  uses the same review and verification rules as Discoveries.
- **Check for updates** fetches a registered library's upstream for review.
  **Show skills** opens Deployments filtered to that library.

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
during the update. Updates never push or run on a schedule.

## Discover improvements

**Discoveries** opens after setup. Choose **Settings → Model connection**,
select **Codex subscription** or a **Chat Completions API**, then **Save and
index**. With the model off, you can still search conversations and inspect
saved discoveries. Only the model identifies patterns.

Each new discovery names a proposed change and its target. For example,
“Use uv” alone is a preference. Repeated corrections about an ambiguous
setup guide could support “Specify uv for dependency installs in project
instructions.” Product requests, bugs and execution mistakes qualify only
when they reveal a specific gap in one of the five areas. A harness change
might add a check to the agent runner or change the context it supplies.
A single exchange can support several discoveries. For example, a missing
runner check and an unclear skill step get separate assessments, discussions,
reviews and verification results. Obo keeps the category consistent during
reassessment.

Most discoveries need two conversations. **New skill proposals** can come from
one conversation when at least two distinct user follow-ups in the same
model request establish a reusable procedure. For example, asking when to
switch models and then asking how to check accuracy and repeatability could
support an [evaluation skill](obo/agent/skills/evaluate-discovery/SKILL.md). A request
for a metrics tab alone is insufficient. Changes to existing skills still
need two conversations.

Open **Problems encountered** to review the proposal and its evidence.
Check whether an existing skill already covers the workflow. You can choose
**Plan this skill** and **Move to Suggested Improvements** without drafting it.

To create a draft, choose **Draft skill…** and review the examples in the
request preview. **Generate draft** sends the selected evidence to the model
and saves a proposed `SKILL.md` and destination separately from the assessment.
Installation is a separate step. **Copy draft** copies the full file, including
its YAML header.

### Install a new skill from a discovery

1. From **Problems encountered** or **Suggested Improvements**, choose **Review and install**.
   Obo preselects the **Recommended** destination in blue, even if a copy
   already exists elsewhere. The badge stays on Obo’s choice when you
   select another destination. New drafts include a reason for the recommendation.
   Obo uses local rules for older drafts.

   | Destination | When to use it | Where Obo writes the file |
   | --- | --- | --- |
   | Project | Instructions tied to this codebase | `.agents/skills/<name>/SKILL.md` in the project |
   | Shared library | Workflows reused by several projects | `<name>/SKILL.md` in a writable registered library |
   | Personal | Private workflows or individual preferences | `~/.agents/skills/<name>/SKILL.md` |

2. Check the path and choose **Install skill**. Obo rechecks the draft and
   refuses occupied destinations or duplicate names in the selected folder.
   Installation creates a regular file. It leaves Git and links unchanged.
   **View installed skill** reopens a matching installation. Choosing
   **Install copy** elsewhere leaves the original in place.
3. To share a draft, select **Shared library** or use **Share in Git library**
   from the installed project skill. Choose the registered repository. **Review
   Git changes** shows the proposed file, branch and push destination before
   writing anything. The project copy stays in place.
4. If the library already tracks a skill with the same name at that path,
   **Review merge** shows the proposed additions. Use **Choose additions** to
   exclude paragraphs, then undo or redo your choices before committing.
   Obo keeps fenced examples together, skips identical paragraphs and preserves
   the original YAML and instructions. Check for conflicting advice. Uncommitted
   changes to the target block the merge.
5. **Commit skill** creates a local commit containing only the reviewed file.
   **Commit and push** publishes it to the displayed upstream when the branch
   is in sync. For GitHub and GitLab HTTPS remotes, **Use SSH for this push**
   uses your existing SSH key and leaves the repository settings unchanged.
   Obo checks the remote branch after pushing and remembers the successful
   connection method for that remote. Credentials stay with your SSH agent
   or Git credential helper. After a successful push,
   open the commit on GitHub or GitLab from the result or **Fix history**.
   Other staged and unstaged files stay untouched. Obo uses the
   reviewed bytes directly and skips Git hooks and filters. Use your usual
   Git tools if your repository requires them.
   **Close for now** leaves the skill local. In **Metrics → Verification queue**,
   choose **Review Git changes** to publish an uncommitted skill. If a push
   failed, **Retry push** shows the existing commit and destination. After
   an HTTPS sign-in failure, Obo preselects SSH when supported. Confirm
   with **Push with SSH** or **Push commit**. Obo checks that the commit
   contains only the reviewed skill and is the only commit ahead of the
   upstream branch.
6. For a shared library, use **Deployments** to link the skill to projects.
   Git libraries need the file tracked first. A complete, verified publication
   moves to **Resolved**. Archiving leaves files in place.

### Find text in the current view

Press **Ctrl+F** or **Cmd+F** to search the current view, including long
prompts and multi-line drafts. When a dialog is open, Find searches only that
dialog. Expand collapsed sections to include their contents. Find ignores
case and treats punctuation literally.

Press **Enter** or **Shift+Enter** to move between matches and **Esc** to
close Find. The focused file comparison and Codex terminal keep their own
keyboard shortcuts.

### Compare changes

**Split** aligns original and proposed lines with shared scrolling. **Unified**
shows one column and opens by default for new files. Use **Full file** when
available to include unchanged lines. The arrows and the markers on the right
jump between changes. **Expand diff** gives the comparison the full window.
Very large patches open as plain unified text.

With the comparison focused, press **Alt+↑** or **Alt+↓** to move between
changes. **Ctrl+F** or **Cmd+F** searches displayed lines. Press **Enter** or
**Shift+Enter** for the next or previous matching row and **Esc** to close search.

### Indexing and refresh

Obo indexes existing and new history locally. In Manual mode it checks for
changes on startup, on refresh and every five minutes while Discoveries is
visible with no dialog open. Every user follow-up immediately after a Codex
reply is eligible when there is an earlier user request in the same
conversation. There is no keyword
or language filter. Indexing and refreshing alone never send a model request.

### Schedule discovery

Choose **Settings → Automatic discovery** after connecting a model, then
**Save and index**. Each project has its own schedule.

- **Manual** is the default. Review and approve each selection.
- **Notify** shows a prompt in the status bar when a batch is ready. Open
  Discoveries to review, adjust and approve the pending exchanges.
- **Automatic** authorises Obo to send **existing and future pending
  exchanges** to the selected model without another preview. Requests include
  shortened requests, replies and follow-ups, up to 64 earlier pattern titles
  with their categories, and relevant Obo navigation and registration details.
  Subscription limits or API charges apply. File reviews, edits and deployment
  still need your approval. Changing the connection, history or worktrees in
  Settings resets the mode to Manual.

Notify and Automatic check the active project when you open Obo or switch
projects and every minute across tabs. Checks wait while a dialog is open.
Closing Obo stops scheduling. The next launch catches up on pending work.
The first matching condition triggers the batch.

| Default | What counts |
| --- | --- |
| 5 conversations | Distinct sessions with at least one unanalysed exchange |
| 12 exchanges | Pending exchanges across the project, even within one session |
| After compaction | A recorded compaction with a pending exchange before it in the same session |
| 15 minutes idle | Time since the latest visible project message, with exchanges pending |

Set a threshold to **0** to disable it or uncheck compaction. Obo only tracks
the compaction marker. Its summary is excluded from discovery. When any trigger
fires, automatic analysis processes pending exchanges oldest first, up to
**10 automatic requests per project per UTC day** by default. Change the cap in
Settings. Each attempt counts, including failed and interrupted requests.
Manual requests are separate. Unfinished batches carry over to the next day.

The status bar shows progress and **Stop after this request**. **Metrics → Overview**
shows trigger counts, time to idle, the last run and requests left today. Open
**Discoveries → ⋯ → Analysis history** to see what triggered each automatic run. A provider
error, interrupted request, manual stop or deletion of reviews pauses automatic
analysis. Check the pending history and choose **Resume automatic discovery**
to continue. A provider may have counted an interrupted request.

### Review pending exchanges manually

1. Choose **Review pending exchanges** in the sidebar. The button shows how
   many exchanges await approval. All are selected by default.
   Use **Older** or **Newer** to inspect pages and uncheck individual exchanges.
   **Clear selection** and **Select all** apply across every page. When all
   exchanges are selected, Obo refreshes the selection before preview and
   flags any change. Partial selections keep only the exchanges you chose.
   Each row shows the local time, the last Codex reply and your follow-up.
   Even a short reply like “yes” can refer to a different suggestion each
   time, so Obo keeps each occurrence separate. The preview also includes
   the preceding request. A follow-up can be the next request. Obo shortens
   long messages.
2. Select **Preview discovery** to review the selected excerpts, the number of
   model requests and the instructions. By default, the preview also includes
   up to 64 pattern titles and categories from earlier runs in this project and history folder,
   including single examples and dismissed patterns. Titles with earlier
   general feedback classifications are excluded. Uncheck the comparison
   option to omit those earlier titles. **Analyse** approves the entire
   selection once. Obo sends requests sequentially, reusing pattern titles
   generated during the run so it can match feedback across requests.
   Exchanges that arrive later stay pending.
3. The model groups examples that support the same improvement. Obo checks
   the category and citations and saves titles locally for future matching.
   The two-conversation threshold applies except for new skill proposals.
   Check the evidence yourself. Shortened excerpts, limited earlier titles
   and model errors can cause missed or incorrect matches.
   Unselected exchanges stay pending.
4. Open a discovery to see what happened, whether the problem still exists
   and what to do or check next. For unconfirmed issues, expand **Reasoning
   and uncertainty** to see the model’s assumptions. In **Suggested Improvements**,
   **Reasoning and exceptions** includes the model’s original recommendation
   and its rationale.
5. Expand **Supporting evidence** to see up to eight recent examples.
   Obo uses all these examples automatically. This view is read-only.
   The Codex replies and your follow-ups are historical excerpts. Obo shows one
   per conversation for ordinary findings and individual exchanges for new skill proposals.
   **Cited in assessment** marks the excerpts used for the recommendation.
   **Open citation** shows an older exchange in place. **Open conversation**
   opens the surrounding messages for a deeper investigation. Skill badges require
   a recorded read or instruction block between the request and reply.
   These signals cannot establish what caused a mistake. For unregistered
   skills Obo can show the folder name from the transcript without opening
   the file. Choose **Related skills → Register with Obo** to add a trusted source.
6. When the model matches an earlier pattern by title, the assessment uses
   excerpts from the latest matching request. Obo labels this limitation.
   To reassess a finding, choose **⋯ → Reassess discovery…** beside the
   title. An assessment needs at least two examples.
   If the assessment is missing or outdated, choose **Preview assessment**
   directly. Review the request before choosing **Analyse**.
   A new assessment replaces the previous one and keeps any separate diagnosis.
   Opening an older discovery sends nothing.
   If an assessment or diagnosis finds no supported improvement in the
   selection, Obo leaves the saved results unchanged.
7. For a separate diagnosis, choose **⋯ → Diagnose separately…** beside the
   title. Inspect the excerpts and registered skill signals before
   choosing **Analyse**.
   Obo flags later changes to the group. Neither discovery nor diagnosis
   edits files.

### Keep sensitive evidence out of a request

Expand **Privacy exclusions** in the request preview to omit sensitive
examples from a discussion, diagnosis or assessment. An example sharing
an excluded message is also omitted. In a skill or file review, you can
exclude individual turns. Obo rebuilds the request locally and shows the
revised contents before sending. Check any file contents and saved next
step separately for sensitive information.

Exclusions last for the current preview or open discussion. Reopening
starts with all the examples, even if the last diagnosis used fewer.
The original evidence stays available.

### Browse agent configuration

Open **More → Agent Configuration** for a local inventory of the active project,
its configured worktrees, registered skills and harnesses, and files attached
to discoveries in this project and history. **Refresh** rescans the sources.
Search across categories by name, symbol, path or purpose.

| Category | Examples Obo detects |
| --- | --- |
| Specs | `specs/`, `SPEC.md`, acceptance criteria |
| Instructions | `AGENTS.md`, `CLAUDE.md`, directory rules |
| Skills | `SKILL.md` files, including unregistered project skills |
| Harnesses | Markdown in `harnesses/`, agent runners, tool controls and evaluation code |
| System prompts | Prompt files, embedded definitions and Obo’s built-in prompts |

### Where Obo keeps its own guidance

Each category has a directory in [obo/agent](obo/agent). The wheel includes
the Markdown files. Obo loads them from its own package at startup. Opening
a different project never changes the running app’s instructions.

| Directory | What to edit |
| --- | --- |
| [system-prompts](obo/agent/system-prompts) | The workflow prompts, including [Discovery assessment](obo/agent/system-prompts/discovery-assessment.md) |
| [instructions](obo/agent/instructions) | Discovery scope, [discovery assessment rules](obo/agent/instructions/assessment-rules.md), current Obo context, [how Obo manages skills](obo/agent/instructions/registration.md) and the optional saved-step prefix |
| [specs](obo/agent/specs) | The [discovery assessment format](obo/agent/specs/assessment.md), including JSON fields and allowed values |
| [harnesses](obo/agent/harnesses) | Request settings, terminal settings and synthetic benchmark cases |
| [skills](obo/agent/skills) | The example evaluation skill in its own directory with a `SKILL.md` file |

### What does Obo assess?

Obo checks whether your conversation examples support a change to the agent’s
instructions, skills, specs, harnesses or prompts. **Discovery scan** looks
for patterns in new conversations. **Discovery assessment** checks an existing
discovery against the examples you select.

To distinguish similar findings, Obo asks which change would fix the issue.
A faulty shared rule calls for an instruction improvement. A correct rule
omitted or misordered in a particular template calls for a system prompt
improvement. If the correct template exists and the runner supplies the
wrong guidance at request time, investigate the harness. A bad answer alone
cannot identify its cause. The synthetic discovery benchmark includes a pair
for each distinction. Older runs stay separate when the suite changes.

**Specs → Discovery assessment format** opens on **Response format**.
Every full assessment has nine required fields. The `target` names one existing
asset mentioned in the cited examples. It is `null` for new assets or when
the examples do not identify one asset. Select **Target** on a discovery to
find an exact match in the same category in **Agent Configuration**. Matching
runs locally. If several assets match, choose one by its path. If none match,
choose **Show all** to browse the category.

The boolean `new_asset` is `true` for a proposed addition in any of the five
categories. It is `false` for edits, even when the existing asset’s name is
unknown. For example, a new harness has classification `Harness improvement`,
`new_asset` set to `true` and `target` set to `null`. Choose **Plan this harness**
to save the proposal. Drafting a `SKILL.md` is available only for new skills.

Obo tracks relevant navigation changes locally. **Source** shows
the Markdown template. If a project customizes the format, **Response format**
shows the expanded project text. **Instructions → Discovery assessment rules**
explains how the model chooses values and when to propose a new asset.
**System prompts → New skill draft** contains the separate drafting instructions.

Select **System prompts → Discovery assessment** to read the assembled
prompt. In **Prompt text**, select a section label to open the instruction,
spec or prompt source it comes from. These labels stay out of copied text
and model requests. **Source** shows the Markdown template. Under **Depends on**, open
**Discovery scope** to see which prompts use it. **Used by** lists the
scan, assessment, diagnosis and discussion prompts.

### Inspect and compose a system prompt

Open **Assembly order** for the sequence, reason and revision of each section.
For a conditional workflow, use **Preview request context** to see each
combination and any skipped guidance. The model request preview also shows
the assembly for the actual local instructions. The provider can add its
own context. The **Version history** of a prompt, instruction or spec
keeps the latest 20 changes observed during Agent Configuration scans for
this project and history folder. It stores source and dependency fingerprints,
timestamps and affected workflow names. It cannot reconstruct unobserved
edits or restore historical text. **Delete reviews** clears this history.

In a writable Obo checkout, choose **Edit → Change section order**. Add a
shared section from the list or move a section with the arrows. Each text
passage between references moves as a unit. Check the source and **Preview
diff**. Under each changed request variant, **View assembled candidate**
shows the result for a full-file edit. Excerpt reviews omit that full text.

Use one reference per line at a sentence boundary. Only registered Obo
documents in the same checkout can be included. Obo never interprets paths,
code or conditions from the conversation. These two references use fields
supplied by the review harness.

| Reference | Included when |
| --- | --- |
| `{{inbox_step:instructions/saved-next-step.md}}` | You include a saved step in a file or skill review |
| `{{possible_routes:instructions/route-evidence.md}}` | A file or workflow review has possible routes |

Keep the trust rule independent of both conditions. Saved steps and routes
stay in the JSON evidence. Registration guidance also travels as context.

Preserve references such as `{{instructions/discovery-scope.md}}` when
editing the surrounding prose. Obo expands only known sections and fills
`{{classes}}` and `{{statuses}}` from the values accepted by
its validators. The saved-step prefix applies to file and skill reviews
only when you include that step.

The harnesses link to their Python implementations. Obo reads settings
from the TOML blocks and cases from the benchmark table. Permission checks,
validation and execution stay in Python. In an Obo checkout the library
shows the Markdown harness for each group of modules. You can still register
a specific implementation file for review.

Installed files are read-only in Agent Configuration. When the project
contains an identical copy of Obo’s guidance, the library shows the project
copy once. Use [development mode](#edit-the-running-obo-window) to try
changes locally, or rebuild and reinstall to update the installed app.

### Edit agent configuration locally

Select a writable item in **More → Agent Configuration** and choose **Edit**.
Change the text, choose **Preview diff**, then **Save**. **Back to edit**
keeps your draft. These steps need no discovery or model connection.

- Specs, instructions, standalone prompts and harnesses open the full file.
  For an embedded prompt, edit its source definition, including quotes and
  variable names. Check **Used by** before changing shared instructions.
- Registered skills open the body of `SKILL.md` and preserve the YAML header.
  Saving a shared skill changes it for every linked project.
- Saving updates the local file and rescans Agent Configuration. It does
  not commit, deploy or reload the agent. Test the result in a fresh session.

Choose **Undo** on the edited item, check the reverse diff and choose
**Confirm undo**. Obo keeps the previous version of each edited file in its
private database for this project and history folder, even across restarts.
Undo requires the saved content, permissions and folder to still match.
If an edit removes a detected prompt or harness, look for **Manual edit**
in the same category. **Delete reviews** clears these undo copies too.

### Check a change against its workflow

Obo’s own entries explain when each item is used, what it can influence
and which responsibilities belong elsewhere. These descriptions come from
the app’s workflow definitions and stay independent of the editable text.
**Depends on** groups the guidance an item includes by category, including
indirect dependencies. **Used by** groups the workflows that use the item.

For other projects, select a prompt or harness and look for **Possible call order**.
Obo parses Python, JavaScript and TypeScript locally with Tree-sitter. It follows
supported model calls, literal file loaders, local bindings, named imports,
simple helpers, branches, early returns and short loops over literal lists.
Separate routes show alternatives. Select another step to inspect its prompt.
Expand **Call sites** for the harness and line numbers.

- **Confirmed** means the code explicitly references the prompt at a recognized
  call. This does not establish that the route ran.
- **Inferred** means the match depends on a convention, such as a helper or
  a unique filename matching a short prompt name.
- **Unknown** means Obo could not identify a prompt or trace its order.
  Dynamic selection, concurrency, custom wrappers and unsupported languages
  can leave gaps. Obo neither imports nor runs project code.

Each trace stays within one checkout. The view shows up to 12 paths with up
to 24 calls each. For example, one branch can skip assessment and go directly
to a recommendation. Pasting the recommendation into the first prompt can
affect every branch that uses that prompt.

**Workflow check** runs locally on a manual diff and on a proposed or revised
model edit. It looks for newly repeated passages within the file and compares
Obo templates with their companion prompts, specs and instructions. It also
flags broken Obo templates and removed references. For other projects, it
prioritizes prompts on the same routes across folders, then compares
nearby text documents in the same `prompts`, `system-prompts` or
`system_prompts` directory. It checks up to 40 nearby documents and 512,000
characters in total. The wording check skips drafts or originals over 256,000
characters. A partial check is marked in the preview.

For Obo’s templates and shared guidance, each affected workflow is checked
locally with synthetic inputs for every supported combination of conditions.
The check builds both API and Codex request envelopes, verifies the required
sections and response vocabulary, checks the evidence boundary and request
size, and compares request fingerprints. Missing, circular or repeated
references, split sentences and recognized direct contradictions block saving
or approval. Obo checks again before writing. For other projects, new
literal contradictions in Markdown, text and prompt files produce warnings.
The checks can miss conflicts in meaning. They do not test how a model
answers. Use a benchmark or a separate review to assess behavior.

For example, if you paste an assessment rule into a scan prompt, check whether
the scan needs that rule or should leave it to assessment. Revise the diff or
acknowledge an intentional overlap before saving or accepting it.

For possible conflicts in meaning, expand **Optional model review**. You can
describe the intended change or supply missing context. When available,
file edit requests and the independent review include possible call orders
using anonymous prompt IDs. The route summary omits paths, branch expressions
and source code. **Preview workflow review** shows the diff, applicable Obo
responsibilities and the instructions for a fresh review. Related document
text is opt-in. Obo rechecks the trace before sending or applying the edit. Check the preview for sensitive content
before choosing **Analyse**. This sends a separate request using your configured
connection and can incur usage charges. It omits the original chat and the
editing model’s rationale. A line selection limits the target diff to those
lines. The reviewer can report risks and suggest a test. You still decide
whether to save or apply the change.

### Review an item with a discovery

Open **⋯ → Browse agent configuration** on an active discovery and select a
project item in the matching category. **Review changes** attaches the file to
that discovery. For an embedded prompt, the review starts with its defining
lines selected. Confirm the symbol and scope before reviewing. Skills must be
registered before review. Find saved reviews in **More → Improvement history**.

Detection uses filenames, folders and static source analysis. It can miss
custom layouts or misclassify general-purpose tests. Python prompt definitions
can include literals, concatenation, simple joins and references to shared
constants. Obo also recognizes simple JavaScript and TypeScript prompt
declarations. Dynamic definitions may show only their source. Detection
does not establish what ran in a historical session.

The scan runs locally without executing project code or contacting a model.
It skips links, Git metadata, Obo state, the active history folder, common
dependency and build folders, and most hidden directories. It checks up to
20,000 entries per root, 16 directory levels and about 24 MB of candidate
project files. Files must be regular UTF-8 text files you own, up to 2 MB.
Automatic harness and embedded prompt detection skip source files longer
than 512,000 characters.

### Find and manage a harness

Open **More → Agent Configuration → Harnesses** to inspect detected agent
controls. Select a responsibility such as **Tool permissions** to see why
the file was included and which lines matched. **View full file** shows
the surrounding implementation. When you start a review here, the selected
excerpt remains the default even after viewing the full file. Check or
adjust the line range in the review.

Obo reads Python syntax and looks for recognized calls, commands and
configuration keys in other supported files. For example, a workflow running
`codex exec` qualifies, while a workflow that only runs `pytest` does not.
The results are candidates. Custom wrappers and dynamically constructed
commands may be missed, and a match does not prove the code ran.

Use **Register harness** to select a local runner, check
or configuration file. Obo remembers that file across projects. You can
search by name or path and read the current source in the library.
**Manage registrations** lists reusable harnesses. Removing a registration
leaves the file available to local detection in its own project.

In a harness discovery, the **Harness** card suggests registered files by
matching paths, filenames or words shared by a line of code and the conversation.
Check the path and matching line. A suggestion can point to the wrong file,
especially if projects use similar runners. **View** opens the current file
locally. Obo never opens a path solely because it appeared in a conversation.

- **Review changes** attaches the selected suggestion and opens the file
  review. You can inspect the request before sending anything to a model.
- **Browse harnesses** opens the detected files when there is no registered match.
- **Choose harness file** picks a file for this discovery only. Use
  **Manage → Add to library** to reuse it across projects.
- **Manage** lets you switch files, attach another file or detach one.
  **Remove from library** stops future suggestions across projects and
  preserves the file and existing attachments.

### Review a fix inside a discovery

**Suggested Improvements** opens the review for the type of change you confirmed. For
instance, **Review instructions** opens a file picker if you haven’t attached
a file yet. Once you attach a file, expand **Review files** to manage it.
For skill findings, expand **Related skills** to inspect observed instructions.
**Review and install** opens the proposed `SKILL.md` and recommended destination
for a new skill. **Register source** opens the registration controls in Settings
when Obo detects a missing source.

In **Problems encountered**, choose the target using the actions below. You can
start with no registered skills for the four categories that use individual files.

| Discovery | Choose a target | What to verify |
| --- | --- | --- |
| Spec | **Choose spec file** for a requirements document or acceptance criteria | A boundary case now has an unambiguous expected result |
| Instruction | **Choose instruction file** for project or personal guidance such as `AGENTS.md` | A fresh task follows the rule and respects its exceptions |
| Skill | **Review skill** or **Choose skill** for a registered `SKILL.md` | The skill produces the expected result on a new task |
| Harness | **Review changes** on the Harness card or **Choose harness file** | Exercise the changed runner and check existing behavior |
| System prompt | **Choose system prompt file** for prompt text or a template you control | Load the revised prompt and try a representative input |

The native picker attaches an existing file to this discovery and history
folder. It grants access only to that file. **Attach another file** adds
another choice. **Detach** removes the attachment and keeps past reviews. Reattach
the same file before applying or undoing a saved change. Obo cannot access a
provider's hidden prompt. Applying a file edit does not run the harness,
reload a prompt or deploy changes.

Obo uses shared words to highlight conversation excerpts and matching lines
in attached files or observed registered skills. Expand **Surrounding lines**
to check conditions and **Show more** for complete turns. These matches can
miss paraphrases. Current files may differ from what the agent saw. Discovery
and discussion requests exclude local file excerpts.

1. Choose the review action for the discovery. Check the
   exact file path. Other workflows or projects using the file may be affected.
   Skill reviews also show **Project impact** for known installations.
2. Optionally flag contrary evidence under **Counterexamples**.
   Save a local exception, request a diagnosis or allow a proposed edit.
   For individual files, **Send only selected lines** limits the file content
   and the proposed edit to a line range. By default the request includes the
   whole file and complete turns from the examples. To share your saved wording, check
   **Include my saved next step in this review**. Check **Full request
   contents** before **Analyse**. The discussion stays separate.
3. Inspect the diff and verification case. **Accept** records the decision.
   **Apply** writes the file. Test in a fresh session and save the outcome.
   **Undo** is available while the applied file and mode remain unchanged.
4. Reopen a saved review under **Review history** in **Suggested Improvements** or
   **Reviews and verification** in the other folders.
   Reviews started outside the discovery remain available in
   **More → Improvement history**. Only a review linked to the discovery
   can record a verification result for it.

### Find discoveries that still need attention

Open **Discoveries** to see two groups. **Review discoveries** opens
unconfirmed findings when there are no confirmed actions. Conversation
history stays under **More**.

- **Suggested Improvements** shows the problem or reusable workflow and your recommended
  change. Choose **Edit** to revise it locally. Search matches the saved
  text as well as the title and category. Use **⋯** beside the title to
  dismiss a discovery or move it back to **Problems encountered**. Moving it
  back keeps your wording for the next time you confirm it.
- **Problems encountered** holds discoveries whose current state is unknown.
  Past feedback alone cannot show whether a problem persists. Follow
  **Next action**. If you confirm it still happens, choose **Still an issue**,
  enter or edit the next step and choose **Move to Suggested Improvements**.
  This saves your next step locally without editing project files or sending
  it to a model. For missing or outdated assessments, use **Preview
  assessment** to reassess the examples.

### Automatic verification

You can use an installed skill immediately. Verification tracks what happened
after a fix. In **Metrics → Overview**, select **Verification queue** for
applied fixes that still await confirmation or **Resolved** for completed
discoveries. You can also open the queue from **Discoveries → ⋯** to see
the last check time, review a pending push or choose **Check now**.

Obo checks the active project when you open Discoveries and every minute
across tabs while Obo is open. The timer skips open dialogs and checks
already in progress. A failed check shows an error and retries on the next
tick. These local checks run independently of automatic discovery and never
send model requests, fetch from a remote, publish changes or run project code.

Obo compares the reviewed change with files in approved locations. It can
detect matching files installed or edited outside Obo. A changed or missing
fix returns the discovery to **Problems encountered**. Obo also checks applied reviews
without a linked discovery and flags a changed file in the queue.

A complete shared skill can move to **Resolved** automatically when its
reviewed contents match the file and the last synced upstream branch.
That confirms publication. To check behavior, repeat the original task
in a fresh session. Use
**Record a local test** on a skill or save an observation on the applied
review. **Worked** moves a discovery to **Resolved** after a final file check.
**Inconclusive** keeps it in the queue. **Problem recurred** returns it to
**Problems encountered**. Partial merges and reopened fixes need a fresh test.

Open **⋯ → Archived discoveries** to search by title, category, status or
resolution text. This includes resolved and dismissed discoveries and
**Earlier analysis** for results without a qualifying assessment. Choose
**Preview assessment** there to check earlier examples against the five
categories. Reopen a resolved discovery or restore a dismissed pattern to
make it available for reassessment.

A model’s **Potentially resolved** label alone sends a discovery to **Problems encountered**. For saved registration checks, Obo verifies its registration
rules or looks for exactly one available source matching a name in the
cited user text. An ambiguous match cannot confirm a fix. A later
registration can satisfy a pending requirement.

Expand **Fix history** for the file, time, observation and available Git
details. Obo automatically resolves a complete change when the reviewed
file matches the working copy, the local commit and the last synced
upstream branch containing that commit. The history records automatic
resolution separately from a successful behavior test. Browsing discoveries
does not contact the remote. Fetch in Git or check for library updates to
refresh the upstream branch. **Reopen** requests a fresh test and prevents
automatic resolution of the same change. Dismiss unrelated findings to
clear them without recording a successful outcome.

When a scan matches an earlier title, Obo asks the model to separate new
corrections from requests to explain or review the finding. Obo filters
copied titles and common review requests locally. To reopen a saved decision,
the match must cite words from a follow-up written after that decision.
The model can still misinterpret the words. Check **Supporting evidence** in
**Problems encountered** before acting. Any previous next step stays available
there. Older decisions without a recorded time use the upgrade as the cutoff.

Obo also checks relevant changes to the home view, More menu, registration
rules and source availability. An unrelated registration leaves the decision
in place. A change to a relevant setting can prompt another check without
counting as a new correction. These checks cannot verify arbitrary code.

### Check current registration

Open **Settings → Registered skill sources** to see the folders and
repositories Obo can use across projects. If `agent-kit` is listed and
available, Obo can review and edit its eligible skills with your approval.
Use **Deployments** to link a skill to a project. A discovery that requires
a missing source offers **Register source** directly.

Scans, assessments, diagnoses and discussions include the home view and
**More** destinations from the installed interface, Obo’s registration rules,
the number of registered sources and the number whose folders failed validation.
Obo includes up to 16 matching source names and their availability from the
selected excerpts, and up to 16 from questions included in a discussion.
Matching uses exact, case-sensitive words such as `agent-kit`. The registry
check adds no paths, remote URLs or file contents. A name alone cannot identify
a specific checkout. The check does not verify project code or deployments.

Obo checks again before sending. If the examples or registry change, review a
fresh preview. Older advice, including advice saved before this check existed,
stays available under **Earlier assessment** or **Earlier diagnosis**. Reassess
with **Preview assessment** or request a new diagnosis with **⋯ → Diagnose separately…**.
Opening a discovery never spends model credits or dismisses it automatically.

### Discuss a fix

Open a discovery and choose **Discuss fix**.
Ask about alternatives, exceptions or a draft change and a test. The discussion
uses the conversation excerpts even if the discovery has no assessment.
It cannot read the working tree, edit files, or replace the assessment.
Use the discovery’s file or skill review action to propose a change.

Your saved next step stays local by default. Select **Include my saved next
step in this discussion** to share it with the model for this discussion.
You can deselect it before sending another message. Reopening the discussion
starts with sharing off. The model’s original assessment may separately
contain the same wording. Earlier messages are included only when their
context matches, including which saved step you chose to share.

**Preview request** shows the instructions, selected context and draft. Opening
the chat and picking a suggested question stay local. Choose **Send** or press
Enter to send the message with that context to your configured model.
Shift + Enter adds a line. Each message uses one model request. Usage limits
or API charges apply.

When a problem is unconfirmed, the discussion starts with verification
questions and leaves earlier assessments and diagnoses out of the request.
The model can compare past requests with Obo’s navigation and registration
details. Other behavior may require a manual check.
Obo includes an assessment or diagnosis only for a confirmed issue when the
report is current and all its cited examples are included. It sends up to
eight recent question and reply
pairs that fit the request limit and share the same evidence and model settings.
Changing that context can leave earlier messages visible only on this device.
Obo saves successful exchanges in the local project history for this discovery.
**Clear chat** removes the thread after confirmation. **Delete reviews** removes
all discovery chats for the project.

### Check discovery progress

The sidebar shows how many exchanges are pending. After manual
analysis, a brief message reports how many exchanges were analysed and how
many new discoveries appeared. Obo opens the first new discovery, giving
priority to **Suggested Improvements**. An analysis can also update an existing discovery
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

To revisit a missed finding, open **Discoveries → ⋯ → Recheck unmatched
exchanges**. Select the related follow-ups together, choose **Preview
discovery**, then **Analyse** to send them again. This uses your model
allowance. Only exchanges with no saved pattern are eligible. Rechecking
leaves pending work and existing labels intact. Automatic discovery never
resends these exchanges on its own.

If a request fails, Obo stops the queue. Completed results stay saved. Review
the message and preview the remaining selection before retrying. Obo shows
a usage limit when Codex reports one. See the bottom bar for the most recent
subscription reading. Interrupted runs appear after restart. The provider may still count a
request sent before interruption.

Obo saves scan progress, model titles, assessments, citations, next steps, resolutions,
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
   If you start in **Agent Configuration → Skills**, select a registered skill,
   choose **Open in Skills → Find related turns**, select the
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
   Revising clears acceptance. Applying an edit leaves Git staging and commits to you. Avoid editing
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

For every subscription request, Obo replaces the built-in base instructions
of [`codex exec`](https://developers.openai.com/codex/noninteractive/) with
the workflow’s assembled prompt using `model_instructions_file`. Only the
JSON context goes over stdin. This applies to manual and automatic discovery,
benchmarks, assessments, diagnoses, discussions and all reviews. The interactive
Codex tab keeps your usual configuration.

Obo uses the CLI’s default model in an ephemeral, read-only session and
removes the temporary prompt file when the request ends. It skips user
configuration, disables automatic skill instructions, shell commands, web
search, apps, plugins and hooks, and waits up to two minutes. Codex can still
add permissions, tool descriptions and environment details beyond Obo’s
preview. Use a recent CLI with these options (tested with 0.180.0). The
review uses the same citation and approval checks as the API.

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
  terms, paths, instruction metadata, chat messages, model responses and complete
  reviewed or manually edited files, even for a line-range edit. It is unencrypted.
  Settings can delete the active project's reviews and undo copies without
  changing any working files. Backups outside the app are unaffected.
- Reviews support regular UTF-8 files up to 2 MB. Editing existing skills
  requires registration and a YAML name and description. Skill edits are confined to the body.
  Individual attachments must be files you own without symbolic or hard
  links or special mode bits. Git metadata, Obo state and the active history
  folder are excluded. Mixed line endings require manual resolution. Writes preserve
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
NO_AT_BRIDGE=1 WEBKIT_DISABLE_COMPOSITING_MODE=1 dbus-run-session -- xvfb-run -a .venv/bin/python -m tests.dev_smoke
```

The last two commands require D-Bus, Xvfb and xauth. The browser test connects the
packaged interface to the real Python actions with a synthetic chooser and
deterministic model. The native smoke test selects the project and history folders in GTK,
loads the synthetic session, checks that navigation is blocked and verifies
the interactive terminal with a local stand-in for Codex. The development
check edits a temporary checkout and sends terminal input after CSS,
React and Python changes to verify that the same session survived. No personal
transcripts or model credentials are required.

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
disposable Git checkout of the [release skill](tests/fixtures/skills/release/SKILL.md).
Keep a native session running. Search for `spdx-json`, select the command
and a standing CycloneDX correction, then explicitly approve one real
request. Check that only the format changes. Accept, restart, apply and undo.
Review and apply again before asking a fresh session for an SBOM without
naming a format. Inspect the artifact and the separate vulnerability scan,
link the later turn and record the outcome. Close Obo and confirm that
the original Codex session continues.
