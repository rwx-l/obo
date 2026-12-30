# Optimizer evaluation

Use this harness before claiming that Self-Improvement makes Discovery better.
Run it again after changing the planner, the practice case writer or check,
scoring, held-out cases, the adoption rules or the connected model. It tests
the improvement mechanism, which Obo itself never changes.

Self-Improvement's own checks decide whether one change is supported. They
cannot show that adopting supported changes, with or without the operator,
improves later work. This harness compares three copies of the same starting
project under identical evidence and budgets.

```mermaid
flowchart TD
    start[Freeze one starting project] --> unchanged[Run with Local checks only]
    start --> offered[Run with Compare with model]
    start --> delegated[Run with Compare and adopt supported changes]
    unchanged --> score[Score later work with a separate evaluator]
    offered --> score
    delegated --> score
    score --> repeat[Repeat with other task orders]
    repeat --> report[Report differences that hold across orders]
    %% note start Use a disposable synthetic project, as tests/discovery_trial.py does. Never use a real history folder.
    %% Constraints start Give every copy the same conversations, ratings, model, daily request limit and number of scheduler checks.
    %% note offered Record each offer, the decision and how long it waited. A scripted operator must be stated in the report.
    %% note delegated Adoption is the default with a model. Leave the rest of Settings unchanged.
    %% note score tests/discovery_trial.py scores fresh discussions with answer keys that Self-Improvement never sees.
    %% Constraints score Keep the evaluator's cases out of every comparison, practice case and planner request.
    %% Failures report Describe a single order or a gain within run-to-run variation as inconclusive.
```

## Procedure

1. Build the starting project once. Copy it three times before any
   scheduler check runs, so every arm starts from the same configuration.
2. Feed each copy the same sequence of synthetic conversations and ratings.
   Use at least three different orders of the same sequence.
3. Run the same number of scheduler checks in each copy. The daily request
   limit stops each arm at the same budget.
4. After the last check, score each copy with the separate evaluator. Run
   `.venv/bin/python -m tests.discovery_trial --help` to see its options.
   It uses up to 49 model requests per run, so confirm the cost first.
5. Record the configuration each arm ended with, its adoptions and restores,
   the requests and tokens it spent and the evaluator's scores.

## Report

For each arm and order, give the final configuration, the adoptions, the
evaluator's accuracy, and the requests and tokens used. For the offered arm,
also give the time each offer waited.

A difference counts only when it has the same sign in every order. Delegated
adoption earns its place as the default when it matches or beats the offered
arm without more evaluator regressions. If the unchanged arm scores best, the
improvement mechanism is making Discovery worse and needs a fix.

Separate measured results from untested states. A run with one model says
nothing about another. Repeat it after a model change.
