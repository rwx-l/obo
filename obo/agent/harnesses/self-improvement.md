# Self-Improvement

Run local comparisons for Discovery objectives. When authorised, test one
bounded setting or one discussion guidance edit at a time with synthetic
requests. The proposer cannot choose the answer keys, scores or release policy.

```mermaid
flowchart TD
    evidence[Read active objectives] --> probe[Compare local alternatives]
    evidence --> signals[Check for problems outside setting comparisons]
    signals --> advice[Suggest a cause, fix and check]
    advice --> history[Save an unverified review in Evolution]
    history --> own[Follow the reviewed problem]
    own --> observed[Check subsequent requests and linked tests]
    own --> original[Optionally recheck original empty scans]
    own --> synthetic[Check a known correction and a no-change control]
    original --> synthetic
    synthetic --> decision[Evaluate evidence and earlier attempts]
    decision --> propose
    decision --> wait[Record a blocker or wait for evidence]
    observed --> wait
    record --> approval[Require approval for a supported setting]
    approval --> observed
    %% code own investigations.py#follow
    %% code observed investigations.py#monitor
    %% code original investigations.py#recheck
    %% code synthetic investigations.py#run_one
    %% code decision investigations.py#scan_next
    %% code approval investigations.py#adopted
    %% code wait investigations.py#save
    %% Constraints original Require separate project permission. Only resend unchanged excerpts from the original unrated scans. Keep existing ratings and results intact.
    %% Constraints decision Never infer live success from a synthetic score. Limit each empty-scan investigation to two comparison attempts.
    %% State own Remember the original evidence across restarts and record decisions in History. Respect paused priorities.
    %% code signals problem_review.py#prepare
    %% asset advice ../system-prompts/problem-review.md
    %% code history problem_review.py#run_one
    %% Data signals Look for repeated corrections, request failures, missed discussion goals, slower scans or three unrated scans with no findings.
    %% Constraints advice Use aggregate measurements only. A review may suggest a check alone. Never change settings or start a trial.
    %% State history Keep the evidence and suggestion together. Reuse matching reviews. Wait seven days before reviewing changed evidence for the same objective.
    probe --> propose[Propose one experiment]
    probe --> diagnose[Measure current discussion guidance]
    advice --> diagnose
    diagnose --> propose
    verify --> decisions[Check an edit on held-out decisions]
    decisions --> record
    record --> apply[Offer a checked Library edit]
    %% code diagnose self_improvement.py#start
    %% Data diagnose Run the discussion reference cases under the current guidance. The same replies become the measured baseline.
    %% Constraints diagnose Only discussion objectives without a context probe. Wait for a pending advisory review. Show the planner reference failures and the editable text, never held-out cases.
    %% code decisions discussion_validation.py#validate_decisions
    %% Data decisions Replay four reserved decisions twice on each version. Reverse the decision and version order on the second pass.
    %% Constraints decisions Require a gain, eight correct candidate answers, no new false positives and acceptable time and token use.
    %% code apply self_improvement.py#adoption
    %% Constraints apply Require a supported edit, the current configuration and an Obo checkout holding the tested text. The operator saves the diff. Live requests change once Obo loads the saved copy.
    propose --> replay[Replay both versions]
    replay --> verify[Check measured benefit]
    replay --> cases[Check an audit defect and its control]
    cases --> verify
    verify --> record[Record outcome]
    verify --> confirm[Validate a discussion gain]
    confirm --> record
    verify --> pilot[Check delegated scan trial]
    record --> review[Review live evidence]
    record --> consent[Offer a discussion trial]
    consent --> monitor[Monitor longer requests]
    monitor --> review
    %% code evidence self_improvement.py#observe
    %% code probe self_improvement.py#probe
    %% asset propose ../system-prompts/experiment.md
    %% code replay self_improvement.py#run_one
    %% code cases audit_cases.py#passes
    %% code verify self_improvement.py#measure
    %% code confirm discussion_validation.py#validate
    %% code record journal.py#record
    %% code pilot pilot.py#decide
    %% code consent history_trial.py#decide
    %% code monitor history_trial.py#maintain
    %% Constraints consent Require a supported eight to twelve turn study, current affected requests and explicit approval for this project. Keep the saved setting unchanged.
    %% Data monitor Compare only affected requests. Stop after ten longer requests or 30 days. Stop sooner on withdrawal, configuration change, failure, missed goal, correction, recurrence or excessive usage.
    %% asset review ../skills/review-discovery-experiment/SKILL.md
    %% Constraints propose Send aggregate diagnostics, settings and synthetic reference results only. No conversations, credentials or held-out answer keys. Edit only text that reaches one operation alone. Keep includes and the response format fixed.
    %% Constraints replay Use the scheduled request budget and stop on errors.
    %% Data cases Select built-in examples by operation and corroborated defect type. Keep the answer keys local.
    %% Constraints cases Require a changed target request, a failed case that now passes, a passing control and no measured regression.
    %% Data confirm Replay five reserved policy decisions twice on each setting. Reverse the decision and setting order on the second pass. Keep answers and keys out of planner requests.
    %% Constraints confirm Require higher accuracy, ten correct candidate answers, complete token counts and acceptable time and token use. Leave adoption to the operator.
    %% State record Keep the hypothesis, comparison and decision for the active project and history folder.
```
