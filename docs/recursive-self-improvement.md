# Recursive self-improvement levels in Obo

Definition and assessment · 30 December 2026

Obo uses the five autonomy levels from [Zhou and colleagues, *The Last AI Built by Humans: Toward Genuine Recursive Self-Improvement*](https://arxiv.org/abs/2609.11873). A level names which decisions about improvement the system makes for itself. Each level adds one decision to the level below. Other papers use the same labels for different scales. [RSI4S-Bench](https://arxiv.org/abs/2612.10785) uses L3 for a meta-agent that revises a task agent without changing itself. [FrontierRSI](https://www.abundant.ai/research/frontier-rsi) uses L3 for a model improving itself. In this repository, **L3** always means the definition below.

## The five levels

| Level | The system decides | Fixed outside the system | Obo today |
| --- | --- | --- | --- |
| L1 · Improvement execution | How to carry out an update someone specified | What to improve, how, and what counts as success | Writes an approved review. Applies a delegated batch size |
| L2 · Improvement strategy | Where the weakness is and how to address it | The objective, the task boundary and the evaluation criteria | Ranks objectives from evidence. The planner proposes one bounded setting, one discussion edit or a decline |
| L3 · Experience acquisition | Also, what experience the next improvement round needs | The objective and the evaluation and release rules | Writes, checks, keeps and selects practice cases for each observed quality weakness |
| L4 · Environment adaptation | Changes to persistent state, driven by deployment, under external acceptance rules | The acceptance and governance rules | Only the delegated batch trial. The operator adopts every other change |
| L5 · Recursive inheritance | Changes to the mechanism that governs later improvement, such as the improver or verifier | Nothing below the operator | Not permitted. No editable target reaches the planner, writer, check or scoring |

The paper's definition of L3 is short. **The system also determines the experience needed for its next improvement round.** Its examples generate practice tasks aimed at observed weak skills, schedule a curriculum from measured performance and keep what they learn across rounds. The paper also warns that generated experience needs a reliable verifier before it is retained. Otherwise a system can learn to satisfy its own tests.

## What fully L3 means for Obo

Obo is **fully L3** when every statement below holds for each Discovery operation that Self-Improvement studies for quality. Those are scan, assessment, diagnosis and discussion.

1. **It writes experience aimed at the weakness.** For a corroborated audit defect, repeated missed goals or a suspected missed correction in empty scans, Obo writes a synthetic case that should expose the problem. A contrasting control comes with it. Blanket reporting or blanket suppression then fails one of the two.
2. **It verifies that experience before using it.** A pair enters a comparison only after it passes three checks. Deterministic rules come first. Then a blind check must reach the same decisions. Finally the current version must fail the case and pass the control.
3. **It chooses what each comparison replays.** Obo reuses an open case for a weakness before writing a new one. It rotates one solved case through later comparisons as a regression guard. It stops writing for a weakness after two unsuccessful attempts under one configuration. Earlier outcomes reach the writer, so a case the current version already handles leads to a harder one.
4. **It keeps that experience across rounds.** Cases survive restarts and later studies. A solved case becomes a regression guard. A case that two comparisons fail to solve retires. Four guards per operation are kept.
5. **The L2 boundary still holds.** The operator sets the priorities, permissions, budget and adoption. The fixed reference cases, held-out suites and scoring rules stay outside the loop. A practice case can add a requirement to a comparison. It cannot replace a fixed or held-out check, relax a rule or approve a change.

Cost, speed and request failures do not depend on whether a decision was correct. For those objectives the relevant experience is later live requests. Obo already chooses to wait for that evidence: three later requests after a failure and five later scans after a slowdown. Practice cases do not apply to them.

## How Obo meets each requirement

| Requirement | Implementation | Tests |
| --- | --- | --- |
| Targeted experience | [Practice case writer](../obo/agent/system-prompts/practice-case.md), its [design rules](../obo/agent/instructions/practice-design.md) and the [scheduler step](../obo/practice.py) that runs before the planner | [Audit weakness](../tests/test_practice.py) and discussion guidance cases |
| Verification | Deterministic screening, the blind [practice case check](../obo/agent/system-prompts/practice-check.md) and replay on the current version | Disputed key, unreproduced case and screening tests |
| Every operation | Replay through each operation's own request and validator | One test per operation |
| Selection | Reuse of open cases, guard rotation and bounded acquisition | Acquisition bounds and reuse |
| Retention | Results per study, mastery, retirement and the guard limit | Retirement, rotation and adoption |
| Fixed evaluation | The planner can never edit the writer or the check. A practice target adds controls to the existing verdict. Discussion edits still need held-out decisions | Protection test and the guidance edit case |
| Operator control | **Write practice cases** in Settings and **Retire** in Experiments | Settings and Experiments window test |

## What this does not establish

- **The writer, the check and the current version can share a model.** Agreement between them is weaker evidence than an independent label. A wrong key can stop a good change. As the target of a comparison it could also credit a wrong one. For discussion, held-out decisions still have to improve. For other operations, the operator still decides adoption, and live follow-up can reopen the case.
- **A practice case is small and synthetic.** Passing one shows that a change handles that case. It cannot show how often the weakness occurs in real work or whether the change helped there.
- **Nobody has yet measured the benefit of choosing experience.** The research proposal to [test the optimizer itself](autonomous-improvement-research.md#experiments-worth-running-in-obo) would compare practice-led studies with fixed-suite studies from the same starting point. Until then, L3 describes what Obo decides, not evidence that those decisions produce better changes.

## Why Obo stops at L3

Under L4, deployment interaction could revise persistent settings without the operator. Obo does this only for the [delegated batch trial](../README.md#try-a-scheduled-scan-improvement), which has fixed bounds, a 30-day expiry and automatic rollback.

Under L5, Obo could revise the parts that judge its own improvements. Guidance edits are limited to text that reaches a single Discovery operation. That excludes the planner, the practice case writer, the check and every scoring rule. The writer and the check always use the installed text, even while a candidate edit is under test.
