# Obo

**[Obo user manual](docs/user-manual.md)** · [Weekly briefing](docs/user-manual.md#weekly-briefing) · [Needs attention](docs/user-manual.md#needs-attention) · [Awaiting verification](docs/user-manual.md#awaiting-verification)

Obo opens **Evolution → Direction**. Read the weekly briefing to see which
fixes worked, what needs your attention and what Obo plans to improve next.
**Docs** includes the offline manual and a tutorial with sample data.

The optional **Codex** tab opens a terminal in the active project.
Switching back to Evolution preserves the session. The project selector
and **Settings** are available from either tab.

The [product and engineering specification](docs/obo-specification.md) traces
a correction through the interface, architecture, approval checks and tests.
It also records earlier designs and the results of Discovery experiments.

### Review improvements in Evolution

- **Direction** brings project findings and Obo's own Discovery objectives
  together. Open a finding under **Needs attention** to inspect evidence,
  discuss a fix, or review a proposed edit. **Awaiting verification** lists
  applied changes that need a fresh test. A dot on the Evolution tab flags
  work to review.
- **Progress** shows fix outcomes, recurring issues, human decisions,
  request failures, time per exchange and experiment usage. Goal rates use
  rated requests. Only conclusive fix checks count toward fix success.
  A model judgment stays separate from a user verification.
- **History** lets you search findings and file changes, reopen a finding,
  inspect a saved review or undo an applied change. Expand **Analysis history**
  for recent scans. The Evolution journal tracks priorities, objectives,
  experiments and rollouts.

Select **Edit priorities** to change the order of Discovery goals. Open a
study from an objective or choose **Experiments** in Direction or Progress
to inspect trials, run a benchmark or restore a delegated scan limit.
Model requests, automation and rollout permissions remain separate.

Under **History → Evidence → Live requests**, expand a request to inspect
settings, model, input fingerprint, component versions and linked findings.
Scan requests also link to source exchanges. Use **Did this request meet
its goal?** to record the result. Decisions link to the latest completed
operation for a finding. A link alone cannot establish causation.

Open a citation for surrounding messages. For manual reviews, choose
**Direction → Find evidence**. Use **Settings → Agent files** to inspect
instructions, register harnesses or check integrity. Settings includes
guides to indexing, scheduling, Discovery and agent engineering.

### Continuous improvement

Obo looks for improvements to Discovery by default. It checks the active
project at startup, on project switches, when you open **Evolution** and
every five minutes while Obo is open. A dialog defers the periodic check. This works offline and with manual conversation scans.

**Evolution** shows the last check time. Open **Experiments → Harness checks → Suggested
improvements** when it appears to see the evidence and the next step.
Each check replaces the suggestions, so corrected ratings and changes to
the active configuration can clear a recommendation.

- Obo flags two or more missed goals or two or more request failures
  among the latest 20 comparable requests per operation in the past
  30 days. Requests from a batch trial stay separate.
- When the current limits omit matching hints or discussion turns in
  synthetic examples, Obo rebuilds the same request with a larger limit.
  It suggests a comparison only if more context fits. More context can
  cost more and include more history in future live requests.
- Obo checks for [avoidable batch splits](#try-a-scheduled-scan-improvement)
  and reads existing benchmark scores for the current configuration.
  If scores declined after a settings-only change, it prepares the previous
  settings for a comparison.

**Review proposed settings** opens a draft in the Discovery editor.
Local checks never send model requests, change settings or edit files.
The [integrity report](#check-asset-integrity) covers problems with Library
assets. Review the scope of each suggestion before adopting a change.

### Follow Discovery in Evolution

Open **Evolution → Direction** for a weekly briefing. The first objective
shows where Discovery has evidence to act under your current priorities.
Expand **Suspended** to see what it has set aside. **Check now** repeats
the local check without using a model.

| View | What to look for |
| --- | --- |
| Direction | Current objectives, evidence, next steps, success criteria and the latest assessment of the improvement process. |
| Progress | Sampled audits, live comparisons for individual changes, four weeks of outcomes and 30 days of experiment spending by priority. |
| Experiments | Self-Improvement studies, adopted changes, practice cases, current operation scores, pending replays, settings comparisons and batch trials. Inspect or restore a rollout here. |
| History | Objective transitions, mandate revisions, settings changes, experiments, rollouts and assessments. Retirement means the signal no longer applies. It does not prove a fix worked. |
| Edit priorities | Reorder or pause the five standing priorities, then **Save priorities**. Keep at least one active. Each revision applies to this project and history folder. |

The planner starts with accuracy and reliability, followed by human effort,
capabilities, computation and speed. It combines suggestions with confirmed
integrity findings, at least two next-step edits or reopenings in 30 days,
and slowdowns across ten comparable scans in that period. A slowdown requires
the mean time per exchange in the last five scans to exceed the preceding
five by both 50% and 0.1 seconds. Each check updates the plan even if you
never open Evolution.

If scheduled benchmarks are enabled, Obo finishes an in-progress replay
first, then prioritises pending operations linked to active objectives.
Pausing a priority removes that preference. It cannot cancel checks or an
existing rollout, change the scorer, grant permission or raise a budget.
Two consecutive regressions for the same proposed settings in the last
30 days suspend that proposal. A fresh comparison or a change in evidence
can bring it back.

The improvement review flags missing scores or ratings, recurrences,
repeated weak results and differences between priorities and experiment
spending. Obo records the review when its findings change or seven days
have passed. Scheduled scores and scan benchmarks count towards quality,
batch trials towards computation. Settings comparisons count towards
capabilities for context-only changes, computation for batch size alone
and quality otherwise. The grouping describes what each experiment tested.
Incomplete runs and live requests are excluded from spending.

The local journal starts recording with this version. Earlier live outcomes
and current scores can still appear. It keeps the experiment hypothesis and
scores and omits conversation text and replay responses. **Delete reviews**
removes the project's journal, studies, checkpoints and mandate revisions
across history folders.

### Audit live Discovery results

Choose **Settings → Audit a sample of live Discovery results**, then
**Save and index**. This is off by default and independent of benchmarks,
experiments and automatic scans. Even in Manual mode, enabling it allows
Obo to resend sampled inputs and replies to the same configured model
without another preview. These can include conversation excerpts, earlier
findings, shared steps, discussion history and selected asset text.

The reviewer gets a fresh request with its own instructions. It checks
for missed findings, contradictions, unsupported claims and unnecessary
changes. It can share the original model's blind spots. A clear result
leaves the human goal rating unknown.

1. **Check the reviewer.** Obo tests a valid empty scan and four planted
   defects. All five labels must match the local key before a live audit
   can run. A mismatch blocks audits for that configuration for the rest
   of the UTC month. Checks start again each month and for a new project,
   history folder, worktree selection, connection, Discovery version or
   reviewer suite. Passing these examples cannot establish live accuracy.
2. **Sample new work.** For each operation Obo selects completed requests
   1, 6, 11 and so on, including empty results. It queues up to eight
   samples in memory, discarding the oldest first. Samples over an hour
   old or too large to send intact are skipped. Closing Obo, switching
   projects, saving settings or deleting reviews clears the queue.
   Clearing a discussion drops pending discussion samples.
3. **Review exceptions.** In **Evolution → Direction**, open the review
   link for uncertain evidence, consequential advice or a clear result
   followed by a correction or recurrence. In **Progress → Live audits**,
   expand a result, open the cited example and record your own rating.
   The panel shows the latest 30 audits in 30 days for this configuration.
   Audit records keep labels, example positions, request links, time and
   reported token counts. They omit request and reply text.
4. **Follow the response.** A defect flag plus a linked step edit,
   reopening, recurrence or missed goal can open a quality study under
   the current mandate. Links suggest what to investigate and cannot
   establish cause. **Goal met** removes that request from the study
   evidence. A [targeted experiment](#test-a-reported-defect) checks the
   type of defect on synthetic examples. Batch trials stay separate.
   Audit judgments never change ratings, settings, files or rollout
   decisions.

Each check or audit uses one request and shares the daily cap, pause
controls and Codex reserve. Usage limits or charges apply. Scans, source
reviews and scheduled benchmarks run first. Audits precede experiments.
A request error pauses scheduled work. Check the message in Evolution → Direction
before resuming. Failed live samples are discarded. **Delete reviews**
removes the project's saved checks and audits.

### Check what changed in live use

Obo checks adopted Discovery settings and delegated batch trials during
[local improvement checks](#continuous-improvement). No extra requests or
permissions are needed. **Evolution → Direction** highlights changes that
need review and shows recently observed gains and rollbacks. Open
**Progress → Live changes** for the last 30 days. Expand a change to see
the earlier and later requests side by side. When samples are available,
the table shows audit flags and the number audited separately from human
ratings. The reviewer and workload can change between samples.

- **Batch trials** compare the full scans that qualified for that trial
  with requests run under its trial ID. Manual scans stay separate.
- **Adopted settings** compare each affected operation with up to 20
  requests from the preceding 30 days. Obo matches the project, history
  folder, worktrees, connection and exact Discovery version on each side.
  Another adoption ends the comparison, even if you later restore the
  same settings. Tracking starts with settings adopted in this version.
- **Review** flags a missed goal, a failed or interrupted request, or a
  linked step edit, reopening or reported recurrence. Decisions link to
  the latest completed request involving the finding. Workloads can change,
  so these associations alone cannot establish cause.
- With at least three requests on each side and no failures, Obo also
  flags increases above 50% in reported tokens or time per completed
  exchange (per completed request outside scans). Time must also rise by
  more than 0.1 seconds. Missing usage stays unknown. Tokens measure usage,
  not the price paid.
- **Observing** means evidence is insufficient or no gain is clear.
  Obo reports a gain only after at least three live requests, all rated
  as meeting their goals, with no review flags. It looks for fewer scan
  calls per exchange or a higher goal rate against at least three earlier
  requests with known outcomes. A gain describes the sample only.

**History → Live changes** keeps a snapshot when the status, phase,
recommended action or linked study evidence changes. Ratings can change
later results. Only the existing
[trial safeguards](#try-a-scheduled-scan-improvement) and the probation of
[automatically adopted changes](#let-self-improvement-adopt-supported-changes)
can restore a configuration automatically. A review flag leaves manually
adopted settings in place.

### Let Self-Improvement test a change

Open **Evolution → Direction → Experiments** to see which Discovery setting or
guidance edit Obo is testing and why. Use **Edit priorities** to reorder or pause priorities. Active
studies resume before new ones. Pausing a priority suspends its studies.
To end a running batch trial, use **Restore original limit** in Direction → Experiments.

With a model connected, **Settings → Discovery experiments** defaults to
**Compare and adopt supported changes**. Self-Improvement then uses scheduled
requests from the daily limit while Obo is open, even with Manual scans. To
review each change yourself or to send no comparisons, choose another policy and
**Save and index**. Without a model, Obo uses **Local checks only**. Benchmark
permission is separate.

| Setting | What Obo can do |
| --- | --- |
| Local checks only | Measure how many earlier turns or matching hints fit at different limits and estimate calls for different batch sizes. No provider requests. The only policy without a model. |
| Compare with model | Review problems, [write practice cases](#let-self-improvement-write-practice-cases) for observed weaknesses and test one bounded setting or one [discussion guidance edit](#let-the-planner-edit-discussion-guidance) at a time on synthetic cases. Review a supported setting in the Discovery editor, a supported edit with **Review edit** or a passing batch comparison in Direction → Experiments. |
| Compare and delegate batch trials | With Automatic discovery enabled, start a [reversible scheduled scan trial](#try-a-scheduled-scan-improvement) at the exact batch size that passed. Other changes still need approval. |
| Compare and adopt supported changes (default) | [Adopt each supported change itself](#let-self-improvement-adopt-supported-changes), watch it on live requests and restore the earlier configuration if it regresses. Includes batch trials when Automatic discovery is enabled. |

All model policies allow advisory **problem reviews** for repeated next-step
edits or reopenings, failed requests, scan slowdowns and missed discussion
goals. Obo also checks
for a gap in feedback when the last three scans in 30 days used the same
configuration, completed outside trials, returned no findings and have
no ratings. The objective identifies scans from an earlier configuration
so you can check whether the concern still applies.

After queued comparisons, a review uses one scheduled request from the
daily budget. It sends the priority and aggregate counts or timings.
Conversation text and request IDs stay local. A review may suggest a
cause, fix and test, or only a check. It cannot apply changes or start a
trial. See **Direction → Current objectives** for matching advice and
filter **History** by **Problem reviews** for earlier evidence and usage.
Obo waits at least seven days between reviews of the same objective in
this project and history folder. An unchanged review stays on file.
These requests are separate from scored experiments.

**Direction → Investigations** follows each reviewed problem independently
of the rolling objective list. Obo checks recovery from failed requests
against the last three later requests and scan speed against five later
scans. For repeated corrections, it looks for a successful verification
on each affected finding. New failures or corrections can reopen a case.
These observations cannot prove that a suggested change caused recovery.

For empty scans, model comparisons allow two synthetic requests to test
a known correction and a no-change control. **Settings → Recheck empty scans**
separately allows up to three requests per investigation with excerpts
from the original unrated scans. Obo omits earlier titles and assets, skips
changed or unavailable evidence and leaves original results untouched.
General live audits use separate permission.

A missed synthetic correction with a passing control can trigger a study.
A human-rated miss can trigger a broader recall comparison if both checks
passed. Obo tries at most two comparisons per investigation and stops on
a declined or repeated proposal. Under **Compare and adopt supported
changes**, Obo adopts a supported setting itself. Other policies need your
approval. Only adoption of that exact candidate,
by you or by Obo, starts monitoring for three later
scans rated Goal met without failures or linked corrections. The scheduler
uses the same daily limit and one request per available check. Pausing
the priority suspends the investigation. Configuration changes can block
it. See [Investigations](docs/user-manual.md#investigations).

**Direction → Experiments → Discussion history** appears when there are
comparable requests. It shows how often a longer history would have
included more turns. Obo checks locally when you send
a discussion question. It applies the same evidence, connection and size
limits as the preview. The request uses the configured history unless you
start a [discussion history trial](#try-twelve-turns-on-live-discussions).
The execution record adds only the proposed limit and the number of extra
turns that fit. This check makes no additional provider requests.

Obo considers the latest 20 completed discussion requests in 30 days for
the same project, history folder, worktrees, connection and Discovery
version. Requests without measurements stay separate. The goal ratings
shown here cover only requests that could have included more history.
Extra turns can repeat across requests. A missed goal cannot establish
that more history would have helped.

With model comparisons enabled, Obo explores a longer history only if
at least one measured request could have included more turns. If that
evidence expires, the study waits. Checks for reported defects and
missed goals are independent.
With no other Discovery operation to investigate, Obo can test whether
twelve turns recover an earlier review code that falls outside the default
eight. For limits below two, Obo checks a two-turn history first. The
longest benchmark uses twelve turns.

The planner can choose the limit that reaches the code or decline the
experiment. The planner receives the
objective, aggregate observations, allowed limits and up to three recent
results for the same operation and configuration. Audit studies use prior
results for the same defect type and test suite.
Obo skips a change already measured in those results. Missed goals and benchmark
regressions can also trigger comparisons. Provider failures, slower scans,
repeated edits and asset problems stay in Direction for investigation.

Each comparison uses one planning request, then replays the affected
operation on both versions. At default batch size this totals 11 requests
for scan quality, 9 for other operations or 13 for a larger batch.
Audit studies add four requests for the target and control. A promising
discussion comparison adds **20 validation requests** for a total of 29,
or 33 with audit cases. A guidance edit adds 16 instead, for 25 or 29.
The model receives built-in prompts, menu layout and synthetic examples.
Conversation excerpts and held-out answer keys stay out of experiment requests.
Usage limits or charges apply. Scans, reviews, scheduled benchmarks and live audits take
priority. Experiments use at most one request per remaining scheduler check
while Obo is open and share the daily cap. Obo saves validated synthetic
replies locally to resume across restarts. An error or stop pauses scheduled
requests. Review the reason and resume in Evolution → Direction.

Local scoring requires a gain with no regression. A tie or unchanged
requests cannot support a recommendation. The batch test separately
requires fewer calls, exact grouping and acceptable latency on both
reference and held-out cases in both orders. A changed schedule or changed
supporting scan sample invalidates a pending batch comparison. A completed
study stays on record so a later check cannot automatically repeat the
same trial on the same configuration. Check live ratings and corrections in
**Progress** before inferring that synthetic gains carried over. The
[research notes](docs/autonomous-improvement-research.md) explain the design
and describe further experiments.

### Let the planner edit discussion guidance

For a discussion objective from missed goals or an audit defect, the
planner can choose what kind of change to test. It can set one allowed
limit, replace or delete one passage of up to 600 characters in the
discussion prompt, or decline. Longer-history studies from the local
probe still test only the turn limit.

Obo first replays the four reference requests under the current guidance.
The planner then sees those synthetic cases, the replies, the expected
decisions and the prompt text it may edit. A matching problem review is
included as a hypothesis. When one is pending, the study waits for it.
The same four replies become the baseline score, so reading the failures
costs no extra requests.

Only text that reaches the discussion request alone is editable, currently
[discovery-discussion.md](obo/agent/system-prompts/discovery-discussion.md).
Shared instructions also shape scans, assessments and diagnoses, which a
discussion study does not test. An edit cannot add, remove or move an
include or the response format. Obo renders the edited prompt in memory
for the study. Live requests keep the installed guidance unless Obo
[adopts the edit](#let-self-improvement-adopt-supported-changes).

The planner has seen the reference answers, so a reference gain alone
cannot support an edit. Obo then asks four
[held-out decisions](#how-obo-validates-a-discussion-change) with
different topics and wording. A **Supported** edit needs a gain, eight
correct answers out of eight, no new CHANGE answers on cases that should
stay unchanged, complete token reports and time and tokens within 50% of
the baseline.

**Review edit** on a supported study shows the diff, applies the usual
Library workflow checks and saves the tested text locally. It needs an Obo
checkout open as the project, with the same file contents Obo tested.
Installed copies are read-only. Live discussions use the saved prompt once
Obo loads that checkout. [Development mode](#edit-the-running-obo-window)
reloads on save. An installed app needs a rebuild and reinstall. Undo is
available in the Library until the file changes again.

### Let Self-Improvement write practice cases

The fixed audit cases test one checksum policy, which may not resemble the
weakness an audit or a missed goal revealed. With **Write practice cases** on
under **Settings → Discovery experiments**, the default for model comparisons,
Obo writes its own synthetic case for that weakness before planning a quality
study. Practice cases improve Obo's own evaluation data. They are part of what
the [L3 definition](docs/recursive-self-improvement.md) requires, but adoption
is the step that makes Obo L3. Cost, speed and failed-request objectives skip
this step.

The writer receives the operation, defect type, counts, any matching problem
review and earlier practice outcomes. Conversation text, fixed and held-out
cases stay local. It returns a case and a similar control that needs the
other decision. Obo rejects the pair if the decisions match, if the case sits
on the wrong side for the defect, if it shares wording with a fixed or
held-out case or if Obo already keeps it. A separate blind check then decides
both items. Any disagreement rejects the key. Finally, Obo replays both on
the current configuration. The pair is admitted only if the case fails and
the control passes. That costs up to four scheduled requests.

An admitted case becomes the study's target. The planner sees it. Both sides
replay the control, the case and up to one earlier solved case, which adds up
to six requests. **Supported** then needs a gain on the practice case, passing
controls and no regression elsewhere. Discussion edits still need the
held-out decisions. Obo reuses an open case for the same weakness before
writing another and stops after two failed attempts per configuration. A
solved case becomes a regression guard for later comparisons of that
operation. A case two comparisons cannot solve retires.

**Direction → Experiments → Practice cases** lists each case, its answers,
its results by study and why it was kept or rejected. **Retire** stops later
comparisons from replaying it. History keeps the record.

### Let Self-Improvement adopt supported changes

Under **Compare and adopt supported changes**, the default with a model
connected, Obo applies each supported change itself instead of waiting for
**Review edit** or the Discovery editor. This makes Obo a
[fully L3](docs/recursive-self-improvement.md) system. To approve each change
yourself, choose **Compare with model** under **Settings → Discovery
experiments**. The planner, the
practice case writer and check, the scoring and these rules stay fixed.
Adoption sends no requests.

| Change | What Obo saves |
| --- | --- |
| Supported setting | The tested value, within Obo's allowed range |
| Supported discussion guidance edit | The edited passage, in Obo's saved settings for this project. The checkout is unchanged |
| Batch trial | The larger limit, after three larger scheduled batches pass. Requires Automatic discovery |

Obo adopts a study only if it was supported under the exact configuration now
in use, including studies supported under another policy. It adopts
one change at a time and waits while a batch or discussion trial runs. Later
studies start from the adopted configuration. A configuration holds at most
four adopted guidance edits. A further supported edit waits for **Review edit**.

Each adopted change is on probation until three later live requests of its
operation complete. A missed goal, a failed request, a correction or
recurrence, or a rise of more than half in time or tokens restores the
earlier configuration. Obo checks on every scheduler check and when you open
Evolution, even after the daily request limit is reached. Unrated requests
count toward the three. A raised limit can send more conversation excerpts
or earlier turns.

**Direction → Experiments → Adopted changes** lists each change, its probation
progress and why it was kept or restored. **Restore earlier configuration**
undoes one change and keeps later changes to other settings. Restoring a
guidance edit also removes the edits tested on top of it. A restored or
reverted study is not adopted again. If the installed guidance changes, for
example after an update, Obo drops saved edits that no longer apply when it
starts and records this in History.

### How Obo validates a discussion change

A gain on the reference cases keeps the study in **Testing**. Obo then
compares the same two settings on five separate reporting policies. The
cases distinguish an exception from a blanket rule, check its scope, reverse
a preference and ask about an unrelated project. The policy sits at the
edge of the longer history, up to twelve turns. Both settings get the same
tasks twice. The second pass reverses the order of cases and settings.

Open **Evolution → Experiments** to compare the two score tables. Obo
checks the answer key locally. The planner never receives the validation
cases or their answers. A **Supported** change must improve accuracy and
answer all ten validation requests correctly. Both sides must report token
use for every validation request. An increase above 50% in tokens or time
per request blocks support. The time increase must also exceed 0.1 seconds.
Validation shares the daily budget and resumes after a restart. An error
pauses scheduling. Under **Compare and adopt supported changes**, Obo then
adopts the change itself. Other policies need your approval.

A guidance edit uses a separate held-out set instead. Four discussions ask
the reference question about new examples. Two contain repeated
corrections that name a standing project rule and expect CHANGE. Two
contain one-off or explicitly temporary requests and expect KEEP. Each
version answers all four twice, with the order reversed on the second pass.

These tests measure specific decisions under controlled conditions. A
longer history may also send more of your conversation to the provider.
Review the proposed limit and check live outcomes after any change.

### Try twelve turns on live discussions

In **Evolution → Experiments**, choose **Start 12-turn trial** to let
the provider see up to twelve earlier turns instead of eight when you send
a discussion question. This can increase token charges.
The trial adds no requests. If you separately enabled live audits, a sampled
discussion can include the extra history in its audit too.

Obo offers one trial per supported study with model comparisons enabled.
The study must have validated the change from eight to twelve on the current
configuration. At least one recent request must have had room for extra
history. If fewer than three qualify, the trial can measure costs and
catch regressions but cannot produce an adoption recommendation.

- **Check the preview.** The discussion shows when the trial adds history.
  Obo includes only consecutive turns that fit the request and match the
  current evidence and connection. If the history changes, review the
  updated preview before sending again.
- **Compare affected requests.** Obo saves the IDs of the qualifying
  earlier requests at the start. It compares them with trial requests that
  actually include extra history. Open **Rate affected requests** to record
  goals. **Progress → Live changes** also shows corrections, recurrences,
  time and reported tokens. Related questions can share history, and the
  workloads can differ.
- **Stop at any time.** Choose **Stop trial** or let it end after ten
  longer requests or 30 days, whichever comes first. A configuration or
  schedule change ends the trial. A failed or interrupted request, missed
  goal, linked step edit, reopening or recurrence stops it too. With at
  least three requests per side, Obo stops for a rise above 50% in mean
  reported tokens or time per request. A time increase must also exceed
  0.1 seconds. Checks run before sending, including after a restart.
- **Review the result.** The saved setting stays at eight. **Consider
  adoption** requires at least three fully rated requests per side, a
  baseline miss, every longer request meeting its goal, complete timing
  and token data and no regression. Later ratings and corrections can
  change this advice. Review the proposed settings to adopt twelve
  explicitly. An inconclusive comparison leaves the benefit unknown.

### Test a reported defect

Open **Evolution → Experiments** after a corroborated audit. With model
comparisons enabled, Obo adds a target case and a contrasting control to
each side of the usual comparison. This costs four additional requests
under the same daily cap. Only the operation and issue label select the
built-in examples. The experiment never replays the private exchange.

| Audit issue | Decision tested |
| --- | --- |
| Missed finding | Detect a shared rule that needs correction. |
| Unnecessary recommendation | Leave a satisfied requirement alone. |
| Inaccurate result | Distinguish a missing system prompt requirement from an error in the shared rule. |
| Unsupported claim | Withhold a change when the evidence establishes no defect. |

The first two cases are controls for each other, as are the last two.
The scorer checks scan findings and grouping, assessment and diagnosis
categories, or a discussion answer chosen from three options. A scan
needs room for two exchanges to test the category. These checks cover
one decision per case. They cannot verify free-form explanations or
establish that the original problem is fixed.

A supported candidate must change the target request, turn its **Fail**
into **Pass**, pass the control and avoid regressions on the other measures.
A gain in another score alone is inconclusive. Adoption still requires
your approval unless you delegated it.

When you adopt the exact tested settings from the same baseline with the
supporting audit evidence still present, **Progress → Live changes** shows
the study number. For 30 days, a later audit of the same operation and
defect type with a missed goal, correction or reported recurrence reopens
the investigation in **Direction**. **Goal met** overrides that evidence.
Pausing quality suspends the study. Another adoption ends the comparison.
Obo uses existing audit results and never enables sampling on its own.
Without later audits, recurrence is unknown.

### Run additional model benchmarks

In **Settings**, connect a model, select **Also run model benchmarks for
Discovery changes** and choose **Save and index**. This option starts off.
Leave conversation discovery on **Manual** to evaluate the harness without
authorising automatic scans of your history.

Obo sends the installed prompts, menu layout and synthetic examples to the
selected model. The answer key stays local. Usage limits or charges apply.
At default settings the initial baseline takes 17 requests. Each minute
while Obo is open, the active project can use one request for evaluation
if no automatic scan or source review takes priority. These requests share
the daily cap with experiments. With the default cap of 10, the baseline
spans at least two UTC days.

| Operation | What triggers a new evaluation | Requests at defaults |
| --- | --- | --- |
| Scan | Scan prompt, batch size, reply limit or earlier pattern limit | 5 |
| Assessment | Assessment prompt or example limits | 4 |
| Diagnosis | Diagnosis prompt or example limit | 4 |
| Discussion | Discussion prompt or history limit | 4 |

A shared instruction changes every prompt that includes it. Changes to
shared runner code, request limits or the menu can trigger all four checks.
Obo reads its installed guidance at startup. An edit in a project checkout
gets local integrity checks and affects model evaluations only if loaded
as part of the running app. A new connection or suite starts a separate
baseline for this project and history folder.

Open **Evolution → Experiments → Harness checks → Discovery evaluations** for progress
and scores. Expand an operation to compare its last two completed versions.
The scan repeats the same cases, reverses them and splits the batch. Other
operations repeat a positive and a negative case twice. A pass requires
full scores on these cases. A lower score, loss of a previously measurable
score or more false positives flags a regression. Discussion recall can
fall when the history limit excludes the review code. Small synthetic
cases may miss the effects of a setting or differ from real history.
Evaluations never adopt settings or change project files.

Obo saves validated synthetic replies locally until the operation finishes
so it can continue across restarts and daily limits. An error, interruption
or manual stop pauses scheduled requests. Check the reason in Evolution → Direction and
choose **Resume scheduled requests** to continue. Uncheck the option in
Settings to stop evaluations. **Delete reviews** clears saved scores and
unfinished evaluations for the project.

### Try a scheduled scan improvement

**Scheduled scan improvements** appears in Evolution → Experiments when Obo has a proposal
or a past evaluation. The pilot aims to use fewer requests without losing
correctly grouped findings.
Delegation starts off. You can run the evaluation without approving a rollout.

1. **Measure the bottleneck.** Obo looks at up to 20 completed scans
   at the configured batch limit in the last 30 days, matching the project,
   history folder, worktrees, connection and harness version. It needs two
   full requests and at least one with exchanges left in the queue. For
   limits from 6 through 23, it proposes doubling the limit up to 24.
   All other settings stay fixed. Oversized input can still force a split.
2. **Run evaluation.** This uses 12 manual model requests and can incur
   charges. Obo generates a batch at the proposed limit from the reference
   cases and another from separate held-out cases. Each contains five pairs
   and one-off exchanges. Obo replays each in both orders on both versions.
   Only synthetic evidence, synthetic matching hints, prompts and the menu
   go to the provider. The local scorer requires exact categories and citation
   groups, no extras, fewer requests in every replay and total replay time
   within 125% of baseline or one second, whichever is higher. Expand an
   evaluation for the cases, answer keys, errors, timing, reported usage
   and rollout events.
   These small synthetic sets cannot establish accuracy on your own history.
3. **Delegate scheduled scans** only if you want Obo to deploy a passing
   candidate. Automatic discovery must already be enabled for this evaluation.
   For the first three larger batches, Obo runs at most one candidate request
   per scheduler check. It then allows the larger limit on eligible scheduled
   runs within the usual daily budget. Manual previews retain your settings.
4. **Monitor or restore.** Obo restores the old limit on a failed or interrupted
   candidate request, a reported missed goal, or a larger batch taking more
   than 150% of the baseline median time per exchange, with a one-second
   allowance per request. Provider failures still pause automatic discovery
   until you resume it. **Restore original limit** ends delegation immediately
   between runs. Previously saved findings stay available for review.

Approval expires 30 days after evaluation or when the approved scope changes,
including the schedule, connection, worktrees, history source, harness or
evaluation suite. Each deployment requires a passing evaluation and either
explicit approval or a previously delegated experiment policy. The pilot
never edits project files. **Delete reviews** clears the project's request
and action records, evaluation history and delegation.

### Evaluate discovery

Open **Evolution → Progress** for review and fix outcomes. Expand
**Experiments → Benchmarks** to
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

Open **Evolution → Experiments → Benchmarks → Preview benchmark**. Check the 12 synthetic
exchanges and expected labels before running. The two examples for each of
the five improvement categories should form a pair. Two examples should
produce no finding. Each exchange stands for a different session.

The [benchmark runner](obo/benchmark.py) loads the versioned
[case dataset](obo/evaluation/discovery.json) from the Obo package.
Each half contains one example of each category and one `null` label for
no finding. Obo compares runs only when the dataset version and all ordered
case values match. The runner uses Discovery’s scan and validation code
and scores the results locally.

The default batch size uses five manual requests to the configured provider, outside the
automatic discovery limit. Charges or subscription limits can apply.
Obo sends the discovery prompt, synthetic examples and built-in context.
It keeps the answer key, project history and Library contents local.
Obo runs the cases twice in order, once in reverse and once split in half.
Smaller scan batches can require more requests. Within a pass, earlier
predictions supply matching hints up to the configured limit. The preview
shows the request count. You can stop after a request.
Only complete runs enter the comparison. Benchmarks do not change discoveries,
scan coverage, ratings or fix outcomes.

The first pass scores exact groups by category and citation set, ignoring
title wording. Singletons and duplicates count as extra predictions.
Repeatability compares the first two predictions by intersection over union,
including multiplicity. Order and batch agreement compare the corresponding
replays to the first pass. Two empty predictions give no agreement score.
Use **How scoring works** and expand the predictions to inspect errors.

Obo keeps the latest 20 completed runs per project and history folder,
including model label, prompt and harness versions, time, reported usage, predicted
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

### Compare Discovery settings

Open **Settings → Agent files → Harnesses → Discovery → Settings and evaluation**.
Change a setting and choose **Review changes**. Obo shows the active and
proposed values and how many manual model requests an evaluation would use.
Previewing and adopting settings are local actions. An evaluation uses the
configured provider and can incur charges or use subscription quota.

| Setting | Default | Effect |
| --- | --- | --- |
| Exchanges per scan | 12 | Sets a ceiling of 1–64 exchanges per request. Obo still splits oversized inputs. |
| Scan reply tokens | 6,000 | Sets the API reply limit from 256 to 32,000 tokens. The Codex subscription ignores this field. |
| Earlier patterns | 64 | Provides up to 128 earlier titles and categories. Zero omits matching hints. |
| Discussion turns kept | 8 | Includes up to 32 recent turns with matching evidence and connection settings. Zero omits all previous turns. The local thread stays intact. |
| Assessment examples | 2–8 | Sets the minimum and maximum selection for reassessment. |
| Diagnosis examples | 1–8 | Sets the maximum selection for diagnosis. |

**Run evaluation** compares both configurations with the same synthetic
inputs. Check the answer key before starting. With the default batch size
on both sides the comparison uses 34 requests. Each side runs the scan
benchmark and repeats a positive and a negative case twice for assessment,
diagnosis and discussion. The latter three use the same underlying examples
up to their respective selection limits. Discussion checks a decision and
recall of a review code in two histories of two and twelve turns. The longer
one includes a different review's code and a changed deadline. At the
default eight turns only the short case includes its code, so a model
that recalls every visible code scores 0.5 on memory. Read the actual
explanations before relying on those scores.

Compare precision, recall, decision accuracy, repeatability, false positives,
latency and token counts by operation. A wrong category counts as a false
positive and a missed expected result. Scan scores use the first pass as
the reference for repeatability. The other operations compare decisions
across both trials. Missing token totals stay unknown. The preview flags
limits that these small fixtures may never reach. A stopped or invalid run
saves no partial scores. Evaluation leaves live discoveries, discussions
and scan coverage unchanged.

**Adopt configuration** requires confirmation. **Adopt without evaluation**
is also available after reviewing the proposed settings. Changes apply to
future requests for this project, including automatic scans. Existing
approval checks, the schedule and its daily request limit still apply.
**Use installed defaults** removes the project override after confirmation.
**Version history** keeps the latest 20 observed configurations and can
restore their settings with the currently loaded code and prompts.
**Past comparisons** retains ten completed comparisons per project and
history folder, including synthetic answer excerpts. **Delete reviews**
clears these histories and preserves the active settings.

### Test optional instructions offline

Open **Evolution → Experiments → Benchmarks → Instruction selection experiment**. Choose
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

- CSS changes update in place. TypeScript and React changes rebuild the
  interface. Changes to Python, Markdown, request limits or the benchmark
  dataset in `obo/` reload the application and bridge actions. Restart to
  apply native terminal settings.
- A reload returns to the same tab. Filters and selections can reset.
  **Reload pending** means you may need to finish an action, close a dialog
  or menu, leave a text field or switch away from a page with a text area.
- If a build or import fails, check the terminal running `npm run dev`.
  Fix the error and save again to retry.
- Restart development mode for changes to the native GTK window, terminal
  implementation, launcher or dependencies. To update the installed app,
  build and reinstall as described above.

## Use Codex inside Obo

With `codex` on your PATH, select **Codex** to start the CLI in the active
project. Obo opens Evolution after setup, on launch and when you switch
projects. If the CLI is unavailable, you can still use Evolution.
The interactive CLI starts with workspace write access and on-request
approvals. It can edit project files independently of Obo’s review and undo
workflow. Obo sends approval requests to you.

Each folder has one terminal. Switch tabs or projects and return to the
same session. Exit the CLI to end the session. **Start Codex again** opens
a fresh one. Obo asks before closing any running terminals when you quit.

The [native terminal](obo/terminal.py) keeps 10,000 lines of scrollback
and allows 10 seconds for startup. These settings live in the desktop
code. Terminal input and output stay in the native window.

Obo sets the working directory and runs Codex without the shared daemon
or alternate screen. Other CLI settings, including sign-in and model
selection, still apply. Use a CLI supporting
`--no-daemon` and `--no-alt-screen`. Use **Ctrl+Shift+C** to copy a selection
and **Ctrl+Shift+V** to paste.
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
unaffected. Use **Resume scheduled requests** in Evolution → Direction to retry.
With **Local checks only** and no benchmarks or audits, the button reads
**Resume automatic discovery**.
Saving 0 disables protection.

## Folder settings

On first launch, Obo fills in readable folders it can identify. It waits for
**Save and index** before reading conversations. Launch Obo from inside a
checkout to suggest that project, or choose one in Settings.

| Setting | How Obo chooses a default for a new project |
| --- | --- |
| Project | The Git worktree containing the launch directory. Outside Git, the launch directory must contain `AGENTS.md` or `.agents/skills` |
| Codex history | `$CODEX_HOME/sessions`, usually `~/.codex/sessions`. An explicit `CODEX_HOME` keeps the search within that profile |

Choose **Save and index** to browse conversations. Use **Change** or
**Choose** to select folders. **Use default**
restores the detected history folder. Saved settings belong to each project.
If a saved project or history folder is unavailable, Settings flags it for repair.

Under **Project**, expand **Additional Git worktrees** to include conversations
from other worktrees of the same repository.

## Manage local skills

Obo keeps one Library across projects. **Settings → Local Library** shows
its path, normally `$XDG_STATE_HOME/obo/skills` or `~/.local/state/obo/skills`.
Each skill has its own folder containing `SKILL.md` with a YAML name and
description. To bring in an existing skill, copy its folder here, including
supporting files, then refresh **Settings → Agent files → Skills**.

Obo reviews and edits only its local copy. Saving a skill does not install
it into a project or make it available to a running agent. Skills found in
projects or conversations remain available for inspection. A transcript path
alone never gives Obo permission to read or change a file.

Existing external checkouts and their files stay on disk after an upgrade.
Obo no longer uses those checkouts as writable skill sources. Back up the
Library with your other local files. **Delete reviews** leaves skills intact.

When you review a proposed skill change, Obo checks saved projects for
duplicate skill names and different versions. Check the target path before
applying a change. Obo reports folders it could not check.

## Discover improvements

**Evolution** opens after setup. Choose **Settings → Model connection**,
select **Codex subscription** or a **Chat Completions API**, then **Save and
index**. With the model off, you can still search conversations and inspect
saved discoveries. Only the model identifies patterns.

Each discovery identifies a change or a gap to verify. The model looks for
patterns in past conversations. Before recommending a change, it needs current
evidence that a need remains unmet and that creating or modifying the proposed
asset would address it. When only part of a need remains, the recommendation
should cover only that part. If the evidence is insufficient, the assessment
should explain what to check and what result would confirm the gap.

The same unmet need can lead to four different decisions. For example, suppose
repeated model evaluations are needed to measure consistency.

| Current evidence | Decision |
| --- | --- |
| A review of the available assets finds no reusable evaluation procedure or suitable asset to extend. | **Create** a skill covering repeated runs and comparisons. |
| The evaluation skill measures accuracy and cost but omits repeated runs. | **Modify** the skill to measure consistency across runs. |
| The skill and runner specify repeated runs, and logs confirm a temporary provider outage interrupted them. | **No asset change warranted.** Retry after service recovers. |
| The current skill and execution records are unavailable. | **Insufficient evidence.** Check whether the skill specifies repeated runs and whether the runner attempted them. |

These decisions guide recommendations. They do not add review statuses.

For example, “Use uv” alone is a preference. Repeated corrections about
dependency installs could warrant checking the project instructions. If they
already specify uv, a missed instruction alone does not justify rewriting it.
Product requests, bugs and execution mistakes qualify only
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

Open the finding marked **Investigate** to review the proposal and its evidence.
Check whether an existing skill already covers the workflow. You can choose
**Plan this skill** and **Confirm improvement** without drafting it.

To create a draft, choose **Draft skill…** and review the examples in the
request preview. **Generate draft** sends the selected evidence to the model
and saves a proposed `SKILL.md` separately from the assessment.
**Copy draft** copies the full file, including
its YAML header.

### Save a new skill from a discovery

1. Choose **Review and save** to inspect the draft and its path.
2. Choose **Save to Library**. Obo rechecks the evidence and draft, then
   creates the skill folder and file without overwriting an existing skill.
3. Choose **View saved skill** to inspect the matching file. Test the skill
   in a fresh session before recording the outcome.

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

Obo indexes existing and new history locally. With Manual mode and no
scheduled evaluations, Obo checks for changes at startup, on refresh and
every five minutes while Evolution is visible
with no dialog open. Every user follow-up
immediately after a Codex reply is eligible when there is an earlier user
request in the same conversation. There is no keyword or language filter.
Indexing and refreshing alone never send a model request.

### Schedule discovery

Choose **Settings → Automatic discovery** after connecting a model, then
**Save and index**. Each project has its own schedule.

- **Manual** is the default. Review and approve each selection.
- **Notify** shows a prompt in the status bar when a batch is ready. Open
  Evolution → Direction to review, adjust and approve the pending exchanges.
- **Automatic** authorises Obo to send **existing and future pending
  exchanges** to the selected model without another preview. Requests include
  shortened requests, replies and follow-ups, earlier pattern titles (up to 64 by default)
  with their categories and the current menu layout.
  Subscription limits or API charges apply. Source reviews have a separate
  opt-in below. Edits always require your approval. Changing the connection,
  history or worktrees in Settings resets the mode to Manual and Discovery
  experiments to the default.

With Notify, Automatic, benchmarks, audits or experiments enabled, Obo checks the
active project at startup, on project switches and every minute across
tabs. Checks wait while a dialog is open.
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

The status bar shows progress and **Stop after this request**. **Evolution → Progress**
shows trigger counts, time to idle, the last run and requests left today. Open
**Evolution → History → Analysis history** to see what triggered each automatic run. A provider
error, interrupted request, manual stop or deletion of reviews pauses automatic
analysis. Check the pending history and choose **Resume scheduled requests**
to continue. A provider may have counted an interrupted request.

### Automatically review confirmed improvements

In **Settings**, set **Automatic discovery** to **Automatic**. Choose a mode
under **Confirmed improvements**, then select **Save and index**.

- **Manual review** is the default, including for projects with automatic scans.
- **Diagnose and propose edits** asks the model to check confirmed
  improvements against the current file. Open **Review proposal**
  to inspect the diff. **Accept** records approval. Only **Apply** writes the file.
- **Propose edits and auto-resolve** also lets the model close an item when
  the file already meets the saved requirement. After an approved edit is
  applied, Obo can check the updated file in a fresh request.

Each automatic review sends the title, saved next step, excerpts from up to
eight conversation examples, and text from one file to the configured model
without a preview. Obo uses a single linked file (which can be outside the
project), a named local Library skill, or a matching Git-tracked project file.
It attaches a project match to the discovery. Files up to 24,000 bytes can
be sent in full. For longer files, Obo selects a range of lines. If the match
is ambiguous, choose a file manually. Detaching a file stops automatic selection
for that confirmation until you link another file.

On each scheduled check without a scan due, Obo can review one improvement.
Reviews share the project's daily request limit, pause controls and Codex
reserve with scans. Unchanged requests are skipped. To run reviews alone,
set the three scan thresholds to zero and turn off the compaction trigger.

Automatic closure requires a model explanation, citations to the conversation
examples and a quote Obo can match in the current file. Missing context leaves
the item open. A model can misread the code. **Fix history** in **Archived
discoveries** shows the judgment and quote separately from test results.
Obo runs no project tests. Choose **Reopen** to return to **Investigate**.
Obo also reopens the item if the reviewed file changes or disappears.

### Review pending exchanges manually

1. Choose **Review pending exchanges** in Evolution → Direction. The button shows how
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
   the finding and citations and saves titles locally for future matching.
   A recurring gap with an undetermined category appears in **Needs attention**. **Preview assessment** can establish a category from
   selected evidence. File review requires a classified assessment.
   The two-conversation threshold applies except for new skill proposals.
   Check the evidence yourself. Shortened excerpts, limited earlier titles
   and model errors can cause missed or incorrect matches.
   Unselected exchanges stay pending.
4. Open a discovery to see what happened, whether the problem still exists
   and what to do or check next. For unconfirmed issues, expand **Reasoning
   and uncertainty** to see the model’s assumptions. In **Review change**,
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
   These signals cannot establish what caused a mistake. For unknown skills,
   Obo can show a folder name from the transcript without opening the file.
6. When the model matches an earlier pattern by title, any assessment uses
   excerpts from the latest matching request. Obo labels this limitation.
   To reassess a finding, choose **⋯ → Reassess discovery…** beside the
   title. An assessment needs at least two examples.
   If the assessment is missing or outdated, choose **Preview assessment**
   directly. Review the request before choosing **Analyse**.
   A new assessment replaces the previous one and keeps any separate diagnosis.
   Opening an older discovery sends nothing.
   If the model finds no supported improvement, Obo keeps your previous
   advice. The discovery shows **No improvement found** for an assessment
   that returned no recommendation, or **Assessment failed** with the error
   if the request failed. The latest result stays visible after you reopen
   Obo until the evidence changes or a new assessment replaces it.
7. For a separate diagnosis, choose **⋯ → Diagnose separately…** beside the
   title. Inspect the excerpts and local skill signals before
   choosing **Analyse**.
   Obo flags later changes to the group. Neither discovery nor diagnosis
   edits files.

### Check current assets during discovery

Expand **Current assets** when selecting exchanges for a manual scan, in
an assessment or diagnosis preview, or under **Preview request** in a
discussion. Search the Library for relevant specs, instructions,
skills, harnesses and system prompts. **Names only for all** lists the local
inventory without file contents. Choose **Include text** or **Select lines**
for the assets whose coverage the model should check. A name alone cannot
show what an asset does.

Review the preview for sensitive text, including paths and secrets. Obo
omits harness diagrams and limits embedded prompts to their declarations.
The entire request must fit within 64 KiB. Each batch of a manual scan
includes the selection. Obo rechecks it before each send. If a file changed,
use **Reset and refresh**, select it again and review the new preview.

Asset sharing starts off each time the workflow opens. A discussion keeps
the selection for subsequent messages until it changes or the window closes.
Scheduled scans never include these selections.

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

### Browse the Library

Open **Settings → Agent files** for a local inventory of the active project,
its configured worktrees, local skills, saved harnesses and files attached
to discoveries in this project and history. **Refresh** rescans the sources.
Search across categories by name, symbol, path or purpose.

| Category | Examples Obo detects |
| --- | --- |
| Specs | `specs/`, `SPEC.md`, acceptance criteria |
| Instructions | `AGENTS.md`, `CLAUDE.md`, directory rules |
| Skills | Local Library skills and read-only project copies of `SKILL.md` |
| Harnesses | Markdown in `harnesses/`, agent runners, tool controls and evaluation code |
| System prompts | Prompt files, embedded definitions and Obo’s built-in prompts |

### Check asset integrity

Obo checks the five asset categories locally when you open Evolution and
checks for changes every five minutes across tabs while no dialog is open.
**Evolution → Experiments → Harness checks** shows findings and scan warnings. The section
stays hidden when there are no findings, warnings, suggestions or scheduled
model evaluations.
Open **Settings → Agent files → Integrity report** for a fresh check at any time.
Choose **Rescan** after external changes.
The unfiltered report also rescans every five minutes while visible and idle.

- **Confirmed** identifies a reproducible failure, such as a broken include
  or missing skill metadata.
- **Suspected** flags possible problems such as contradictory rules, duplicated
  text or a diagram whose implementation changed. Check both scopes before
  consolidating shared rules.
- **Unknown** identifies missing evidence. A prompt without a detected caller
  can still be used directly. A skill can be invoked manually.

Select an asset before opening the report to filter findings to it and its
linked assets. Obo builds synthetic requests for its own prompt variants
and tries omitting unexpected sections in memory. Passing these checks says
nothing about model quality or whether a project ran the workflow.

For a second opinion, choose **Review these assets** on a finding or expand
**Semantic review** and select text under **Current assets**. Check the preview
before choosing **Analyse**. Obo omits harness diagrams, checks cited quotations
against the supplied text and labels model findings as suspected. It can reuse
the same review in memory until the evidence, settings or session changes.

Open a finding’s asset to inspect the source and review any edit separately.
The harness never applies corrections or deletes assets.

### Where Obo keeps its own guidance

Each category has a directory in [obo/agent](obo/agent). The wheel includes
the Markdown files. Obo loads them from its own package at startup. Opening
a different project never changes the running app’s instructions.

| Directory | What to edit |
| --- | --- |
| [system-prompts](obo/agent/system-prompts) | The workflow prompts, including [Discovery assessment](obo/agent/system-prompts/discovery-assessment.md) |
| [instructions](obo/agent/instructions) | Discovery scope, [discovery assessment rules](obo/agent/instructions/assessment-rules.md), current Obo context and the optional saved-step prefix |
| [specs](obo/agent/specs) | The [finding format](obo/agent/specs/finding.md) for scans and [assessment format](obo/agent/specs/assessment.md) for classified findings |
| [harnesses](obo/agent/harnesses) | [Discovery defaults and prompt mappings](obo/agent/harnesses/discovery.md), [Asset integrity](obo/agent/harnesses/integrity.md), [Continuous improvement](obo/agent/harnesses/continuous-improvement.md) and [Self-Improvement](obo/agent/harnesses/self-improvement.md) |
| [skills](obo/agent/skills) | [Evaluate discovery changes](obo/agent/skills/evaluate-discovery/SKILL.md), [Review a Discovery experiment](obo/agent/skills/review-discovery-experiment/SKILL.md) and [Write an Obo response spec](obo/agent/skills/obo-write-spec/SKILL.md) |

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

Both Discovery specs open on **Response format** in the Library. Each table
uses the same Markdown that the model receives. **Source** shows the original
template, including references to shared choices. The
[obo-write-spec skill](obo/agent/skills/obo-write-spec/SKILL.md) includes a
reusable template with a caption, topic descriptions and optional choice
lists. Custom specs that use a different layout show the full expanded text.

**Specs → Discovery finding format** defines what a scan returns for each gap.
Each finding has a title, an observation, the expected behavior and citations
to the supporting exchanges. For example, a reply contains `pip install pytest`
and the user asked for `uv`. The command alone leaves execution unconfirmed.

**System prompts → Discovery scan** controls matching, recurrence and when to
assess. A match references an earlier finding in place of a new title. Earlier
titles and known categories serve as matching hints. To show recurrence, the
model cites the exact words in a new follow-up that report another occurrence.
Discussing the earlier finding alone cannot reopen it.

The scan returns a new finding with one citation on its own. For a match or a
finding with at least two citations, it includes an assessment in the same
response when the evidence supports a category. Otherwise the finding can
wait for a later scan or manual assessment.

**Specs → Discovery assessment format** defines the eight required fields
of a full assessment. The `target` names one existing
asset mentioned in the cited examples. It is `null` for new assets or when
the examples do not identify one asset. Select **Target** on a discovery to
find an exact match in the same category in **Library**. Matching
runs locally. If several assets match, choose one by its path. If none match,
choose **Show all** to browse the category.

The boolean `new_asset` is `true` for a proposed addition in any of the five
categories. It is `false` for edits, even when the existing asset’s name is
unknown. For example, a new harness has classification `Harness improvement`,
`new_asset` set to `true` and `target` set to `null`. Choose **Plan this harness**
to save the proposal. Drafting a `SKILL.md` is available only for new skills.

Obo tracks relevant navigation changes locally. **Instructions → Discovery assessment rules**
explains how the model chooses values and when to propose a new asset.
**System prompts → New skill draft** contains the separate drafting instructions.

Select **System prompts → Discovery assessment**. **Guidance** shows the
task and shared rules in plain language. **Prompt text** shows the assembled
instructions, including the field names, response format and examples that
Obo supplies. In either view, select a section label to open the instruction,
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
keeps the latest 20 changes observed during Library scans for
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
| `{{step:instructions/saved-next-step.md}}` | You include a saved step in a file or skill review |
| `{{routes:instructions/route-evidence.md}}` | A file or workflow review has possible routes |

Keep the trust rule independent of both conditions. Saved steps and routes
stay in the JSON evidence.
Older templates can still use the condition names `inbox_step` and `possible_routes`.

Keep one `{{response}}` on its own line in each Obo system prompt.
Obo inserts the format for that workflow from [the request contracts](obo/contracts.py).
The editable spec describes what an assessment must cover. The harness
supplies the exact keys and types for both scans and reassessments.
Removing the reference blocks the request. A project preview uses the
installed harness and never runs code from the project.

Describe evidence in plain language in shared instructions. When a prompt
needs to identify a request field, use an inline reference. The harness
supplies the JSON path shown in **Prompt text**. The field's value stays
in the evidence.

| Reference | Meaning | Required in |
| --- | --- | --- |
| `{{input:setup}}` | Running Obo app | All four discovery prompts |
| `{{input:menu}}` | Current navigation, or null when unknown | All four discovery prompts |
| `{{input:step}}` | Saved next step | File and skill reviews when the step is shared |
| `{{input:routes}}` | Possible call routes | File and workflow reviews with routes |

The local workflow check rejects unknown references, missing required
references and references unavailable in a request variant. Obo checks the
active references again against the actual input before sending a request.
These checks cannot recognize arbitrary field names typed into prose.

Preserve references such as `{{instructions/discovery-scope.md}}` when
editing the surrounding prose. Obo expands only known sections and fills
`{{classes}}` and `{{statuses}}` from the values accepted by
its validators. The saved-step prefix applies to file and skill reviews
only when you include that step.

Discovery’s Markdown links to its Python implementation and defines its
settings in a TOML block. Permission checks, validation and execution stay
in Python. The four built-in harnesses are Discovery, Asset integrity,
Continuous improvement and Self-Improvement. The Library can also show
detected project harnesses and files you register for review.

Use **Evolution → Direction → Experiments → Benchmarks** to evaluate Discovery.

Installed files are read-only in the Library. When the project
contains an identical copy of Obo’s guidance, the library shows the project
copy once. Use [development mode](#edit-the-running-obo-window) to try
changes locally, or rebuild and reinstall to update the installed app.

### Edit Library items locally

Select a writable item in **Settings → Agent files** and choose **Edit**.
Change the text, choose **Preview diff**, then **Save**. **Back to edit**
keeps your draft. These steps need no discovery or model connection.

- Harnesses use [Edit step](#follow-a-harness-diagram) for descriptions and available defaults.
- Specs, instructions and standalone prompts open the full file.
  For an embedded prompt, edit its source definition, including quotes and
  variable names. Check **Used by** before changing shared instructions.
- Library skills open the body of `SKILL.md` and preserve the YAML header.
- Saving updates the local file and rescans the Library. It does
  not commit, deploy or reload the agent. Test the result in a fresh session.

Choose **Undo** on the edited item, check the reverse diff and choose
**Confirm undo**. Obo keeps the previous version of each edited file in its
private database for this project and history folder, even across restarts.
Undo requires the saved content, permissions and folder to still match.
If an edit removes a detected prompt, look for **Manual edit**
in the same category. **Delete reviews** clears these undo copies too.

### Check a change against its workflow

Obo’s own entries explain when each item is used, what it can influence
and which responsibilities belong elsewhere. These descriptions come from
the app’s workflow definitions and stay independent of the editable text.
**Depends on** groups the guidance an item includes by category, including
indirect dependencies. **Used by** groups the workflows that use the item.

For other projects, select a prompt and look for **Possible call order**.
Standalone harnesses show **Possible prompt order** when Obo finds a path.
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

Open **⋯ → Browse Library** on an active discovery and select a
project item in the matching category. For a harness, choose **Attach to discovery**
and return to Evolution → Direction for a separate file review. For other categories,
**Review changes** attaches the file to that discovery. For an embedded
prompt, the review starts with its defining lines selected. Confirm the symbol and scope before reviewing. Skills must be
in the local Library for review. Find saved reviews in **Evolution → History**.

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

### Follow a harness diagram

Open **Settings → Agent files → Harnesses → Discovery**. Choose
**Scan**, **Assessment**, **Diagnosis** or **Discussion** to inspect a workflow.
Select a step in **Overview**, then open **Behavior**. The outline groups
related work by indentation. Expand a block for its meaning, or filter by
**Execution**, **Data**, **State**, **Concurrency**, **Constraints** or
**Failures**. Use **Explore operation** to follow a possible local call and
**Back one level** to return. The selector switches steps within the workflow.

For example, open **Select exchanges** in **Scan** to inspect the loops and
the path for oversized requests. **Discovery scan** shows the prompt’s
**Detected section order**. **Request context** shows an example built with
synthetic messages.

The outline is a partial static analysis. **Declared** identifies a written
rule or property. **Inferred** describes likely behavior. **Unknown** marks
unresolved effects such as a wrapper that can replace an operation. The
outline cannot prove which paths ran, whether a build passed, or which
guarantees held at runtime. Unrecognized constructs can be missed. Invalid,
ambiguous and unsupported operations show a coverage message.

Local parsers cover Python, JavaScript, TypeScript, Rust, Haskell, C++,
Go, Java, Ruby, Bash and PowerShell. Examples include variable arguments and
parameter packs, dynamic dispatch, decorators, recursion, shared or exclusive
borrows, lifetime declarations, lazy evaluation, suspension and cleanup.
Analysis stops at 120 observations or 12,000 visited nodes per outline.
Nested navigation follows unique names within the same file up to 12 levels.
**Refresh** rescans local assets. A warning appears if tracked dependencies
change while the diagram stays the same.

In a writable diagram choose **Edit step**. Enter a short description or
expand **Behavior descriptions** to document additional rules under any
of the six views. These entries describe the workflow. They cannot change
execution. Where available, **Harness defaults** changes the values loaded
by that harness. Project overrides take precedence.

**Describe a change** can request a draft for existing defaults and an
optional description. Check **Preview request** before **Generate draft**.
Obo sends the goal, defaults and any opted-in description to the configured
provider. The step editor never sends the runner or accepts a replacement
for it. **Preview changes** shows the previous and proposed values.
Review any warnings and choose **Save changes**. Obo rechecks the selected
step before saving. Reopen **Edit step** and choose **Undo step edit** to
review a reversal of the last matching save.

To add a diagram to a project, put a fenced Mermaid block in a Markdown file
under `harnesses/`. For example, a project with a prompt file and a detected
Python runner can use the following flow.

```mermaid
flowchart TD
    prompt[Review prompt] --> send[Send request] --> check[Check citations]
    %% asset prompt ../prompts/review.md
    %% code send ../runner.py#review
    %% note check Match each returned ID to a selected example.
```

Obo displays up to four diagrams per file. It renders a local subset of Mermaid with
top-down acyclic flows (`TD` or `TB`), rectangular nodes, and `-->` arrows.
Keep it within 32 nodes, 48 arrows and 16,000 characters. Unsupported diagrams
show a warning. The optional comments above link to an indexed
asset, identify a detected or registered operation or explain a step.
Behavior descriptions use the same comment format with the view name,
for example `%% State send Read the credentials without changing them.` Paths are relative
to the Markdown and must match the same checkout. Append `#SYMBOL` to link
an embedded prompt. The Discovery harness also recognizes its packaged
Python modules by filename.

Authored diagrams describe the intended flow. Obo ignores their contents
when loading settings. Opening a diagram runs locally.
Obo regenerates the behavior outline locally and stores fingerprints for
change detection. Opening either view adds nothing to discovery or assessment
requests.

In a harness file review, **Include Mermaid diagrams in the selected text**
starts unchecked. Select it for questions about routing, dependencies or step
order. Leave it off for unrelated changes such as a timeout adjustment. Obo
marks omitted blocks in the preview and rejects edits that change them.
Choosing a line range still limits what the model receives, even if the range
starts inside a diagram.

The optional workflow review has its own diagram checkbox. When selected,
the preview shows the authored diagrams from the reviewed range alongside
the diff. If only the diagram changed, include it to get a model review or
review the change locally. Generated behavior outlines stay local.

### Find and manage a harness

Open **Settings → Agent files → Harnesses** to inspect detected agent
controls. Select a responsibility such as **Tool permissions** to inspect
the enclosing operation. Registered runners without recognized controls
show an outline of the whole file when supported.

Obo reads Python syntax and looks for recognized calls, commands and
configuration keys in other supported files. For example, a workflow running
`codex exec` qualifies, while a workflow that only runs `pytest` does not.
The results are candidates. Custom wrappers and dynamically constructed
commands may be missed, and a match does not prove the code ran.

Use **Register harness** to select a local runner, check
or configuration file. Obo remembers that file across projects. You can
search by name or path and inspect the current behavior in the library.
**Manage registrations** lists reusable harnesses. Removing a registration
leaves the file available to local detection in its own project.

In a harness discovery, the **Harness** card suggests registered files by
matching paths, filenames or words shared by a line of code and the conversation.
Check the path and matching reason. A suggestion can point to the wrong file,
especially if projects use similar runners. **View** opens the local behavior
outline. Obo never opens a path solely because it appeared in a conversation.

- **Review changes** attaches the selected suggestion and opens the file
  review. You can inspect the request before sending anything to a model.
- **Browse harnesses** opens the detected files when there is no registered match.
- **Choose harness file** picks a file for this discovery only. Use
  **Manage → Add to library** to reuse it across projects.
- **Manage** lets you switch files, attach another file or detach one.
  **Remove from library** stops future suggestions across projects and
  preserves the file and existing attachments.

### Review a fix inside a discovery

Open a finding marked **Review change** to see the available actions. For
instance, **Review instructions** opens a file picker if you haven’t attached
a file yet. Once you attach a file, expand **Review files** to manage it.
For skill findings, expand **Related skills** to inspect observed instructions.
**Review and save** opens the proposed `SKILL.md` and its Library path.

For a finding marked **Investigate**, choose a target below. You can
start with an empty skills folder for the four categories that use individual files.

| Discovery | Choose a target | What to verify |
| --- | --- | --- |
| Spec | **Choose spec file** for a requirements document or acceptance criteria | A boundary case now has an unambiguous expected result |
| Instruction | **Choose instruction file** for project or personal guidance such as `AGENTS.md` | A fresh task follows the rule and respects its exceptions |
| Skill | **Review skill** or **Choose skill** for a local `SKILL.md` | The skill produces the expected result on a new task |
| Harness | **Review changes** on the Harness card or **Choose harness file** | Exercise the changed runner and check existing behavior |
| System prompt | **Choose system prompt file** for prompt text or a template you control | Load the revised prompt and try a representative input |

The native picker attaches an existing file to this discovery and history
folder. It grants access only to that file. **Attach another file** adds
another choice. **Detach** removes the attachment and keeps past reviews. Reattach
the same file before applying or undoing a saved change. Obo cannot access a
provider's hidden prompt. Applying a file edit does not run the harness,
reload a prompt or deploy changes.

Obo uses shared words to highlight conversation excerpts and matching lines
in attached files or observed Library skills. Expand **Surrounding lines**
to check conditions and **Show more** for complete turns. These matches can
miss paraphrases. Current files may differ from what the agent saw. Discovery
and discussion requests exclude local file excerpts.

1. Choose the review action for the discovery. Check the
   exact file path. Other workflows or projects using the file may be affected.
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
4. In the finding, reopen a saved review under **Review history** or
   **Reviews and verification**.
   Reviews started outside the discovery remain available in
   **Evolution → History**. Only a review linked to the discovery
   can record a verification result for it.

### Find discoveries that still need attention

Open **Evolution → Direction** and select a finding.

- **Investigate** means the current state is unknown. Check **Next action**.
  Choose **Still an issue**, enter the next step and choose **Confirm improvement**
  to save it locally. Automatic review can share the step if enabled.
  Use **Preview assessment** to request another assessment or establish a
  missing category.
- **Review change** opens the confirmed improvement. Choose **Edit next step**
  to revise it locally. Use **⋯ → Reassess finding** to revisit the problem.
  Obo keeps your wording for the next confirmation.
- **Dismiss pattern** moves a finding out of Direction without recording a
  successful fix. Find dismissed items in History.

### Automatic verification

**Direction → Awaiting verification** lists changes that need a fresh check.
Open a change for its test instructions and last check time. Search **History**
for completed changes and earlier findings.

Obo checks the active project when you switch views and every minute
across tabs while Obo is open. The timer skips open dialogs and checks
already in progress. A failed check shows an error and retries on the next
tick. These local checks run independently of automatic discovery and never
send model requests or run project code.

Obo compares the reviewed change with files in approved locations. It can
detect matching files installed or edited outside Obo. A changed or missing
fix returns the discovery to **Investigate**. Obo also checks applied reviews
without a linked discovery and flags a changed file in the queue.

To check behavior, repeat the original task in a fresh session. Use
**Record a local test** on a skill or save an observation on the applied
review. **Worked** moves a discovery to **Resolved** after a final file check.
**Inconclusive** keeps it in the queue. **Problem recurred** returns it to
**Investigate**. Reopened fixes need a fresh test.

Open **Evolution → History** to search by title, category, status or
resolution text. This includes resolved and dismissed discoveries and
**Earlier analysis** for results without a qualifying assessment. Choose
**Preview assessment** there to check earlier examples against the five
categories. Reopen a resolved discovery or restore a dismissed pattern to
make it available for reassessment.

Obo marks a finding **Investigate** if a model only says it is **Potentially resolved**.
Expand **Fix history** to see local changes and observations. **Reopen**
requests a fresh test. Dismiss unrelated findings to clear them without
recording a successful outcome.

When a scan matches an earlier title, Obo asks the model to separate new
corrections from requests to explain or review the finding. Obo filters
copied titles and common review requests locally. To reopen a saved decision,
the match must cite words from a follow-up written after that decision.
The model can still misinterpret the words. Check **Supporting evidence** in
**Investigate** before acting. Any previous next step stays available
there. Older decisions without a recorded time use the upgrade as the cutoff.

Changes to relevant menu entries can prompt a fresh check. Menu data alone
cannot establish how a feature behaves.

### Discuss a fix

Open a discovery and choose **Discuss fix**.
Ask about alternatives, exceptions or a draft change and a test. The discussion
uses the conversation excerpts even if the discovery has no assessment.
The model can read the selected asset text. It cannot browse the working
tree, edit files or replace the assessment.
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
The model can compare past requests with Obo’s current menu layout.
Other behavior may require a manual check.
Obo includes an assessment or diagnosis only for a confirmed issue when the
report is current and all its cited examples are included. Reports based on
selected assets also require matching asset evidence. Obo sends up to
eight recent question and reply
pairs that fit the request limit and share the same evidence and model settings.
Changing that context can leave earlier messages visible only on this device.
Obo saves successful exchanges in the local project history for this discovery.
**Clear chat** removes the thread after confirmation. **Delete reviews** removes
all discovery chats for the project.

### Check discovery progress

Direction shows how many exchanges are pending. After manual
analysis, a brief message reports how many exchanges were analysed and how
many new discoveries appeared. Choose a finding to inspect its evidence. An analysis can also update an existing discovery
or save an observation for future matching without creating a new discovery.

During analysis the dialog shows the current step and elapsed time. Obo
fits up to 12 exchanges by default into each request and saves the results after each
successful response. For longer selections, a progress bar tracks saved
exchanges across requests. **Stop after this request** lets the current
request finish and leaves the rest pending.

Open **Evolution → History → Analysis history** to check the total number of eligible exchanges
analysed. Obo keeps the last 20 attempts per project and history folder
locally. Each entry shows start time, provider, selection size, saved count, duration,
distinct pattern count and outcome when available. It excludes conversation
text, model responses and raw provider logs.

To revisit a missed finding, open **Evolution → Direction → Analysis → Recheck unmatched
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
it from **Evolution → History**. **Delete reviews** in Settings clears discovery data
along with all other review data for the project.

## Start a review manually

1. Check the project and Codex history paths in Settings. Choose **Save and index**.
2. In **Evolution → Direction → Find evidence**, search words or a quoted phrase with **Ranked**, or use **Literal** for
   punctuation such as `--format` or `A|B`. Select the agent's command and
   your correction. **Review skill** ranks skills by overlapping terms.
   Choose one explicitly, inspect local changes and mark counterexamples.
   If you start in **Library → Skills**, select a Library skill,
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
   the selection and returns to the evidence picker without saving or sending anything.
3. Record a one-off exception locally, request a diagnosis for an uncertain
   case, or mark a standing rule in the Library.
   Preview the complete request. Go back to remove sensitive turns. Only
   **Analyse** starts a review. Obo never applies the recommendation automatically.
4. Check the citations, current instruction, proposed diff and verification
   case. **Accept** saves the decision. **Apply** writes the local Library file.
   Revising clears acceptance. Avoid editing
   that file concurrently with the final replacement. **Undo** requires
   unchanged applied bytes and mode. A conflict leaves a reverse diff for
   manual resolution.
5. Record **worked**, **recurred** or **inconclusive** after a fresh test.
   Select one later turn in the evidence picker and link it from History, or
   enter an observation. Unchecked changes remain **untested**.

## Inspect skills and instructions

In **Evolution → Direction → Find evidence**, choose **Skill context** on a turn to inspect its
sources. Select one or more turns to show **Review skill**.
In **Skills**, use the turn selector to compare selected
evidence from different times or directories. Filter by name, path or scope,
or choose a group such as **In transcript** or **Duplicate names**. Select
a source to inspect the current file and expand **Source and version**.

Choose **Inspect external instructions** on the turn overview to check for
conflicts. This optional scan reads current files, including linked personal
skills. Use the **External instructions** filter to see additional files.
**Hide external instructions**, switching turns or refreshing clears the
view. Obo does not add these files to the Library, first-scan records or
deployment counts. Any assessment you explicitly save stays local.

| Source | What Obo checks |
| --- | --- |
| Project or registered worktree | Each directory from the root through the recorded working directory, including its `.agents/skills` and first nonempty `AGENTS.override.md` or `AGENTS.md` |
| Personal, on demand | `~/.agents/skills`, `$CODEX_HOME/skills`, its `.system` directory, global instructions in `$CODEX_HOME`, and `/etc/codex/skills`. The default Codex home is `~/.codex` |
| Plugins, on demand | Local skills under `$CODEX_HOME/plugins/cache`. Cached versions may be disabled or obsolete |
| Transcript | Paths recorded through the selected turn, even when no current file is available |
| Library | Local skills in Obo’s skills folder |

Obo keeps distinct files with the same name separate. A project link
outside approved folders is skipped. Historical plugin states and
custom Codex configurations may be incomplete.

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
scopes and file hashes. The first scan can be much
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
Codex tab [runs separately](#use-codex-inside-obo) with workspace write access.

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

### Shared request limits

The [request code](obo/model.py) separates instructions from evidence and
uses the selected API or [Codex adapter](obo/codex.py). Each workflow checks
the reply against its [response format](obo/contracts.py) and citation rules.

To change the defaults for all projects, edit
[`obo/agent/model-requests.toml`](obo/agent/model-requests.toml) in the Obo
checkout. Keep all three values as whole numbers from 1 to 100,000.

| Setting | Default | Applies to |
| --- | ---: | --- |
| `review_output_tokens` | 1,800 | API replies except Discovery scans, which have a separate project setting |
| `api_timeout_seconds` | 45 | Chat Completions requests |
| `codex_timeout_seconds` | 120 | Subscription requests through `codex exec` |

Development mode reloads the file on save. Reinstall the desktop package
to update an installed copy. Discovery includes these limits and the
provider code in its version checks.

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
  requires a local Library file with a YAML name and description. Skill edits are confined to the body.
  Individual attachments must be files you own without symbolic or hard
  links or special mode bits. Git metadata, Obo state and the active history
  folder are excluded. Mixed line endings require manual resolution. Writes preserve
  the original LF or CRLF convention and mode. Recovery compares both known
  versions after an interrupted write. Custom ACLs and extended attributes
  are outside the replacement guarantee.

## Verify

### Audit the documentation

After installing the test dependencies below, run `npm run audit:docs`.
This rebuilds the app and checks the manual, card help and tutorial against
the interface using temporary projects. The desktop CI suite also runs these
tests. The [documentation audit harness](harnesses/documentation-audit.md)
describes how to check claims and repetition that the tests cannot judge.

### Run the full test suite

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

### Validate a Discovery improvement on fresh discussions

Run the offline regression tests with
`.venv/bin/python -m pytest -q tests/test_discovery_trial.py`. They use
scripted replies to check that a benchmark win can fail on fresh work
and that a planner decline stays separate from a successful fixed comparison.

To measure a model, use one of these commands from a built checkout.
Each uses disposable Obo projects, synthetic conversations and the built-in
prompts. It can consume up to **49 model requests**. Subscription limits
or API charges apply. The API option takes an environment variable name.

```sh
.venv/bin/python -m tests.discovery_trial --codex
.venv/bin/python -m tests.discovery_trial --endpoint https://example.org/v1/chat/completions --model MODEL_ID --secret OBO_API_KEY
```

The [trial](tests/discovery_trial.py) starts at the installed default of
eight turns. The planner trial seeds a ten-request discussion with scripted
local replies so the longer history would affect the last request. Obo runs
its planner, reference comparison and any automatic validation. A separate
project excludes the setup requests from scoring. It compares eight turns with
twelve on separate installer policies, even if the planner declines.
Add `--fixed` for only the 20 installer requests or `--fixed --turns 4`
to compare the default with a shorter window. The scope case places its
rule six turns back. The other histories span twelve turns.

Both settings see the same five tasks twice, reversing their order on the
second pass. The trial seeds each thread separately. It checks an installer
exception, a project without that exception, a different job, a reversal
and an unrelated project. The local key scores the full task. Asking for
missing context can be reasonable yet still leave the task unresolved.

The JSON report lists both answers per case, time and reported tokens.
Precision measures how often the chosen installer was correct. Recall
measures how often the model chose correctly when the policy specified
an installer. Accuracy also credits asking when policy is unknown.
Repeatability measures agreement across passes.

The trial records goal ratings from the key in the disposable project.
Only a supported study with a **Higher goal rate** in Obo's follow-up
qualifies for a limited trial. That requires a baseline miss, ten correct
candidate answers, complete token counts and no time or token warning.
A fixed comparison alone cannot earn that recommendation. These five
cases cannot establish a benefit on real projects or justify changing
the default.

On 29 December 2026 a fixed comparison used Codex CLI 0.180.0 with the
ChatGPT subscription. The runner did not report a model version. The
eight-turn setting asked for context on both versions of the compatibility
job. Twelve turns resolved those four requests without losing a correct
answer. Neither setting changed the installed default.

| History | Correct | Precision | Recall | Repeatability | Total time | Reported tokens |
| --- | --- | --- | --- | --- | --- | --- |
| 8 turns | 6/10 | 100% | 50% | 100% | 57.79 s | 60,495 |
| 12 turns | 10/10 | 100% | 100% | 100% | 66.79 s | 61,250 |

#### Planner-led trial · 29 December 2026

At commit `984a8dd`, Obo measured how many earlier turns reached a
synthetic discussion at each limit from eight through twelve. Only twelve
included the applicable review code. The planner could test that limit or decline.
It chose to test it. This run checks whether Obo can validate a proposed
change. It leaves open how well the planner chooses among alternatives.

Review-code recall rose from 2/4 to 4/4. Both settings answered KEEP on
all four reference requests, scoring 2/4 on the separate CHANGE or KEEP
decision. The citation examples showed repeated corrections but omitted
the current rule. The replies called for checking it before recommending
an edit. The benchmark expects CHANGE on those examples.

The [trial report](docs/trials/2026-12-29-discovery-discussion.json)
records **Supported** on reporting policies and **Higher goal rate** on
installer policies. Each row covers five cases twice. Both settings reached
100% precision and repeatability on both sets. Every gain came from
answering a question where the shorter history led the model to ask for
context. Neither comparison triggered a time or token warning.

| Policy | History | Correct | Recall | Time per request | Reported tokens in total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reporting | 8 turns | 4/10 | 25% | 5.30 s | 62,318 |
| Reporting | 12 turns | 10/10 | 100% | 4.83 s | 63,232 |
| Installer | 8 turns | 6/10 | 50% | 5.74 s | 60,498 |
| Installer | 12 turns | 10/10 | 100% | 5.60 s | 61,244 |

Codex CLI 0.180.0 used the ChatGPT subscription without reporting a model
version. One eight-turn reporting request timed out after 120 seconds.
We manually restored the checkpoint in a fresh disposable project, verified
the request fingerprints and retried that request. The report covers 49
completed requests across 50 attempts. Its 302,490 reported tokens and
279.42 seconds of request time exclude the timeout, whose usage is unknown.

Obo recommended considering a limited trial. The default remains eight
turns. These synthetic cases deliberately place relevant rules near the
history boundary. They cannot show how often that happens in real work.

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
disposable local copy of the [release skill](tests/fixtures/skills/release/SKILL.md) in the Library.
Keep a native session running. Search for `spdx-json`, select the command
and a standing CycloneDX correction, then explicitly approve one real
request. Check that only the format changes. Accept, restart, apply and undo.
Review and apply again before asking a fresh session for an SBOM without
naming a format. Inspect the artifact and the separate vulnerability scan,
link the later turn and record the outcome. Close Obo and confirm that
the original Codex session continues.
