# Recursive self-improvement levels in Obo

Definition and assessment · 31 December 2026

Obo uses the five-level grading standard from Liu and colleagues, [*The Path to Recursive Self-Improving Agents: Foundation, Framework, and Future Directions*](https://www.preprints.org/manuscript/202608.0051). Yu and colleagues apply the same levels to agent harnesses in [*From Harness Optimization to Recursive Self-Improvement: A Survey of Language Model Agents*](https://www.preprints.org/manuscript/202610.2293). Both are preprints. Other papers use the same labels for different scales. For example, [Zhou and colleagues](https://arxiv.org/abs/2609.11873) use L3 for a system that chooses its own experience. In this repository, **L3** always means the definition below.

## The system being graded

Liu and colleagues describe an agent system at step *t* as five components, *x*<sub>*t*</sub> = (*M*, *H*, *D*, *T*, *Imp*). The improvement mechanism produces the next state, *x*<sub>*t*+1</sub> = *Imp*<sub>*t*</sub>(*x*<sub>*t*</sub>), in four stages: Diagnose, Propose, Evaluate and Integrate. The table maps Obo's Discovery onto those components.

| Component | In Obo | Can Obo change it? |
| --- | --- | --- |
| Foundation model *M* | The provider model the operator connects | No |
| Agent harness *H* | Discovery settings, guidance text that reaches one Discovery operation and the scheduled batch size | Yes, within fixed ranges |
| Agent data system *D* | Synthetic reference cases, held-out suites, practice cases, ratings and live audits | Practice cases only |
| Agent trainer *T* | None. Obo never changes model weights | Not applicable |
| Improvement mechanism *Imp* | Self-Improvement: objectives, problem reviews, the planner, the practice case writer and check, comparisons, held-out validation, verdicts and the adoption rules | No |

## The five levels

Liu and colleagues separate the levels by who proposes, applies and validates a change, whether *Imp* can change and whether the improvement transfers across domains. A capability counts only when it works "without per-update human intervention".

| Level | Definition | Obo |
| --- | --- | --- |
| L1 · Manual improvement | Every change goes through an external development and deployment process | — |
| L2 · Assisted improvement | The system proposes changes or provides diagnostic evidence. Humans validate and apply substantive changes | **Compare with model** and **Local checks only**, which applies without a model. Obo proposes and tests changes, and the operator adopts each one |
| L3 · Programmatic self-improvement | The system proposes, applies and validates changes to its operational components. *Imp* remains fixed or externally maintained | The default with a model connected: **Compare and adopt supported changes** |
| L4 · Bounded recursive self-improvement | The system also rewrites its own improvement mechanism, and the changed mechanism produces later improvements | Not permitted |
| L5 · General recursive self-improvement | L4 improvement that transfers across broad and changing domains | Not permitted |

Yu and colleagues summarise L3 as "the loop runs autonomously under a prescribed improvement procedure." They treat a system whose humans approve each production promotion as assisted improvement. They also note that evolving tasks for an optimizer changes the experience it receives, not its level. Practice cases therefore improve Obo's data system, but they do not make Obo L3 alone.

Before this change, Obo proposed and validated its own changes but the operator adopted almost every one. The delegated batch trial was the only exception, and it expired after 30 days. That is L2.

## What fully L3 means for Obo

Obo is **fully L3** when, under one delegation from the operator, all five statements hold for every kind of change Self-Improvement makes. Those are settings, discussion guidance edits, the scheduled batch size and practice cases.

1. **It diagnoses without approval.** Obo ranks objectives from live evidence and requests advisory problem reviews within the operator's priorities and budget.
2. **It proposes without approval.** The planner proposes one bounded setting or one guidance edit for each study. The practice case writer proposes evaluation data for an observed weakness.
3. **It validates without approval.** Synthetic comparisons, practice cases, held-out decisions and batch replays decide whether a change is supported. Practice cases pass a deterministic screen, a blind check and a replay before they count.
4. **It applies and keeps changes without per-change approval.** Obo saves each supported change to the configuration itself, as soon as the study is supported. Later studies start from that configuration, so the change carries into later improvement rounds. There is no probation and no automatic restore. Live problems after an adoption become objectives like any other, and the planner sees the adopted change and how live requests went since. A later study can test the earlier value.
5. **The improvement mechanism stays fixed.** No change Obo can apply reaches the planner, the practice case writer or check, the problem reviewer, the scoring, the held-out suites or the adoption rules.

**Compare and adopt supported changes** is the one delegation. It is the default once a model is connected, so connecting a model without changing the policy grants it. It is not approval of each update. The operator still sets the priorities, the request budget and the allowed ranges, and can restore any adopted change. Yu and colleagues note that fixed outer constraints may remain. Choosing any other experiment policy keeps Obo at L2 by design.

## How Obo meets each requirement

| Requirement | Implementation | Tests |
| --- | --- | --- |
| Diagnose | [Objectives](../obo/evolution.py) and [problem reviews](../obo/problem_review.py). Live results since each adoption reach the [planner](../obo/self_improvement.py) | [Problem review](../tests/test_problem_review.py) and [integration](../tests/test_integration.py) |
| Propose | The [planner](../obo/agent/system-prompts/experiment.md) and the [practice case writer](../obo/agent/system-prompts/practice-case.md) | [Self-Improvement](../tests/test_self_improvement.py) and [practice cases](../tests/test_practice.py) |
| Validate | [Comparisons](../obo/self_improvement.py), [held-out validation](../obo/discussion_validation.py), the [batch audit](../obo/assurance.py) and the [practice case check](../obo/practice.py), which can use a separate check model | [Guidance experiments](../tests/test_guidance_experiments.py), [audit experiments](../tests/test_audit_experiments.py), [batch limits](../tests/test_batches.py) and practice cases |
| Apply and keep | [Adoption](../obo/integration.py). A change must stay within the declared mutable surface and pass the asset integrity request checks. Live Discovery requests read adopted guidance from the saved configuration | [Integration](../tests/test_integration.py) |
| Fixed mechanism | `MUTABLE` in [integration](../obo/integration.py) lists every configuration key an adoption may change. Guidance edits are limited to text that reaches one Discovery operation. The improvement prompts always use the installed text | Integration and practice cases |
| Operator control | The experiment policy in Settings and **Restore earlier configuration** in Experiments | Integration and the Settings window |

## What this does not establish

- **A regression stays in effect until a study fixes it.** Obo never restores a change by itself. A live problem after an adoption waits for Diagnose to rank it and for a study to test a fix. Until then, or until the operator restores the change, live requests use the adopted configuration.
- **Changes can follow each other quickly.** Obo adopts each supported study as soon as it is found. Live problems can then be hard to attribute to one change.
- **Adopted settings can send more text.** A supported setting can raise a limit within Obo's allowed range. Requests can then include more conversation excerpts or earlier turns.
- **The writer, the check and the version under test can share a model.** Their agreement is weaker evidence than an independent label. A wrong key can make a change look supported, and Obo then adopts it. Choosing a separate practice check model in Settings removes this for the blind check only.
- **Synthetic evidence is small.** Passing a study shows that a change handles those cases. It cannot show how often a weakness occurs in real work.
- **Two components never change.** Obo cannot change the foundation model and has no trainer. L3 does not require every component to change.
- **Nobody has measured the benefit.** The [optimizer evaluation](../harnesses/optimizer-evaluation.md) harness compares local checks, operator adoption and autonomous adoption from the same starting point, as the research proposal to [test the optimizer itself](autonomous-improvement-research.md#experiments-worth-running-in-obo) suggests. It has not been run yet. Until it is, L3 describes what Obo may decide, not evidence that those decisions produce better results.

## Why Obo stops at L3

L4 needs a modified improvement mechanism that produces later improvements. Obo excludes every part of *Imp* from what it can change. A guidance edit must reach exactly one Discovery operation, so it cannot reach the planner, the practice case writer, the check or the problem reviewer. Scoring, held-out data and the adoption rules are code. A test checks that no editable file reaches the prompts that decide what changes. Practice cases change the experience the optimizer receives, not the optimizer. The prompts that judge a change always use the installed text, even while a candidate edit is under test.

A self-referential mechanism would also need an independent way to tell a better improver from a more lenient judge. Yu and colleagues make the same point about editable evaluation. Obo has no such check, so it stays at L3.
