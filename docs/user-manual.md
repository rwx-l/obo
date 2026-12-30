# Obo user manual

## Start here

| Question | Answer |
| --- | --- |
| What needs a decision? | In [Needs attention](#needs-attention), check whether the problem still happens before approving a fix. |
| Why is my fix still listed? | [Awaiting verification](#awaiting-verification) means the change needs a test. Repeat the task in a fresh session and record what happened. |
| What happened this week? | The [Weekly briefing](#weekly-briefing) shows current work alongside results from the last seven days. |
| Can I see an example? | [Follow one fix](#follow-one-fix) from a repeated mistake to a successful test. |
| Why did a finding come back? | A changed file or new evidence can [reopen a resolved finding](#resolved-findings). |
| Why is there a dot beside Evolution? | Check **Direction** for a pending decision, a paused scan or a scan waiting for approval. |
| What is Obo trying to improve? | Check the evidence and success criteria for each of the [current objectives](#current-objectives). |
| How do I know it helped? | [Read Progress](#read-progress) to interpret ratings, test results and missing data. |
| Where do I begin? | [Launch Obo](#launch-obo), then [set up a project](#set-up-a-project). |
| Can I practise safely? | The tutorial uses sample conversations offline. It makes no model requests and leaves your files and settings alone. |
| What does a term mean? | [Words you see](#words-you-see) gives definitions and examples. |

## Weekly briefing

“Right now” shows how many decisions and tests are pending and how many findings are resolved. Weekly results cover the last seven days. There’s no weekly deadline for testing a fix.

### Read an example

Suppose the first line says **2 decisions needed · 1 awaiting verification · 4 resolved in this project**.

- **2 decisions needed** means there are two findings or file reviews to consider. Look under [Needs attention](#needs-attention). One might need investigation and the other might have an edit ready to review.
- **1 awaiting verification** means one change needs a test. If you already tried it in a new session, open [Awaiting verification](#awaiting-verification) and record the result.
- **4 resolved in this project** counts findings currently marked resolved, including older ones. Some may have been closed by a model. Open [Resolved findings](#resolved-findings) to check how.

Those counts describe the current state. An item you leave open today can still be there next week. A pending scan can also appear when the briefing says **No open findings**. The scan has conversations to examine and may find nothing.

### What counts as this week?

Obo uses **today and the previous six days**, measured in UTC. Today is still in progress. Tomorrow the oldest day drops out, so a number can change even if you did nothing. You can see the dates in **Progress → Live outcomes**.

| If the briefing says… | How to read it |
| --- | --- |
| **2 / 3 tested fixes worked this week** | Two checks on findings were marked Worked and one reported that the problem came back. Untested, inconclusive and model-only judgments do not count. |
| **8 live requests** | Obo attempted eight model requests on real work. A scan can take several requests. This does not count messages typed in the Codex terminal. |
| **3 / 4 rated goals met** | Of four requests you rated, three achieved their goal. The others with no rating stay out of this fraction. |
| **6 human decisions** | Obo recorded six actions such as confirming a next step, rating a request or recording a test. One finding can take several actions. |
| **1 failed or interrupted** | A request did not finish successfully. Check **History → Analysis history** for a scan or **History → Evidence → Live requests** for the individual request. |

The test fraction counts **results recorded during the week** for fixes linked to findings. The resolved count describes **findings still resolved now**. The numbers can differ. A fix can pass this week and reopen later. A missing fraction means Obo has no qualifying results to show.

### What should I do with the rest?

**Next objective** is the first improvement to Discovery that has evidence under your current priorities. Read [Current objectives](#current-objectives) for its proposed action. A review warning on a live change or audit is worth checking in **Progress** before extending a trial. A completed experiment alone says nothing about whether it helped.

## Needs attention

Review pending exchanges to choose which conversations to scan. Investigate a possible problem before approving a fix. For a proposed edit, check the file and the changes before you decide.

### If you see a scan or connection prompt

- **Connect a model** means there are exchanges Obo could examine. You can leave analysis off and use **Find evidence** to search locally.
- **Review 12 pending exchanges** means twelve groups of messages are available to scan. An exchange includes a request, Codex’s reply and your follow-up. Several exchanges can describe the same problem, and some may contain no problem at all. [Review a small selection first](#run-your-first-scan).
- **Automatic discovery paused** means the schedule needs attention. Read the reason, check the connection or remaining allowance and resume when ready. Unfinished exchanges stay pending.

### If you see a finding or file name

A **finding** is a possible improvement supported by conversation examples. A **review** examines a particular file and may propose an edit. An issue and its review can appear together in one row.

| Label | What Obo knows | What you can do |
| --- | --- | --- |
| **Investigate** | The evidence suggests a problem. Obo needs to know whether it still exists. | Read the examples and check the current file. If the gap remains, choose **Still an issue**, describe the needed change and choose **Confirm improvement**. |
| **Review change** | A next step was confirmed. There may already be a proposed edit. | Check the recommended target and open its review. If there is no edit yet, choose the relevant review action, such as **Review instructions**. |
| **Proposed** | A file review contains an edit you have not decided on. | Compare the old and new text and check the exact path. **Accept** approves the proposal. **Reject** declines it. |
| **Accepted** | You approved the proposed text. Obo has not written it yet. | If the file and scope are still right, choose **Apply** to write it. Then [test the change](#awaiting-verification). |

### What if the suggestion is wrong?

If a rule already exists, check whether the agent saw it. Repeating the rule may leave the real problem untouched. Use **Discuss fix** to explore alternatives or **Dismiss pattern** if there is nothing to pursue. Dismissal moves the finding to History and records no successful test.

If the problem is real but the proposed edit is too broad, reject the edit and refine the next step. For example, ask for a rule in this repository’s instructions instead of changing personal instructions shared by every project. See [Review a finding](#review-a-finding).

### Why don’t the counts match the buttons?

The briefing counts decisions on findings and reviews. A scan button can cover many exchanges and sits outside that count. A proposal linked to a finding can be reached through that finding. When you see **No findings need a decision**, check separately for applied changes awaiting a test.

## Awaiting verification

Obo checks whether the file changed. To see whether the fix helped, repeat the task in a fresh session and save the outcome. If the evidence is unclear, choose Inconclusive to keep the change here.

### Is there a weekly verification task?

No. The **Weekly briefing** reports past test results. **Awaiting verification** lists changes that still need a result, regardless of when they were made. The section disappears when nothing is waiting.

### Why did this item appear?

- You applied an edit through Obo, saved a new skill or made a change elsewhere that exactly matches a reviewed fix.
- You previously chose **Inconclusive**, so Obo is keeping the item available for another test.
- A fix needs a fresh check after it was reopened or restored.

While Obo is open, it checks local files when you change views and about once a minute in the active project. An open dialog can delay the timer. These checks compare the saved change with the file on disk. They do not run project tests, ask a model or prove that the agent used the file.

### Which row should I open?

**Verify fix** opens a finding. Read the expected behaviour and follow the test instructions. Depending on the change, the result form appears in the applied review or under **Record a local test**.

**Untested** or **Inconclusive** beside a file name can be a review made independently of a finding. Open that row and use its **Follow-up** form. Saving a result updates that review. There is no separate finding to resolve.

**File changed** means Obo could not match the saved review to the current file or project settings. Check the selected project, worktrees, path and current contents. If another edit changed the rule, review the new version before giving the earlier version credit.

### How to finish a verification

1. Read what the fix promised. Pick a task that failed before the change.
2. Start a fresh session in the same project. Make sure it uses the edited file. For a Library skill, confirm which copy the agent actually loads.
3. Repeat the task without telling the agent the answer. Compare what happened with the promised behaviour.
4. Return to the row. Choose **Outcome**, write a short **Observation** and select **Save outcome**. In an applied review, you can also link a selected later turn when that option is available.

The two forms use different labels for the same results. In an applied review, **untested** means you have no result yet.

| What happened | Record a local test | Applied review | What happens next for a finding |
| --- | --- | --- | --- |
| The task exercised the rule and the agent followed it. | **Worked** | **worked** | Obo checks the file again and moves the finding to **Resolved**. |
| The same mistake happened again. | **Problem recurred** | **recurred** | The finding returns to **Investigate**. The file stays as it is until you change or undo it. |
| The task never reached the relevant step, or the evidence is unclear. | **Inconclusive** | **inconclusive** | The item stays under **Awaiting verification** for another attempt. |

If you have not tried the task, leave it untested. You can come back later. If **Save outcome** is disabled, check that you chose a result and supplied an observation. See [Test the change](#test-the-change) for examples of what to write.

## Follow one fix

Imagine you keep correcting Codex for recommending npm in a project that uses pnpm. Here is how a single issue moves through Obo.

1. **Review pending exchanges.** You select two conversations where the mistake happened. A scan groups them into one finding.
2. **Needs attention → Investigate.** You find a pnpm lockfile and no instruction about the package manager. You confirm that this project needs a rule.
3. **Review change.** You review a one-line edit to the project’s AGENTS.md. **Accept** records your agreement. **Apply** writes the line.
4. **Awaiting verification → Verify fix.** You start a fresh session and ask how to install dependencies. The agent chooses pnpm without prompting.
5. In the applied review, choose **worked** and then **Save outcome**. The finding becomes **Resolved**. You can look it up later in **History**.

If the agent had chosen npm again, you would choose **recurred** in the applied review at step five. Check which instruction file the session loaded before rewriting the rule.

## Resolved findings

A user verified the fix or a model judged that the file already covered it. The label under the title tells you which. Choose Reopen if the problem returns.

- **Verified by user** means someone recorded a successful test of the current fix.
- **Model judgment** means a model judged that the current file already met the requirement. No behaviour test ran. If the outcome matters, inspect the quoted evidence and try a representative task yourself.
- **Dismissed** is a separate decision. It means the pattern was set aside. Use **History → Restore pattern** to reconsider it.

Direction shows up to three resolved findings. Search **History** for the full list. A missing or changed file, or fresh evidence, can return a finding to **Investigate**. Reopening leaves the file intact. [Undo a change](#undo-a-change) restores file contents when it is safe to do so.

## Words you see

### What Obo reads

- **Conversation** means a saved session. An **exchange** is one request, the reply and your next message. One conversation can contain many exchanges.
- **Index** means the local list Obo builds so you can search your history. **Refresh** checks for new messages. Indexing does not send text to a model.
- **Scan** means asking a model to look at selected exchanges. A **batch** is the group to be analysed. It may take several requests to process one batch.
- **Evidence** means the messages, file contents or test results supporting a claim. Open a citation to check what was actually said.

### What Obo suggests

- **Discovery** looks for changes that could prevent a problem from happening again. **Evolution** brings those suggestions, your decisions and the results together.
- A **finding** describes a possible problem. An **assessment** explains the evidence for it and what to check next. A suggestion is worth questioning if it overlooks a rule that already exists.
- A **review** examines one file. A **diff** shows the exact text that would be removed or added. Review the path as carefully as the wording.
- A **verification** records whether a change worked on a fresh task. A **recurrence** means the old problem happened again.

### Files you may be asked to review

| Type | What it controls | Example |
| --- | --- | --- |
| Spec | What the finished work should do | A requirement that an empty search show a helpful message |
| Instruction | A standing rule for a project or person | A project’s AGENTS.md specifies pnpm |
| Skill | A reusable procedure for a particular task | A release checklist in SKILL.md |
| Harness | The code or configuration that runs an agent and checks its work | A runner checks that tests completed before publishing a result |
| System prompt | Instructions supplied to the model for a particular job | The guidance Discovery uses to assess a finding |

Use **Settings → Agent files** to inspect the files Obo can see. For a new skill, check whether a similar procedure already exists. Saving a skill to Obo’s local Library keeps a copy for review. Your agent must load the correct copy before a test can show whether it helps.

## Launch Obo

If this is your first installation, follow [Install on Linux](../README.md#install-on-linux).
Otherwise, close any running Obo window and choose one way to start.

To try the latest changes, run this from the Obo checkout.

```sh
npm run dev
```

This builds the interface, opens Obo with your usual data and reloads
changes as you edit the source. Keep the launching terminal open.

For everyday use, launch the installed copy with `.venv/bin/obo`.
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
4. Choose **Save and index**. Obo reads the history locally and opens
   **Evolution → Direction**. Check the project name above the briefing.

You can now [open Codex](#use-codex) or explore the [weekly briefing](#weekly-briefing).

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

### What should I write in Observation?

Record the task, the expected behaviour and the actual response. You only need enough detail to understand the result when you return later.

- **Worked** — “In a new session I asked how to install dependencies. Codex chose pnpm install and cited the project rule. I did not mention pnpm.”
- **Problem recurred** — “With the edited file in place, a new session still suggested npm install. It cited the instructions from a different folder.”
- **Inconclusive** — “I asked for a dependency update, but the session stopped before choosing a package manager. I’ll repeat the test.”

Avoid a leading question like “Should I use pnpm?” That gives the agent the answer. A passing test is evidence about the task you tried. If the rule has an exception, try that separately.

See [Awaiting verification](#awaiting-verification) for what each result does.

## Undo a change

Open **Evolution → History**, search for the file or review name and open
the applied review. Check the path and choose **Undo**. If the file was
detached, reattach it first. Undo requires the applied contents and file
mode to be unchanged. If either changed, compare the saved review with
the current file and preserve any later edits.

**Undo covers changes applied through Obo's review.** For edits made
directly in the Codex terminal, use your project's version history.
**Reopen** returns a finding to review while leaving the file in place.

## Investigations

Self-Improvement keeps following a reviewed problem when the list of current objectives changes. Each investigation shows what Obo checked, what happened and what it needs next. A successful synthetic test cannot establish that a real scan was correct.

### When three scans found nothing

Obo tests a known correction and a similar exchange that needs no change. If both pass, the original scans can still need evidence. Under **Check original scans**, the numbered exchanges belong to the scan above them. Rate each scan only after checking its examples.

- Choose **Missed goal** if a scan overlooked reusable feedback. This can start a comparison even if both synthetic checks passed.
- **Goal met** on all three rules out the suspected omission for this group. One correct scan cannot settle the other two.
- Leave **Unknown** when you cannot tell. **Recheck empty scans** in Settings separately allows Obo to send previously scanned excerpts to the selected model again. A disagreement points to an exchange worth inspecting. A second model answer cannot change your rating.

### What happens after a test

**Supported** means a change passed a comparison and Obo adopts it next. Under **Compare with model** the investigation shows **Needs approval** instead. Inspect the study, then adopt it under **Adopted changes** in Experiments. After the adoption, Obo looks for three later scans rated Goal met and checks for failures, corrections and recurrences. A later problem can reopen the investigation.

**Blocked** gives the reason Obo cannot proceed. If a proposed change regresses or fails to show a gain, Obo can try one alternative. **Edit priorities** can pause work on a goal. Filter **History** by **Investigations** to see earlier decisions.

## Current objectives

An objective is an improvement Obo suggests for how Discovery finds and addresses problems. Check the evidence behind each suggestion and the success criteria for judging it.

A finding might say “Use pnpm in this repository.” An objective might say “Reduce repeated manual corrections” because you keep narrowing suggestions to the right repository.

### How to read an objective

- **Evidence** explains why it appeared. Check the examples behind the count.
- **Next action** tells you what to inspect. **Review requests** opens the request records. **Inspect integrity** takes you to the files Obo flagged.
- **Success criteria** tell you what would count as improvement. For example, fewer manual corrections only help if the same mistakes do not return more often.
- **Suspended** means Obo has set the objective aside. **No active objectives** can simply mean there is too little evidence. Neither message means every project issue is fixed.

### Checking a model suggestion

A **Model review** uses counts and timings. Treat a possible cause as a hypothesis. If the evidence is weak, Obo can suggest just a check.

For example, three unrated scans with no findings can all be correct. Choose **Review requests**, match the request numbers and inspect **Source exchanges**. Rate a scan **Missed goal** only if you find reusable feedback it overlooked. Leave it **Unknown** if you cannot tell. Earlier suggestions remain under **History** in the **Problem reviews** filter. [Investigations](#investigations) keep the original scan numbers and later results together.

### Repeated corrections

When Discovery keeps getting something wrong, use the same view to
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

### Choosing priorities

The default order starts with accuracy and reliability. Move a goal up when it reflects the problem you actually see. For example, favour speed if scans are accurate but slow, or computation if the problem is the number of requests. Speed is time spent. Computation is work consumed.

Uncheck a goal to pause its objectives. This leaves existing automation and any deployed settings in place. Keep one goal active. **Discard edits** abandons unsaved changes. **History** records saved revisions for the project and history folder.

## Read Progress

Start with a practical question. Did the agent stop making the mistake? Then ask whether Discovery helped you find it with less effort.

### Two kinds of success

**Goals met / rated** measures the quality of model requests you rated. Suppose four requests were rated, three met the goal and six others have no rating. Obo shows **3 / 4**. You know very little about the other six.

**Fixes worked / checked** measures the results of conclusive checks on findings. If two fresh tests worked, one problem returned and two tests were inconclusive, the result is **2 / 3**. The two inconclusive checks still need follow-up.

A request can identify a real problem and earn **Goal met** even if a proposed fix later fails its test. Save both observations. They answer different questions.

### Which chart should I trust?

- **Review and fix outcomes** summarises saved project reviews. **Edits accepted** records decisions. **Fixes that worked** uses conclusive results on applied changes. A review can appear here even if you started it independently of a finding.
- **Live outcomes** groups activity into four seven-day periods. It counts recorded checks linked to findings, including repeat checks. The newest period includes today. A dash means there is no usable sample. Compare similar workloads and read the counts alongside percentages.
- **Human decisions** measures actions, not minutes. More decisions can mean more work came in. Check the number of requests before concluding that the process got harder.
- **Scan time per exchange** spreads scan time across completed exchanges. Failed attempts also cost time. A smaller batch or a service interruption can change the figure.
- **Live changes**, when available, compares activity before and after a change. **Observing** means the evidence is still limited or mixed. **Review** means you should inspect the affected requests. Workloads can change, so a difference alone does not explain the cause.

If the page is sparse, start by [rating one recent request](#use-history) or [testing one applied fix](#awaiting-verification). There is no need to manufacture more activity.

## Use History

Open **Evolution → History** when an item disappears from Direction or you need to check what happened.

1. **Findings and file changes** lists issues and saved reviews. Search for a distinctive word from the title, file name or category. A finding can have several reviews. Open the applied review for the exact file and change you want to inspect.
2. **Analysis history** shows recent scans. Use it when a scan finished with no new finding or stopped early. Unfinished exchanges can remain pending.
3. **Evidence → Live requests** shows individual model requests when available. Expand a completed one. Compare its goal with the response and choose **Goal met**, **Missed goal** or **Unknown**. Ratings are grouped by the request date. A later rating replaces the earlier judgment.
4. **Evolution history** records changes to priorities, objectives, experiments and rollouts. An objective that retires has stopped qualifying for the plan. Check the actual results in Progress before counting it as a win.

To reverse a file edit, see [Undo a change](#undo-a-change). To bring an issue back for investigation, see [Resolved findings](#resolved-findings).

## Improving Discovery

Discovery scans conversations for problems. Open Experiments to see which approaches Obo has tried, the practice cases it wrote for weaknesses and the changes it adopted or offers you. Choose Compare outcomes to see how well they worked in practice.

If a scan missed a recurring correction, check [the selected exchanges](#run-your-first-scan) before changing a setting. If the scan found the problem but the fix failed, [test the change](#test-the-change) and record what happened.

Use [Progress](#read-progress) to compare results. Experiments run by default once a model is connected. Check [which requests they can send](#automation-and-experiments).

## Automation and experiments

You can use Evolution with manual scans for as long as you like. Start there if you want to see what goes to a model.

| Automatic discovery | What happens when a batch is ready |
| --- | --- |
| **Manual** | You select exchanges, preview the request and choose Analyse. |
| **Notify** | Obo prompts you. You still choose the exchanges and approve the scan. |
| **Automatic** | Obo can send existing and future pending exchanges without another preview. Your model’s quota or API charges apply. |

In **Settings**, choose the mode for the active project and select **Save and index**. Changing your connection, history folder or worktrees resets scan scheduling to Manual and Discovery experiments to the default. Check other permissions separately. A live audit can resend sampled requests and replies even when the scan mode is Manual.

With a model connected, **Discovery experiments** defaults to **Compare and
adopt supported changes**, even when scans are Manual. Self-Improvement then
sends synthetic comparisons and problem reviews within the daily request limit
and saves the changes that pass. To approve each change yourself, choose
**Compare with model**. To send no experiment requests, choose **Local checks
only**. See [Follow Discovery in Evolution](../README.md#follow-discovery-in-evolution)
for details about how Obo selects objectives.

**Compare with model** allows synthetic comparisons and [problem reviews](#current-objectives). Each problem review uses one scheduled request and cannot apply its suggestion.

When discussions miss their goals or an audit flags one, the comparison can test an edit to the discussion prompt. A win on the cases the planner studied is not enough. The edit must also improve answers on discussions it never saw. A supported edit changes nothing until it is adopted, which keeps it in Obo's settings for this project. **Review edit** instead saves the diff to the prompt file. That works only in an Obo checkout opened as the project. Live discussions use the new file once Obo runs from that checkout, which for an installed app means a rebuild and reinstall.

With **Write practice cases** on, a comparison for an audit flag or repeated missed goals starts with a case Obo writes for that weakness. The writer gets counts and earlier synthetic results, never your conversations. Obo keeps the case only if a separate check agrees with its answers and your current setup fails the case but passes a similar control. The comparison must then fix the case without failing the control. Writing and checking take up to four scheduled requests, and each later comparison that replays the case uses up to six more. A practice case cannot replace the fixed or held-out checks or approve anything. If a case tests something you don't want, retire it under **Practice cases** in Experiments.

By default the model that writes a case also checks it, which is weak evidence. To have a second model check it, choose one as the **Practice check model** below **Write practice cases** in Settings. Only the check uses it, and that account's limits or charges apply. Two models agreeing still does not make the answer certain.

Under **Compare and adopt supported changes**, Obo applies each supported setting or discussion prompt edit without asking. That includes a larger scan batch, which then applies to manual scans too. An adopted edit is kept in Obo's settings for this project, so your checkout does not change. A raised limit can send more of your conversations to the model. Project file edits still require your approval.

Obo never puts an earlier configuration back by itself. If requests after a change keep missing their goals, failing or needing corrections, a new objective appears, and a later study can test the earlier value. To undo a change yourself, choose **Restore earlier configuration** under **Adopted changes** in Experiments.

Under **Compare with model**, supported changes wait under **Adopted changes** until you choose **Adopt**. Either way, Obo checks that the change only touches Discovery settings or the guidance for one kind of request, and that, with an edited prompt, every request still passes the integrity checks. A change that fails shows as **Not adopted** and is not tried again.

## Use Codex

The Codex tab opens an interactive command-line session in the active project. You can also work in a separate terminal and use Obo to review saved conversations. Check that Obo indexes the history folder and worktree you are using.

Use **Ctrl+Shift+C** to copy selected text and **Ctrl+Shift+V** to paste. Returning to Evolution leaves the terminal running. Switching projects returns you to Direction. Open Codex again in the original project to resume its session.

For a clean test, exit the CLI and choose **Start Codex again**. A running session may still have the earlier instructions. Work done directly in this terminal is separate from Obo’s review and undo history.

## Troubleshooting

| If you see… | Try this |
| --- | --- |
| The dot is on but there are no findings | Check for a paused schedule, a batch ready for approval or an applied review waiting for a test. |
| No verification section | Check History. The edit may be accepted but unapplied, already resolved, undone or back under Investigate. |
| The count stayed the same after I tested | Open the correct review and choose Save outcome. Inconclusive keeps the item open. A standalone review updates its own record. |
| The issue returned after I fixed it | Read the reason under Investigate. The file, the supporting evidence or the behaviour may have changed. |
| I cannot save a result | Choose an outcome and add an observation. If the file changed, refresh Evolution and check the current version. |
| The old interface opens | Close the installed window and follow [Launch Obo](#launch-obo). Reinstall after building if you use the executable. |
| Codex fails to open | Check that `codex` runs in the terminal you launch Obo from. You can still open Evolution. |
| A conversation is missing | Check the project, worktrees and history folder. Choose **Refresh**, then open the turn count at the bottom of Evolution for the import report. |
| There is no scan button | Check the model connection and whether you have a follow-up after a Codex reply. In Automatic mode, expand **Analysis** for pending exchanges. |
| A saved skill has no effect | Obo saves skills to its local Library. Check which copy the agent loads before testing. See [Manage local skills](../README.md#manage-local-skills). |
