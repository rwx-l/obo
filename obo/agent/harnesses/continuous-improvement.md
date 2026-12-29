# Continuous improvement

Review the active project locally at startup, on project changes and every
five minutes while Obo is open. Check again when Overview opens. A dialog
defers the periodic check. This harness runs even with manual discovery
and no model connection.

```mermaid
flowchart TD
    tick[Check active project] --> assets[Inspect asset integrity]
    tick --> recent[Check recent Discovery outcomes]
    tick --> synthetic[Compare synthetic request context]
    tick --> scores[Read existing evaluation results]
    tick --> batches[Check for a scan backlog]
    assets --> overview[Show evidence in Overview]
    recent --> review[Prepare suggestions]
    synthetic --> review
    scores --> review
    batches --> review
    review --> overview
    %% asset assets integrity.md
    %% code recent improvements.py#live_checks
    %% code synthetic improvements.py#context_checks
    %% code review improvements.py#review
    %% Data recent Use up to 20 comparable requests per operation in the last 30 days. Flag two or more missed goals or failures.
    %% Constraints synthetic Use synthetic inputs and build requests in memory. Never send a request.
    %% Constraints review Leave settings, permissions and project files unchanged.
    %% State overview Replace previous suggestions on each check. A suggestion is not proof that a change improves accuracy.
```

Review a proposed setting against its current value. Additional model
benchmarks use the project's separate schedule or a manual preview.
