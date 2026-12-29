# Continuous improvement

Review the active project locally at startup, on project changes and every
five minutes while Obo is open. Check again when Overview or Evolution opens. A dialog
defers the periodic check. This harness runs even with manual discovery
and no model connection.

```mermaid
flowchart TD
    tick[Check active project] --> assets[Inspect asset integrity]
    tick --> recent[Check recent Discovery outcomes]
    tick --> history[Measure discussion history use]
    tick --> synthetic[Compare synthetic request context]
    tick --> scores[Read existing evaluation results]
    tick --> batches[Check for a scan backlog]
    assets --> overview[Show evidence in Overview]
    recent --> review[Prepare suggestions]
    synthetic --> review
    scores --> review
    batches --> review
    review --> overview
    review --> plan[Rank objectives under the current mandate]
    history --> plan
    tick --> audits[Read completed live audits]
    audits --> plan
    %% code audits live_audit.py#panel
    %% Data audits Use local audit labels and linked decisions. Keep human ratings separate.
    %% Constraints audits Only a separate scheduled request with audit permission can send a sample to the reviewer.
    plan --> assess[Compare priorities and measured outcomes]
    plan --> study[Prepare Discovery experiments]
    %% asset study self-improvement.md
    audits --> follow[Check live results after each change]
    follow --> plan
    follow --> journal[Record changes in Evolution]
    assess --> journal
    %% asset assets integrity.md
    %% code recent improvements.py#live_checks
    %% code history improvements.py#discussion_usage
    %% Data history Use the last 20 completed discussion requests in 30 days under the same configuration. Count extra turns that fit and show ratings for affected requests. Keep missing measurements separate.
    %% Constraints history Require at least one affected request before automatically exploring longer history. Extra context alone cannot establish a gain.
    %% code synthetic improvements.py#context_checks
    %% code review improvements.py#review
    %% code plan evolution.py#observe
    %% code assess evolution.py#assess
    %% code follow followup.py#observe
    %% code journal journal.py#record
    %% Data recent Use up to 20 comparable requests per operation in the last 30 days. Flag two or more missed goals or failures.
    %% Constraints synthetic Use synthetic inputs and build requests in memory. Never send a request.
    %% Constraints review Leave settings, permissions and project files unchanged.
    %% Constraints plan Prioritise pending evaluations only within the existing schedule. Keep independent checks and rollout permissions intact.
    %% Data follow Compare each affected operation under the exact settings or trial with its earlier requests. Keep unrated goals and missing usage unknown.
    %% Constraints follow Report linked corrections and recurrences without inferring cause. Never change rollout authority.
    %% State journal Record objective transitions and assessments locally for the project and history folder. Omit request and reply bodies.
    %% State overview Replace previous suggestions on each check. A suggestion is not proof that a change improves accuracy.
```

Review a proposed setting against its current value. Additional model
benchmarks use the project's separate schedule or a manual preview.

With audit permission the scheduler runs the
[Discovery auditor](../system-prompts/discovery-audit.md) in a separate
request after checking its judgments on five synthetic cases. An audit can
motivate a study with a defect flag and a linked correction, recurrence or missed
goal. A human success rating overrides the flag for planning. Trial results
stay separate. The reviewer cannot grade an experiment or authorise a rollout.

For an adopted audit study, check the same operation and defect type for
30 days. Reopen the investigation under the current mandate only when a
later audit has supporting evidence. Exclude trials and stop at the next
adoption. A repeat flag cannot restore or deploy settings.
