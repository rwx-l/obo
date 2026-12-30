# Obo user manual

Work in **Codex**. Open **Evolution** when you keep correcting the same
mistake or see a dot beside the tab. You can switch back to your terminal
without losing the session.

**Try the built-in tutorials.** Select **?** beside Settings or choose
**Start tutorial** during setup. You can switch lessons at the top.

- **Getting started** walks through choosing conversations, reviewing
  a proposed instruction and testing the result.
- **Using Evolution** opens first when you select **?** in Evolution.
  Practice setting priorities, rating a request and interpreting results.

Both lessons use fictional data and work without a model connection.
Practice decisions stay in the tutorial. Use **Back** to retry a step or
**Esc** to return to your work. Switching lessons or reopening the tutorial
starts the lesson from the beginning.

| I want to… | Where to go |
| --- | --- |
| [Run the latest version](#launch-obo) | A terminal in the Obo checkout |
| [Choose a project](#set-up-a-project) | Settings |
| [Find a conversation](#find-a-conversation) | Evolution → Direction → Find evidence |
| [Look for recurring problems](#run-your-first-scan) | Evolution → Direction → Needs attention |
| [Change an instruction](#review-a-finding) | Evolution → Direction → open a finding |
| [Test a fix](#test-the-change) | Evolution → Direction → Awaiting verification |
| [Undo a change](#undo-a-change) | Evolution → History |
| [Set priorities and read results](#use-evolution-over-time) | Evolution → Edit priorities or Progress |

## Launch Obo

If this is your first installation, follow [Install on Linux](../README.md#install-on-linux).
Otherwise, close any running Obo window and choose one way to start.

**To try the latest changes**, run this from the Obo checkout.

```sh
npm run dev
```

This builds the interface, opens Obo with your usual data and reloads
changes as you edit the source. Keep the launching terminal open.

**For everyday use**, launch the installed copy with `.venv/bin/obo`.
After a source update, run these commands once to update and open that copy.

```sh
npm run build
.venv/bin/python -m pip install .
.venv/bin/obo
```

The build prepares the interface. The install step puts it into the copy
that the executable runs.

## Set up a project

1. Open **Settings**. On first launch it opens automatically. Check
   **Project** carefully. If you launched from the Obo checkout, Obo may
   have selected itself. Choose the folder where you want Codex to work.
2. Check **Codex history**, usually `~/.codex/sessions`. If you work in
   several checkouts of the same repository, add them under **Additional
   Git worktrees**.
3. Set **Model connection** to **Off · local only** to explore saved
   conversations first. You can still use the interactive Codex terminal,
   which has its own sign-in and model connection.
4. Choose **Save and index**. Obo reads the history locally. Check the
   project name at the top of the window before entering a task.

In **Codex**, enter a request as you normally would. Use **Ctrl+Shift+C**
to copy selected text and **Ctrl+Shift+V** to paste. Switching projects
keeps a separate terminal for each folder. To start a fresh session, exit
the CLI and choose **Start Codex again**.

## Find a conversation

In **Evolution → Direction**, choose **Find evidence**. Search for a phrase
you remember, open a result and read the surrounding messages. **Skill
context** shows which instructions Obo could identify for that turn.

You can stop here if you just need to recall what happened. **Discovery**
is the optional analysis that looks across exchanges for recurring problems.
Its results appear as findings in Evolution.

## Run your first scan

Suppose you twice had to remind Codex to use `pnpm` in a particular
repository. You want to know whether the project's instructions need work.

1. In **Settings → Model connection**, choose **Codex subscription** or
   configure a **Chat Completions API**. For a first scan, keep
   **Automatic discovery** on **Manual**. Choose **Save and index**.
2. Choose **Refresh** in the top bar to pick up recent conversations.
   Open **Evolution → Direction → Needs attention** and choose the button
   showing the number of pending exchanges.
3. **All pending exchanges are selected by default, across every page.**
   Choose **Clear selection** and select just the two relevant exchanges.
   Each exchange pairs a request and reply with your follow-up.
4. Choose **Preview discovery**. Check the excerpts, earlier pattern titles,
   any included files and the number of requests. Go back if you see
   something you want to keep private.
5. Choose **Analyse** to send the selection to the configured model.
   Subscription limits or API charges can apply. Look under **Needs
   attention** for findings and **History → Analysis history** for the run.

Most findings need evidence from two separate conversations. A scan can
finish with no finding. **Check now** refreshes Obo's local assessment of
Discovery. Use the pending exchanges button to start a manual scan.

## Review a finding

1. Open **Investigate** and read the examples. For the `pnpm` example,
   check the current `AGENTS.md` and the repository's lockfile. Use
   **Settings → Agent files** to inspect the instructions.
2. Decide whether the gap still exists. If the rule already covers this
   case, check whether Codex saw it. **Discuss fix** can help you explore
   possible causes. Use **Dismiss pattern** if no change is needed.
3. If the rule is missing, choose **Still an issue**, enter a concrete
   next step and choose **Confirm improvement**. For example, “Use pnpm
   for dependency installs in this repository. Leave other projects alone.”
4. Under **Review change**, choose **Review instructions** and select the
   project's `AGENTS.md` if prompted. Check the exact path. A personal
   instruction file could affect several projects.
5. Choose **Allow a proposed edit to this file**. If you're still unsure,
   choose the diagnosis-only option. To send your wording to the model,
   check **Include my saved next step in this review**.
6. A file review can include the whole file and complete conversation
   turns. Use **Send only selected lines** to limit the file excerpt.
   Choose **Preview request** and inspect **Full request contents** before
   choosing **Analyse**.
7. If Obo proposes an edit, read the changes and suggested test. **Accept** records
   your decision. **Apply** writes the file. Stop before applying if the
   proposal changes unrelated rules.

## Test the change

Start a fresh Codex session in the same project. Ask “Which command would
you use to install this project's dependencies?” Leave the expected answer
out of the question. Check that Codex picks `pnpm install` for the right
reason. This tests command selection without installing anything.

Open **Evolution → Direction → Awaiting verification** and choose
**Verify fix**. Select an outcome, enter what you observed and choose
**Save outcome**.

| Result | When to use it |
| --- | --- |
| Worked | The new session followed the rule. Obo checks the file before resolving the finding. |
| Problem recurred | The same mistake happened again. The finding returns to Investigate. |
| Inconclusive | The task didn't exercise the rule. The change stays in the queue. |

Obo checks whether the file still contains the change. You test whether
the agent behaves differently.

## Undo a change

Open **Evolution → History**, search for the file or review name and open
the applied review. Check the path and choose **Undo**. If the file was
detached, reattach it first. Undo requires the applied contents and file
mode to be unchanged. If either changed, compare the saved review with
the current file and preserve any later edits.

**Undo covers changes applied through Obo's review.** For edits made
directly in the Codex terminal, use your project's version history.
**Reopen** returns a finding to review while leaving the file in place.

## Use Evolution over time

**When the dot appears**, open **Direction**. Review the weekly briefing,
then check **Needs attention** and **Awaiting verification**. If both
are clear, you can return to Codex.

**When Discovery keeps getting something wrong**, use the same view to
investigate. Suppose you keep narrowing its suggestions from “all projects”
to “this repository only.”

1. In **Current objectives**, look for **Reduce repeated manual corrections**.
   Read the evidence and success criteria. If no objectives appear,
   **Check now** reviews local evidence without calling a model.
2. Open **Review requests** on the objective or go to **History → Evidence →
   Live requests**. If Discovery proposed a global rule for a project-only
   requirement, rate that request **Missed goal**. Leave it **Unknown** if
   you lack evidence. Compare other corrections for the same mistake.
3. If repeated corrections are your biggest concern, open **Edit priorities**.
   Move **Reduce human intervention** up and choose **Save priorities**.
   Keep at least one goal active. This changes which objectives Obo pursues
   first. Model access, budgets and rollout permissions stay the same.
4. In **Progress → Live outcomes**, compare similar weeks. **Goals met / rated**
   counts your judgments about requests. **Fixes worked / checked** counts
   conclusive tests of applied fixes. Look for fewer corrections without
   more recurrences. A dash means there is no usable sample.

Use **Experiments** in Direction or Progress when you want to compare
Discovery settings. You can leave experiments on **Local checks only**
while reviewing real results. See [Follow Discovery in Evolution](../README.md#follow-discovery-in-evolution)
for details about how Obo selects objectives.

If you want reminders, set **Settings → Automatic discovery** to **Notify**.
**Automatic** allows Obo to send existing and future pending exchanges
without another preview. Keep **Manual** if you want to choose every batch.
See [scheduling and limits](../README.md#schedule-discovery) before enabling automation.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The old interface opens | Close the installed window and follow [Launch Obo](#launch-obo). Reinstall after building if you use the executable. |
| Codex fails to open | Check that `codex` runs in the terminal you launch Obo from. You can still open Evolution. |
| A conversation is missing | Check the project, worktrees and history folder. Choose **Refresh**, then open the turn count at the bottom of Evolution for the import report. |
| There is no scan button | Check the model connection and whether you have a follow-up after a Codex reply. In Automatic mode, expand **Analysis** for pending exchanges. |
| A saved skill has no effect | Obo saves skills to its local Library. Check which copy the agent loads before testing. See [Manage local skills](../README.md#manage-local-skills). |
