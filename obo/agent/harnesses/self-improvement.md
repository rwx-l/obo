# Self-Improvement

Run local comparisons for Discovery objectives. When authorised, test one
bounded setting at a time with synthetic requests. The proposer cannot
choose the answer keys, scores or release policy.

```mermaid
flowchart TD
    evidence[Read active objectives] --> probe[Compare local alternatives]
    probe --> propose[Propose one experiment]
    propose --> replay[Replay both versions]
    replay --> verify[Check measured benefit]
    replay --> cases[Check an audit defect and its control]
    cases --> verify
    verify --> record[Record outcome]
    verify --> pilot[Check delegated scan trial]
    record --> review[Review live evidence]
    %% code evidence self_improvement.py#observe
    %% code probe self_improvement.py#probe
    %% asset propose ../system-prompts/experiment.md
    %% code replay self_improvement.py#run_one
    %% code cases audit_cases.py#passes
    %% code verify self_improvement.py#measure
    %% code record journal.py#record
    %% code pilot pilot.py#decide
    %% asset review ../skills/review-discovery-experiment/SKILL.md
    %% Constraints propose Send aggregate diagnostics and settings only. No conversations, credentials or answer keys.
    %% Constraints replay Use the scheduled request budget and stop on errors.
    %% Data cases Select built-in examples by operation and corroborated defect type. Keep the answer keys local.
    %% Constraints cases Require a changed target request, a failed case that now passes, a passing control and no measured regression.
    %% State record Keep the hypothesis, comparison and decision for the active project and history folder.
```
