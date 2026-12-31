# How extensible is Obo, and what would a greenfield L3 system need?

Research and design recommendation · 31 December 2026 · Obo checkout `cd6916d`

**Obo is a narrow, conservative and auditable L3 system.** It is rigorous about identity, isolation and keeping kinds of evidence apart. It is thin on search space, statistical decisions, rollout and extensibility. Most of its hardcoding sits in two places: the Codex-specific evidence layer, and the detectors, test suites and search space of the improvement mechanism, which are written as Python literals. The first can become plugins with no effect on Obo's level. The second can become plugins only if they load from the installed package and stay outside what Self-Improvement may change.

L3 here means the definition in [Recursive self-improvement levels](recursive-self-improvement.md). This review comes from reading the code and documentation at the checkout above. It did not run the tests.

## How Obo works

Obo has three layers. Only the top one is L3.

| Layer | What it does | Who approves changes |
| --- | --- | --- |
| Evidence | Reads Codex session JSONL in place and builds a SQLite search index. Inventories agent assets such as `AGENTS.md`, `SKILL.md`, prompts and harness files across the project, its worktrees, `~/.codex` and the Library | Nothing changes here |
| Discovery | Obo's own analysis agent. Four operations: scan, assessment, diagnosis and discussion. It finds repeated corrections in Codex history and proposes edits to the operator's agent files | The operator approves every file write. That is L2 at most |
| Self-Improvement | Tunes Discovery itself through Diagnose, Propose, Evaluate and Integrate | Obo adopts supported changes itself under the default policy. This is the L3 loop |

### Runtime

Everything runs in one Python `App` in [app.py](../obo/app.py). The interface calls a single `invoke(action, args)` bridge in [desktop.py](../obo/desktop.py), which accepts only names in its `ACTIONS` allowlist. Every model call goes through one sender function passed to the `App` constructor, which tests replace with a scripted sender. Each module creates its own SQLite tables. There is no background daemon. React timers in [automatic.tsx](../ui/automatic.tsx) and [evaluations.tsx](../ui/evaluations.tsx) drive the loop, so it runs only while the window is open.

### One pass of the L3 loop

1. Roughly every minute, a scheduler timer calls `App.check_discovery`.
2. It works through a fixed list: a due scan, an automatic source review, a scheduled benchmark, a live audit and finally `run_one` in [self_improvement.py](../obo/self_improvement.py).
3. `run_one` takes the first step that applies. It finishes a study already testing, requests a problem review, writes a practice case or starts a study. Starting means a baseline run plus one planner call to `propose`.
4. `advance` replays at most one request per check, within the daily allowance of ten. When the replays finish, `measure` runs and `verdict` in [assurance.py](../obo/assurance.py) decides. Changes that need it go on to a held-out suite.
5. Each improvement cycle starts with `maintain` in [integration.py](../obo/integration.py). Improvement cycles run during local checks, when Evolution opens and when a scheduler check reaches Self-Improvement. `maintain` takes the newest supported study of the exact current configuration and checks it against `MUTABLE` and asset integrity's request checks. It then saves the configuration and records the change in the journal.

### The design rule

Code holds the authority, text is editable and a content digest identifies every version. Anything that decides is Python. The Markdown files are either prompt text or documentation. Each suite, policy, prompt set and implementation has a digest, such as `SUITE`, `POLICY`, `IMPLEMENTATION` and `snapshot()`. Obo compares results only when those identities match.

## How adaptable each component is

| Component | Configurable or data | Hardcoded | Plugin fit |
| --- | --- | --- | --- |
| Model transport ([model.py](../obo/model.py), [codex.py](../obo/codex.py)) | Endpoint, model, the secret's environment variable name. Timeouts and token caps in [model-requests.toml](../obo/agent/model-requests.toml) | Exactly two providers, chosen by `provider == "codex"` checks. Chat Completions format only, one system and one user message, JSON replies, a 64 KiB cap | High and cheap. The sender is already injected |
| Transcript source ([history.py](../obo/history.py), [signals.py](../obo/signals.py), [folders.py](../obo/folders.py)) | None | Codex record types such as `event_msg`, `response_item` and `guardian_review`, and the `CODEX_HOME` sessions folder | High. This is why Obo works only with Codex |
| Asset inventory ([inventory.py](../obo/inventory.py), [configuration.py](../obo/configuration.py), [harness_detection.py](../obo/harness_detection.py)) | Registered harness files and the Library folder | The five asset classes in [guidance.py](../obo/guidance.py). File names such as `AGENTS.md`, `AGENTS.override.md`, `SKILL.md` and `.agents/skills`. Regex runner detection. Folder exclusions | High. Pairs with the transcript source as one adapter per agent ecosystem. Tree-sitter grammars are the only thing [semantics.py](../obo/semantics.py) loads dynamically |
| Prompt text ([agent](../obo/agent)) | All text, `{{include}}` blocks and conditions. Adopted edits are layered on top | The registry in [guidance.py](../obo/guidance.py): `LABELS`, `HARNESSES`, which maps each harness document to its code, `CONDITIONS` and the `DISCOVERY` tuple. A new prompt needs Python | Medium. The text is already swappable. The registry could become a manifest |
| Response contracts ([contracts.py](../obo/contracts.py) and each consumer) | None | Hand-written validators that check structure and meaning, such as whether citations exist, quotes occur and aliases are known | Medium. The structure could be a schema. The meaning checks must stay code |
| Discovery harness ([discovery_harness.py](../obo/discovery_harness.py), [discovery.md](../obo/agent/harnesses/discovery.md)) | Defaults in one TOML block inside the Markdown | `LIMITS`: seven whole-number settings with ranges. `OPERATIONS`: the four operations. The prompt mapping must equal the trusted list, so a document cannot redirect an operation | It is a fixed program with settings, not a pluggable harness. Low on purpose |
| Harnesses in the Library ([harnesses.py](../obo/harnesses.py), [harness_steps.py](../obo/harness_steps.py), [architecture.py](../obo/architecture.py)) | Registered files and step descriptions | These are review targets and evidence. Obo never executes them. Mermaid diagrams with `%%` notes link steps to code but never drive execution | Not runtime extension points, despite the name |
| Diagnose detectors ([improvements.py](../obo/improvements.py), [evolution.py](../obo/evolution.py), [followup.py](../obo/followup.py), [problem_review.py](../obo/problem_review.py), [investigations.py](../obo/investigations.py), [live_audit.py](../obo/live_audit.py)) | The operator's priority order and pauses | One function per signal with fixed thresholds. Examples are two or more misses among 20 requests in 30 days, a slowdown of 1.5 times and 0.1 seconds, three empty scans and batch limits of 6 to 23. Exactly five goals. `save` rejects any other set | High. Every detector produces the same output, an objective with evidence, a goal and a target metric |
| Proposal space ([self_improvement.py](../obo/self_improvement.py)) | None | The fields each operation may change, in `allowed()`. `GUIDANCE_JOBS = ("discussion",)`. A fixed planner reply shape. One change per study | Medium, for maintainers only. It must stay out of the loop's reach |
| Evaluation suites ([benchmark.py](../obo/benchmark.py), [comparison.py](../obo/comparison.py), [assurance.py](../obo/assurance.py), [discussion_validation.py](../obo/discussion_validation.py), [audit_cases.py](../obo/audit_cases.py)) | Only [discovery.json](../obo/evaluation/discovery.json) is a data file | Every other suite is a Python literal. `EVALUATIONS` maps each kind of change to its checks in order. `HELD_OUT` maps each suite to its function, request count and label | High. Those two tables are a registry in all but name |
| Verdict (`verdict` in [assurance.py](../obo/assurance.py), `regressed_metrics` in [comparison.py](../obo/comparison.py)) | None | Any metric that drops means rejection. At least one gain is needed. The target metric must be among the gains. No statistics | Only as a versioned rule fixed in advance. Never changeable by the loop |
| Practice cases ([practice.py](../obo/practice.py)) | The Settings switch and an optional separate check model | Four requests to acquire a case, two tries, two failures, one guard per comparison, four guards kept. `EXPECTS_CHANGE`. A fixed admission process | Medium |
| Integrate ([integration.py](../obo/integration.py)) | The experiment policy | `MUTABLE` and `FIXED` are declarative. At most four guidance edits. A [test](../tests/test_integration.py) checks that nothing the `FIXED` prompts include is editable. Adoption is immediate, with no probation and no automatic restore | The rollout rule could be pluggable. The surface should stay declarative |
| Authority and scheduling ([automatic.py](../obo/automatic.py), `check_discovery` in [app.py](../obo/app.py)) | Mode, the three experiment policies, the daily allowance and the usage reserve | A fixed `if` chain sets the dispatch order. Interface timers are the clock | Medium. Could become a task queue with priorities |

### Why things are hardcoded

- **Safety. Keep it.** The trusted prompt mapping, `MUTABLE` and `FIXED`, editability worked out from which operations a file reaches (`editable` in [discovery_harness.py](../obo/discovery_harness.py)), judge prompts that always use the installed text, scoring in code and approvals bound to a preview token.
- **Convenience. Good plugin candidates.** The provider check, Codex transcript parsing, file name conventions, detector thresholds, suites written as Python literals, the dispatch order and the five goals.
- **Coupling. The real obstacle.** Modules take `app` and reach into `app.db`, `app.config` and `app.stop_scan`. [integration.py](../obo/integration.py) and [self_improvement.py](../obo/self_improvement.py) import each other. Today a plugin means an edit to the core.

### Who may load an extension

For L3 the deciding question is who loads a plugin, not whether one exists.

| Who loads it | Allowed under L3? |
| --- | --- |
| The maintainer, at install time | Yes. It counts as an externally maintained improvement mechanism |
| The operator, through configuration | Yes, if nothing Self-Improvement can change reaches it |
| Self-Improvement, at run time | No. A mechanism that changes itself is L4 |

A plugin system for Obo would therefore need two trust levels. Agent plugins, such as providers, transcript sources, asset locators and new operations, can come from any source the operator trusts. Improvement plugins, such as detectors, suites, verdict rules and rollout rules, should load only from the installed package and stay outside `MUTABLE` by construction.

### Seams worth opening

In order of value for cost:

1. **A provider protocol.** The injected sender already covers most of it.
2. **An ecosystem adapter** that combines a transcript source with an asset locator. This would let Obo work with Claude Code, Cursor and other agents.
3. **Signal detectors**, with their thresholds as settings.
4. **Suites**, with test cases moved into versioned data files with digests.
5. **Kinds of change.** One record per kind would hold its search space, its checks and its adoption checks. Today these are spread across `kind()`, `allowed()` and `EVALUATIONS`.
6. **A rollout policy.**

The interface, persistence and the verdict are not worth making pluggable. Keep one verdict rule and version it.

## A greenfield L3 system

Under the definition Obo uses, an L3 system must do five things without approval for each change. It finds what to improve, generates a change, decides whether the change is better, deploys it and remains unable to change how it judges. Those requirements imply the following interfaces.

```text
# The agent being improved: M, H and D
Model           call(request) -> reply; exact version; capabilities
Artifact        digest of everything that affects behaviour; apply(mutation) -> artifact
MutationSpace   describe(artifact) -> schema; validate(artifact, mutation) -> problems;
                reach(mutation) -> components
Executor        run(artifact, task) -> trace with output, usage, latency and model version
EvidenceSource  stream(since) -> episodes of task, trace and outcomes with provenance

# The improvement mechanism, Imp: fixed and installed only
Diagnoser       episodes, ledger, mandate -> objectives with goal, metric, evidence and count
Proposer        objective, artifact, mutation schema, history -> mutation or decline
Curator         objective -> cases, through an admission protocol (optional, changes D)
Suite           identity; role of search, select or confirm; cases; usage count
Scorer          trace, case -> metrics; deterministic first, calibrated judges second
DecisionRule    paired results, budget used -> verdict with uncertainty; fixed in advance
Promoter        verdict -> rollout through shadow, canary and full, with guardrails
Governor        mandate, budget, permissions, ranges and a stop switch
Ledger          append-only record of proposals, evaluations, decisions and adoptions
Invariant       reach(mutation space) and the components of Imp never overlap
MetaEvaluator   frozen against adaptive Imp from the same start; outside the runtime
```

### What the interfaces must guarantee

- **Comparability.** Every result carries an identity that includes the exact model version. The baseline resets when the model changes.
- **Separate data roles.** Some cases are for searching, others for selecting and others for confirming. Count how often each held-out set has been used, and rotate it before it becomes development data.
- **Paired, repeated runs with uncertainty, and sequential testing.** A loop that keeps testing inflates false wins.
- **Independent judgment.** A deterministic key or a different model scores the change. The proposer never grades itself.
- **Reversible, staged exposure.** A guardrail rollback rule belongs to the fixed mechanism, so it is allowed under L3.
- **Credit assignment.** Test one change at a time, or keep a holdback group.
- **Authority that never grows.** No change can widen permissions, budgets or ranges.
- **Cost in the objective.** Charge what the improvement process spends against what it gains.

Useful but optional: searching several candidates at once with bandits or populations, compound changes, shadow replay of real inputs with consent, replaying recorded episodes under a candidate, and ablations.

## Comparison with Obo

| Ideal interface | Obo | Status and gap |
| --- | --- | --- |
| Artifact and identity | Settings plus a list of guidance edits. `snapshot()` hashes the implementation, prompts and limits | Strong. The model is often only a label such as "Codex subscription", so a silent model change goes unnoticed |
| Mutation space | `MUTABLE`, `LIMITS`, `allowed()`, editability from the include graph and `check_edit` | Strong but small. Explicit, checked and computed from what each file reaches, which few systems do. Seven whole-number settings, one passage of up to 600 characters, discussion only, at most four edits. No compound changes |
| Executor | Discovery replays through `evaluate` in [comparison.py](../obo/comparison.py) | Narrow scope. The L3 loop improves only Obo's own analysis agent. The operator's Codex setup improves only through file writes the operator approves. A greenfield L3 system for coding agents would put that setup in H |
| Model | Two hardcoded transports | Missing. No interface for capabilities or identity |
| Evidence source | Codex JSONL, goal ratings, fix checks, audit labels and corrections | Strong provenance, with model judgments kept apart from user checks. One ecosystem and sparse ratings |
| Diagnoser | Hand-written detectors, five ordered goals, an advisory problem review and cooling periods | Good evidence discipline. Fixed thresholds, fixed goals, no weights, not pluggable |
| Proposer | An LLM planner that proposes one change. It sees up to three earlier results and the live results since recent adoptions | Partial. One greedy candidate. The only exploration rule is to skip what has already been tested |
| Curator | Practice cases with a screen, a blind check, a reproduced weakness, a passing control and regression guards | Strong. Shares the main model unless a check model is set. Few cases |
| Suites with roles | Reference cases for search and selection. Held-out cases the planner never sees | Partial. Held-out sets are fixed Python literals that every study reuses, with no rotation or usage count. [Autonomous improvement](autonomous-improvement-research.md) warns that this turns them into development data. Setting changes have no separate confirmation step |
| Scorer | Deterministic answer keys for precision, recall and repeatability. Five synthetic cases gate the live auditor each UTC month | Strong |
| Decision rule | Strict dominance. Robustness comes only from repeats and reversed order | Missing statistics. With a handful to a dozen cases, one changed answer can decide. For a plain setting change, one gain with no measured drop is enough for support. Nothing corrects for running many studies |
| Promoter | Immediate adoption with no probation, shadow or automatic rollback. The operator can restore | Deliberately simple and documented. A regression stays until a later study fixes it, and quick successive adoptions make results hard to attribute. A fixed guardrail rollback would still be L3 |
| Governor | Priorities, ten scheduled requests a day, a usage reserve, three policies and ranges. The planner cannot raise any of them | Strong. Authority never grows. The allowance counts requests, not cost |
| Ledger | Journal, execution records and studies | Strong. Request bodies are left out for privacy, so a run cannot be replayed exactly |
| Isolation invariant | `FIXED` prompts with the include test, scoring in code and judges that use installed text | Ahead of most systems. The test covers prompt files only. Python code is isolated by convention, and a plugin system would have to preserve that |
| Meta-evaluator | [Optimizer evaluation](../harnesses/optimizer-evaluation.md) is designed | Missing evidence. It has never run, so nothing yet shows that the loop improves results. Obo's own documentation says so |
| Runtime | Interface timers, at most one request per check | Fine for a desktop application. The loop stops whenever the window closes |

## Recommendation

If Obo is refactored for extensibility, this order keeps the L3 guarantees intact.

1. Add the ecosystem adapter and the provider protocol. This is pure refactoring of the agent side and does not affect Obo's level.
2. Move the suites and detector thresholds into versioned data with digests. Count held-out use and plan rotation.
3. Bundle each kind of change into one registry entry with its search space, checks and adoption checks. Load every improvement plugin from the installed package only, and keep all of them outside `MUTABLE`.
4. Run the [optimizer evaluation](../harnesses/optimizer-evaluation.md) before widening the search space. A bigger space is worth building only once the current loop is shown to help.

The [extension architecture specification](extensibility-specification.md) turns the first three steps into interfaces, invariants and delivery phases.
