# Self-Improvement

Improve Discovery under the operator's mandate in four stages: Diagnose,
Propose, Evaluate and Integrate. Every kind of change passes all four. Only
Discovery settings and guidance that reaches one Discovery operation can
change. The planner, the practice case writer and check, the problem review,
scoring, held-out cases and the adoption rules always run as installed.

Diagnose runs locally at startup, on project changes, every five minutes
while Obo is open and when Evolution opens. A dialog defers the periodic
check. It runs even with manual discovery and no model connection. The other
stages need a model and an experiment policy other than **Local checks only**.

## Diagnose

Find problems and rank them as objectives. Diagnose never sends a
conversation, changes a setting or adopts a change. Live problems after an
adoption are ordinary evidence. They open an objective, and the next study
can test a fix, including the earlier value.

```mermaid
flowchart TD
    %% title Diagnose
    tick[Check active project] --> assets[Inspect asset integrity]
    tick --> recent[Check recent Discovery outcomes]
    tick --> history[Measure discussion history use]
    tick --> synthetic[Compare synthetic request context]
    tick --> scores[Read existing evaluation results]
    tick --> batches[Check for scans that left exchanges waiting]
    tick --> audits[Read completed live audits]
    assets --> overview[Show evidence in Evolution]
    recent --> review[Prepare suggestions]
    synthetic --> review
    scores --> review
    batches --> review
    review --> overview
    review --> plan[Rank objectives under the current mandate]
    history --> plan
    audits --> plan
    audits --> follow[Check live results after each change]
    follow --> plan
    follow --> journal[Record changes in History]
    plan --> assess[Compare priorities and measured outcomes]
    assess --> journal
    plan --> signals[Check for problems outside setting comparisons]
    signals --> advice[Suggest a cause, fix and check]
    advice --> saved[Save an unverified review in Evolution]
    saved --> own[Follow the reviewed problem]
    own --> observed[Check subsequent requests and linked tests]
    own --> original[Optionally recheck original empty scans]
    %% asset assets integrity.md
    %% code recent improvements.py#live_checks
    %% Data recent Use up to 20 comparable requests per operation in the last 30 days under the current configuration. Flag two or more missed goals or failures.
    %% code history improvements.py#discussion_usage
    %% Data history Use the last 20 completed discussion requests in 30 days under the same configuration. Count extra turns that fit and show ratings for affected requests. Keep missing measurements separate.
    %% Constraints history Require at least one affected request before automatically exploring longer history. Extra context alone cannot establish a gain.
    %% code synthetic improvements.py#context_checks
    %% Constraints synthetic Use synthetic inputs and build requests in memory. Never send a request.
    %% code batches improvements.py#batch_signal
    %% Data batches Use complete scheduled scans at the current limit in the last 30 days. Suggest a larger batch when at least two exist and one left exchanges waiting.
    %% code review improvements.py#review
    %% Constraints review Leave settings, permissions and project files unchanged.
    %% State overview Replace previous suggestions on each check. A suggestion is not proof that a change improves accuracy.
    %% code audits live_audit.py#panel
    %% Data audits Use local audit labels and linked decisions. Keep human ratings separate.
    %% Constraints audits Only a separate scheduled request with audit permission can send a sample to the reviewer.
    %% code plan evolution.py#observe
    %% Constraints plan Prioritise pending evaluations only within the existing schedule. Keep independent checks and the experiment policy intact.
    %% code follow followup.py#observe
    %% Data follow Compare each changed operation under the exact configuration with its earlier requests. Keep unrated goals and missing usage unknown.
    %% Constraints follow Report linked corrections and recurrences without inferring cause. A live problem opens an objective. It never restores a change.
    %% code assess evolution.py#assess
    %% code journal journal.py#record
    %% State journal Record objective transitions and assessments locally for the project and history folder. Omit request and reply bodies.
    %% code signals problem_review.py#prepare
    %% Data signals Look for repeated corrections, request failures, missed discussion goals, slower scans or three unrated scans with no findings.
    %% asset advice ../system-prompts/problem-review.md
    %% Constraints advice Use aggregate measurements only. A review may suggest a check alone. Never change settings or start a comparison.
    %% code saved problem_review.py#run_one
    %% State saved Keep the evidence and suggestion together. Reuse matching reviews. Wait seven days before reviewing changed evidence for the same objective.
    %% code own investigations.py#follow
    %% State own Remember the original evidence across restarts and record decisions in History. Respect paused priorities.
    %% code observed investigations.py#monitor
    %% code original investigations.py#recheck
    %% Constraints original Require separate project permission. Only resend unchanged excerpts from the original unrated scans. Keep existing ratings and results intact.
```

With audit permission the scheduler runs the
[Discovery auditor](../system-prompts/discovery-audit.md) in a separate
request after checking its judgments on five synthetic cases. An audit can
motivate a study with a defect flag and a linked correction, recurrence or
missed goal. A human success rating overrides the flag for planning. The
auditor cannot grade an experiment or adopt a change.

For an adopted audit study, check the same operation and defect type for
30 days. Reopen the investigation under the current mandate only when a
later audit has supporting evidence. Stop at the next adoption. A repeat
flag cannot restore or adopt settings.

## Propose

Turn the highest open objective into one candidate change. Write evaluation
data first when the weakness needs it.

```mermaid
flowchart TD
    %% title Propose
    objective[Take the next objective] --> probe[Compare local alternatives]
    objective --> practice[Write a practice case for the weakness]
    objective --> diagnose[Measure current discussion guidance]
    objective --> adopted[Read live results since recent adoptions]
    objective --> prior[Read earlier attempts]
    practice --> vet[Check the case blind and on the current version]
    vet --> keep[Keep cases and choose which to replay]
    keep --> propose[Propose one change]
    probe --> propose
    diagnose --> propose
    adopted --> propose
    prior --> propose
    %% code objective self_improvement.py#observe
    %% Constraints objective Only with a model and an experiment policy. Follow the mandate's priorities. Finish a started study before opening another.
    %% code probe self_improvement.py#probe
    %% Data probe Measure each allowed value on synthetic fixtures. These measurements establish feasibility, not benefit.
    %% code practice practice.py#run_one
    %% asset practice ../system-prompts/practice-case.md
    %% Data practice Send the operation, defect type, counts, any advisory review and earlier practice outcomes. No conversations, held-out cases or answer keys.
    %% Constraints practice One case and one contrasting control per study. Reuse an open case first. Stop after two unsuccessful attempts for a weakness under one configuration.
    %% code vet practice.py#acquire
    %% asset vet ../system-prompts/practice-check.md
    %% Constraints vet Reject equal decisions, the wrong side for the defect, wording from fixed or held-out cases and any key the blind check disputes. Admit only when the current version fails the case and passes the control. Use the check model when one is set.
    %% code keep practice.py#select
    %% State keep Keep an open case until a comparison solves it or two comparisons fail. A solved case becomes a regression guard. Keep four guards per operation. The operator can retire any case.
    %% Constraints keep A practice case can add a requirement to a comparison. It never replaces fixed or held-out checks or changes scoring, budgets or approval.
    %% code diagnose self_improvement.py#start
    %% Data diagnose Run the discussion reference cases under the current guidance. The same replies become the measured baseline.
    %% Constraints diagnose Only discussion objectives without a context probe. Wait for a pending advisory review. Show the planner reference failures and the editable text, never held-out cases.
    %% code adopted integration.py#recent
    %% Data adopted Send up to three adopted changes to this operation that are still in effect, with counts of live requests, met and missed goals, failures and corrections since.
    %% code prior self_improvement.py#experience
    %% Constraints prior Send structured outcomes of the last three attempts only. Skip a change already tested on the same configuration.
    %% code propose self_improvement.py#propose
    %% asset propose ../system-prompts/experiment.md
    %% Constraints propose Send aggregate diagnostics, settings and synthetic reference results only. No conversations, credentials or held-out answer keys. Set one allowed limit, or edit only text that reaches one operation alone. Keep includes and the response format fixed.
```

## Evaluate

Decide whether the candidate is supported. Each kind of change has a fixed
list of checks, and every kind ends in the same verdicts.

| Change | Checks in order |
| --- | --- |
| Setting | Reference comparison |
| Discussion setting | Reference comparison, then held-out policies |
| Guidance edit | Reference comparison, then held-out decisions |
| Batch limit | Held-out scan replay |

```mermaid
flowchart TD
    %% title Evaluate
    kind[Choose the checks for this kind of change] --> replay[Replay both versions]
    kind --> batch[Replay larger batches on held-out scans]
    kind --> empty[Check a known correction and a no-change control]
    replay --> cases[Check an audit defect and its control]
    replay --> practice[Score admitted practice cases]
    replay --> verify[Check measured benefit]
    cases --> verify
    practice --> verify
    verify --> policies[Validate a discussion setting on held-out policies]
    verify --> decisions[Check an edit on held-out decisions]
    verify --> verdict[Record the verdict]
    policies --> verdict
    decisions --> verdict
    batch --> verdict
    empty --> attempts[Evaluate evidence and earlier attempts]
    attempts --> verdict
    verdict --> review[Review a study]
    %% code kind self_improvement.py#advance
    %% Data kind A setting needs the reference comparison. A discussion setting also needs held-out policies, a guidance edit held-out decisions and a batch limit only held-out scans.
    %% code replay self_improvement.py#run_one
    %% Constraints replay Use the scheduled request budget and stop on errors.
    %% code cases audit_cases.py#passes
    %% Data cases Select built-in examples by operation and corroborated defect type. Keep the answer keys local.
    %% Constraints cases Require a changed target request, a failed case that now passes, a passing control and no measured regression.
    %% code practice practice.py#score
    %% Constraints practice Replay the frozen selection on both versions. The candidate must pass the case and its control.
    %% code verify self_improvement.py#measure
    %% Constraints verify Require a measured gain on the target without a regression. Never infer live success from a synthetic score.
    %% code policies discussion_validation.py#validate
    %% Data policies Replay five reserved policy decisions twice on each setting. Reverse the decision and setting order on the second pass. Keep answers and keys out of planner requests.
    %% Constraints policies Require higher accuracy, ten correct candidate answers, complete token counts and acceptable time and token use.
    %% code decisions discussion_validation.py#validate_decisions
    %% Data decisions Replay four reserved decisions twice on each version. Reverse the decision and version order on the second pass.
    %% Constraints decisions Require a gain, eight correct candidate answers, no new false positives and acceptable time and token use.
    %% code batch assurance.py#audit
    %% Data batch Replay reference and held-out scans at the larger limit, in both orders, against the current limit.
    %% Constraints batch Require exact answer keys, fewer requests in every replay and total time within 125% of the current limit.
    %% code empty investigations.py#run_one
    %% code attempts investigations.py#scan_next
    %% Constraints attempts Limit each empty-scan investigation to two comparison attempts.
    %% code verdict self_improvement.py#persist
    %% State verdict Keep the hypothesis, comparison and decision for the active project and history folder.
    %% asset review ../skills/review-discovery-experiment/SKILL.md
```

## Integrate

Save a supported change so later studies start from it. With **Compare and
adopt supported changes**, the default with a model, Obo adopts it without
asking. With **Compare with model**, Obo offers it and the operator adopts
it. Both paths run the same checks. There is no probation and no automatic
restore. Diagnose watches the requests that follow.

```mermaid
flowchart TD
    %% title Integrate
    supported[Find supported studies of the current configuration] --> bounds[Check the change stays within Discovery settings and guidance]
    bounds --> contracts[Check request contracts with the edit applied]
    contracts --> adopt[Adopt the change when delegated]
    contracts --> offer[Offer the change for adoption]
    offer --> approve[Adopt an offered change]
    adopt --> save[Save the configuration]
    approve --> save
    save --> record[Record the adoption in History]
    save --> restore[Restore the earlier configuration on request]
    %% code supported integration.py#candidates
    %% Constraints supported Use only studies of the exact current configuration. Hold at most four guidance edits.
    %% code bounds integration.py#within
    %% Constraints bounds Change only bounded Discovery settings and text that reaches one Discovery operation alone. Never the planner, the practice case writer or check, the problem review, scoring or these rules.
    %% code contracts integration.py#contracts
    %% Failures contracts Record the study as not adopted when a check fails.
    %% code adopt integration.py#maintain
    %% Constraints adopt Only under the delegated adoption policy. Adopt one study per check.
    %% code offer integration.py#panel
    %% code approve integration.py#approve
    %% code save integration.py#adopt
    %% State save Live Discovery requests use the saved configuration. Later studies start from it.
    %% code record journal.py#record
    %% code restore integration.py#restore
    %% Constraints restore Only the operator restores. Later changes to other values stay. Edits tested on top of a removed edit go with it.
```

An operator who maintains an Obo checkout can also save a supported guidance
edit into that checkout's files. Obo then reads it as installed text, and the
project drops its copy of the edit.
