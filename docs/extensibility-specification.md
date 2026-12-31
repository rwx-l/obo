# Obo extension architecture specification

**Proposed · 31 December 2026 · base `ae03fdc` · nothing in this document has shipped**

**Obo gains two kinds of extension, and Self-Improvement can reach neither.** Agent extensions connect Obo to other model providers and other coding agents. Improvement extensions turn the detectors, suites, kinds of change and rollout rule of Self-Improvement into registered, versioned entries. Obo stays at L3 as defined in [Recursive self-improvement levels](recursive-self-improvement.md). The improvement mechanism stays fixed or externally maintained, and no adoption can load, remove or configure an extension.

This specification turns the recommendation in the [extensibility research](extensibility-research.md) into interfaces, rules and acceptance tests. Statements about current behaviour cite the code at the base commit. Where the research left a choice open, this document makes one. The choices that need more evidence are listed under [open questions](#14-open-questions).

## Contents

1. [Goals and scope](#1-goals-and-scope)
2. [Terms](#2-terms)
3. [Trust levels and loading](#3-trust-levels-and-loading)
4. [Provider](#4-provider)
5. [Ecosystem adapter](#5-ecosystem-adapter)
6. [Detectors](#6-detectors)
7. [Suites](#7-suites)
8. [Kinds of change](#8-kinds-of-change)
9. [Rollout and the verdict](#9-rollout-and-the-verdict)
10. [Context and coupling](#10-context-and-coupling)
11. [Identity and migration](#11-identity-and-migration)
12. [Invariants and their tests](#12-invariants-and-their-tests)
13. [Delivery phases](#13-delivery-phases)
14. [Open questions](#14-open-questions)

## 1. Goals and scope

| Goal | Done when |
| --- | --- |
| **G1 · Other coding agents** | Supporting an agent other than Codex takes one ecosystem adapter and no edit to Discovery, Self-Improvement or the interface |
| **G2 · Other providers** | Supporting a new transport takes one provider. No module outside the providers tests which provider is connected |
| **G3 · Declarative improvement inputs** | Detector thresholds and suites are versioned data. Each kind of change is one registry entry. Every result records which versions produced it |
| **G4 · Level unchanged** | Every statement in [What fully L3 means for Obo](recursive-self-improvement.md#what-fully-l3-means-for-obo) still holds. Tests enforce statement 5 for code and data as well as prompts |
| **G5 · Same decisions** | With only built-in extensions, Obo sends the same requests and reaches the same verdicts. [Section 11](#11-identity-and-migration) lists the exceptions |

Out of scope:

- **A pluggable verdict.** Obo keeps one decision rule and gives it a version, as described in [section 9](#9-rollout-and-the-verdict). A statistical rule needs its own specification.
- **New Discovery operations as extensions.** Each operation needs a response contract, an entry in the trusted prompt mapping, reference and held-out suites and a place in `MUTABLE["guidance"]`. Adding one widens what Self-Improvement may change, so it stays a core change.
- **New goals.** `evolution.save` requires exactly the five goals in `GOALS`, and the interface shows five.
- **A wider search space.** Compound changes, several candidates per study and guidance edits for other operations wait for the [optimizer evaluation](../harnesses/optimizer-evaluation.md), as the research recommends.
- **An operator editor for detector thresholds.** Thresholds become maintainer data. Letting the operator tune them is allowed under L3, but it needs its own interface design.
- **The interface, persistence and scheduling.** The loop still runs from interface timers, and each module keeps its own tables.

## 2. Terms

| Term | Meaning |
| --- | --- |
| Extension point | One of the six interfaces in sections 4 to 9 |
| Extension | An object registered under an extension point. It has an `id`, a `version` and a digest of its code and data |
| Agent extension | A provider or an ecosystem adapter. It decides which model answers and what evidence Obo reads. It is outside *Imp* |
| Improvement extension | A detector, suite, kind of change or rollout policy. It is part of *Imp* |
| Registry | The extensions Obo loaded at startup. It stays frozen for the life of the process |
| Identity | A digest from `common.digest`, as used for `SUITE`, `POLICY` and `snapshot()` today |

## 3. Trust levels and loading

| | Agent extensions | Improvement extensions |
| --- | --- | --- |
| Extension points | Provider and ecosystem adapter | Detector, suite, kind of change and rollout policy |
| Source | Built into the `obo` package, or an installed Python distribution that declares an `obo.agent` entry point | Built into the `obo` package and listed in `obo/registry.py`. Nothing else |
| Enabled by | Built-ins are always available. The operator enables a third-party extension by id in Settings | Always active. A maintainer adds or removes one by releasing a new package |
| Configured by | The operator, through the connection and the history folder | Nobody at run time |
| Recorded in | Execution records and the comparable identity | `POLICY`, which every study signature includes |

These rules follow the research's table of who may load an extension. A maintainer may ship improvement extensions, which keeps *Imp* externally maintained. The operator may enable agent extensions because nothing Self-Improvement changes reaches them. Self-Improvement may load neither.

### Loading rules

1. Obo builds the registry once, after the package imports and before it opens a project. Nothing later adds, removes or replaces an entry. A development reload builds a new registry from the reloaded code.
2. Each improvement entry names an import path inside `obo`. The loader rejects an entry whose module file resolves outside the installed package directory.
3. Obo reads entry points only from the `obo.agent` group and accepts only providers and ecosystem adapters from it. An entry point that offers any other kind of extension is ignored, and Settings reports it.
4. For each third-party extension, Obo records the distribution name, its version and a digest of the file hashes in its `RECORD`. If the digest changes, the extension stays disabled until the operator enables it again. This follows Obo's rule that a changed input invalidates an approval.
5. An extension that fails to import or validate is left out, and Settings shows the error. A project whose provider or ecosystem is missing opens Settings, as missing setup does today.

### What enabling a third-party extension grants

An agent extension runs inside Obo's process. It can read the private database, every file Obo can read and the credentials in Obo's environment. Obo cannot sandbox in-process Python. Settings must say so before the operator enables one, and the extension's id stays visible wherever its results appear.

## 4. Provider

**Current state.** `model.validate`, `model.request` and `model.send` branch on `provider == "codex"`. Nine more branches in seven modules test the same value. They guard the subscription reserve in `app.py` (twice), `auto_review.py` and `evaluation_watch.py`. They also record usage in `App._send`, skip the scan token limit in `self_improvement.allowed` and `comparison.coverage`, choose a label in `discovery.py` and flag the subscription in `workflow.py`. A saved API connection has no `provider` key.

```python
class Provider(Protocol):
    id: str                        # Saved as connection["provider"]: "api" or "codex"
    label: str                     # Shown in Settings and on results
    version: str
    capabilities: frozenset[str]

    def validate(self, settings: dict) -> dict: ...    # The connection to save, or Problem
    def status(self, connection: dict) -> Status: ...  # Ready flag and message, such as sign-in
    def send(self, connection: dict, request: Request) -> Reply: ...
```

`Request` carries the system instructions, the serialized context, the reply token allowance and the reply byte limit. `Reply` carries the parsed JSON object and, where the provider reports them, the input and output tokens, the model that answered and the usage windows.

| Capability | Meaning | Replaces | `api` | `codex` |
| --- | --- | --- | --- | --- |
| `output_tokens` | Honours a reply token allowance | The `scan_output_tokens` exceptions in `allowed()` and `comparison.coverage` | Yes | No |
| `json_mode` | The transport can require a JSON object | The `response_format` branch in `model.request` | Yes | No |
| `usage_windows` | Reports usage windows that a reserve can guard | The reserve setting and checks, and `subscription.record` | No | Yes |
| `reports_model` | The reply names the model that answered | New | When the reply has a `model` field | Unverified, see [open questions](#14-open-questions) |

Rules the core keeps:

- **The core builds every request.** It enforces the 64 KiB input ceiling before calling a provider, and a provider cannot raise it. Local workflow checks assemble a synthetic request for each registered provider instead of the two fixed envelopes in `composition.py`.
- **Consumers judge replies.** A provider returns parsed JSON. Each consumer's response contract still checks meaning, citations and quotes.
- **A connection never holds a secret.** A saved connection is plain text in the project configuration. It may name a credential but never contain one. The `api` provider keeps the `OBO_` environment variable rule, the HTTPS requirement and the loopback exception.
- **The test seam stays.** `App(home, sender=...)` keeps its signature. The default sender looks up the provider by `connection["provider"]`. Tests still replace the whole sender.

**Model identity.** Execution records store the connection's model label today, such as "Codex subscription". With `reports_model`, Obo also stores the reported model on each request record and each saved replay. If the replies in one study report more than one model, the study ends inconclusive with the reason "The model changed during the study." Studies through a provider without the capability behave as they do today, and Experiments says the model was not reported.

## 5. Ecosystem adapter

**Current state.** [history.py](../obo/history.py) reads Codex rollout JSONL with the record types `session_meta`, `turn_context`, `event_msg`, `response_item` and `compacted`, and leaves out `guardian_review` threads. [signals.py](../obo/signals.py) turns reads of `AGENTS.md`, `AGENTS.override.md` and `SKILL.md` into instruction events. [inventory.py](../obo/inventory.py) looks for those files and `.agents/skills`. `folders.codex_home()` finds the sessions folder, and [terminal.py](../obo/terminal.py) starts `codex`.

```python
class Ecosystem(Protocol):
    id: str                        # Saved as config["ecosystem"]: "codex"
    label: str
    version: str

    def history_home(self) -> Path | None: ...                    # Default history folder
    def sessions(self, home: Path) -> Iterable[Path]: ...         # Session files to index
    def events(self, line: bytes, state: dict) -> Iterable[Event]: ...
    def locate(self, roots: Roots) -> Iterable[Asset]: ...        # Agent files in each scope
    def terminal(self) -> list[str] | None: ...                   # Command for the native terminal
```

| Event | Fields | Codex source |
| --- | --- | --- |
| `session` | Session id, working folder, start time and whether to exclude the session | `session_meta`. A `guardian_review` thread is excluded |
| `context` | Working folder | `turn_context` |
| `message` | Role, text and time | Messages in `event_msg` and `response_item` |
| `compaction` | Time | `compacted` and `context_compacted` |
| `instruction` | File path and how the agent met it | What `signals.extract` recognizes today |

An `Asset` names a file, its scope and one of the five asset classes in [guidance.py](../obo/guidance.py). The adapter decides which file names count. The classes stay fixed because Discovery's prompts and validators use them.

Rules:

- **The adapter parses and names files. The core does everything else.** The core keeps incremental indexing by path, inode and position, project scope filtering and storage. It supplies roots, worktrees and tracked file lists. The adapter never writes, opens a network connection or starts a process.
- **One ecosystem per project.** A missing `ecosystem` key means `codex`. Scans never mix evidence from two ecosystems, because the history folder belongs to one.
- **The adapter version is part of the index.** Each indexed source records the adapter id and version. A new version rebuilds that folder's index, as a rebuild does today.
- **Provider and ecosystem are independent.** The Codex subscription is a provider, not part of the Codex ecosystem. A project with another agent can use the `api` provider, and a Codex project can use either.

## 6. Detectors

**Current state.** Deterministic signals live in [improvements.py](../obo/improvements.py), [evolution.py](../obo/evolution.py), [problem_review.py](../obo/problem_review.py) and [live_audit.py](../obo/live_audit.py). Their thresholds are literals.

```python
class Detector(Protocol):
    id: str
    version: str
    goal: str                                # A key of evolution.GOALS
    operations: tuple[str, ...]              # Subset of discovery_harness.OPERATIONS, or empty
    thresholds: Mapping[str, int | float]    # Loaded from detectors.toml

    def detect(self, evidence: EvidenceView, stamp: str) -> Iterable[Objective]: ...
```

An `Objective` is the suggestion record that `improvements.review` builds today. It has `key`, `goal`, `title`, `evidence` and `action`, and where relevant `job`, `examples`, `sample_size`, `diagnostics` and `settings`. Evolution, problem review and the planner consume it unchanged.

Rules:

- **A detector is deterministic.** It makes no model request and writes nothing. Problem review stays the only model-backed step in Diagnose, and it stays a fixed stage.
- **Detectors read through `EvidenceView`.** It offers read-only queries over executions, ratings, follow-ups, audit labels, evaluation results and the journal, scoped to the current comparable identity. A read-only SQLite connection backs it.
- **Thresholds are installed data.** `obo/evaluation/detectors.toml` holds one table per detector, with each threshold's default and allowed range. Obo validates the file at import and fails to start if it is invalid, as an invalid Discovery harness block does today. The thresholds that close investigations and follow-up watches move to the same file under their module's name.
- **No change reaches the thresholds.** The file is outside `guidance.SOURCES`, so no guidance edit can reach it, and it is outside `MUTABLE`.

The built-in detectors move with their current defaults.

| Detector | Goal | Default rule | Today in |
| --- | --- | --- | --- |
| Missed goals | quality | Two or more among the last 20 comparable requests in 30 days | `improvements.live_checks` |
| Failed requests | quality | Two or more among the last 20 comparable requests in 30 days | `improvements.live_checks` |
| Lower benchmark scores | quality | A metric declined against the previous version on the same cases | `improvements.review` |
| Confirmed asset issues | quality | Integrity confirmed a problem | `evolution.opportunities` |
| Empty scans | quality | The three latest unrated scans returned no findings | `problem_review.py` |
| Audit defects | quality | A corroborated defect type for one operation | `live_audit.py` |
| Repeated corrections | effort | Two or more next-step edits or reopenings in 30 days | `evolution.opportunities` |
| Omitted context | capability | A synthetic request keeps more context under a higher limit | `improvements.context_checks` |
| Larger batches | cost | Limit 6–23, two full scans at that limit in 30 days and overflow into another request | `improvements.batch_signal` |
| Slower scans | speed | Of ten comparable scans, the newest five average more than 1.5 times and 0.1 seconds more than the previous five | `evolution.opportunities` |

## 7. Suites

**Current state.** The scan benchmark loads [discovery.json](../obo/evaluation/discovery.json). Every other suite is a Python literal. These are `comparison.CASES` and its histories, `discussion_validation.CASES` and `DECISIONS`, `assurance.HOLDOUT`, `audit_cases.CASES` and the live audit's calibration `CASES`. `EVALUATIONS` and `HELD_OUT` in [self_improvement.py](../obo/self_improvement.py) map kinds of change to suites.

Each suite becomes one JSON file in `obo/evaluation/`. The held-out discussions would look like this, with the case text left out.

```json
{
  "id": "discussion-validation",
  "version": "discussion-validation-v1",
  "role": "held-out",
  "operation": "discussion",
  "scorer": "discussion_validation.score",
  "requests": 20,
  "label": "Checking the gain on held-out discussions.",
  "parts": [
    {"name": "cases", "value": []},
    {"name": "middle", "value": []},
    {"name": "question", "value": ""}
  ]
}
```

| Role | Who sees the cases | Built-in suites |
| --- | --- | --- |
| `reference` | The planner sees aggregate scores. A discussion planner also sees the cases, replies and expected decisions | The scan benchmark, the comparison cases and the targeted audit cases |
| `held-out` | Only the replay. The planner learns the verdict | Held-out discussions, held-out decisions and the reserved batch scans |
| `calibration` | Only the replay. The result gates the live auditor | The five live audit calibration cases |

These map onto the research's search, select and confirm roles. Obo's reference cases do both search and selection, which the research lists as a gap. This specification does not split them.

Rules:

- **Scorers stay code.** A suite names its scorer, and the registry checks that the scorer exists in the package.
- **Moving a suite keeps its digest.** The digest is `digest([version, *part values])`. A part may instead name another suite or an installed prompt, which contributes what it contributes today. For example, `comparison.SUITE` includes `benchmark.SUITE`, and the live audit suite includes the audit prompt. A test pins every suite digest at its base-commit value. That proves the move changed no case.
- **Held-out text stays local.** No planner, practice writer, practice check or problem review request may contain the text of a held-out or calibration case. The practice screen's local comparison with held-out wording is unaffected.
- **Obo counts held-out decisions.** A new table, `suite_uses`, gets a row with the suite digest, project, history folder, study, kind and verdict each time a held-out check reaches a verdict. Experiments shows, for each held-out suite, how many decisions this project has made with its current digest.
- **Only a maintainer rotates a suite.** Obo cannot write held-out cases, because the improvement mechanism would then choose its own test. A maintainer rotates a suite by releasing a new version. Its digest changes, Obo starts a new count and earlier studies stay in History. This version shows a high count but does not act on it. Blocking adoption until a maintainer ships a new suite would turn a statistical concern into an outage.

## 8. Kinds of change

**Current state.** `kind()` names four kinds of change. `allowed()` computes each one's search space. `GUIDANCE_JOBS` limits guidance edits to discussion, and `TARGETS` maps two settings to target metrics. `candidate_config()` builds the candidate and `EVALUATIONS` lists each kind's checks. In [integration.py](../obo/integration.py), `within()` and `contracts()` check adoption.

```python
class ChangeKind(Protocol):
    id: str                        # "setting", "discussion setting", "guidance" or "batch"
    version: str
    operations: tuple[str, ...]
    reply: Mapping[str, str]       # Planner reply keys and their types
    checks: tuple[str, ...]        # "reference" for the study's own comparison, then suite ids
    targets: Mapping[str, str]     # Field to the metric that must improve
    adoption: tuple[str, ...]      # "within" always, plus "contracts" for guidance

    def matches(self, study: dict) -> bool: ...
    def space(self, cfg: dict, study: dict) -> dict: ...    # Fields and ranges, or editable files
    def candidate(self, cfg: dict, study: dict, reply: dict) -> dict: ...
```

| Kind | Operations | Search space | Checks | Adoption checks |
| --- | --- | --- | --- | --- |
| setting | scan, assessment, diagnosis | The fields `allowed()` returns for the operation | Reference | `within` |
| discussion setting | discussion | `discussion_turns`, up to the length of the reference history | Reference, then held-out discussions | `within` |
| guidance | discussion | One edit to a file in `discovery_harness.editable("discussion")` | Reference, then held-out decisions | `within` and `contracts` |
| batch | scan | `scan_batch` from the larger of 12 and *n* + 1 to the smaller of 24 and 2*n* | Batch audit with the reserved scans | `within` |

Rules:

- **Exactly one kind matches each study.** Registry order decides nothing. A test builds a study for every objective the built-in detectors can produce and checks that exactly one kind matches it.
- **A candidate changes only `MUTABLE` keys.** A test passes the extremes of every kind's search space through `integration.within()`.
- **Held-out suites declare their own validation.** Each one names its validation function, request count and progress label, so `HELD_OUT` is derived from the suite registry.
- **The reply shape is data. Its meaning is code.** The planner's reply validator is generated from `reply`. The checks for an allowed field, a value in range and `check_edit` stay in code.
- **Adding a kind is a maintainer change.** It widens the search space, so the research's last recommendation applies: run the optimizer evaluation first.

## 9. Rollout and the verdict

```python
class RolloutPolicy(Protocol):
    id: str                        # "immediate"
    version: str

    def admit(self, study: dict, ledger: Ledger) -> Admission: ...       # Adopt, wait or block, with a reason
    def watch(self, adoption: dict, live: LiveResults) -> Restore | None: ...
```

The only built-in policy is `immediate`. `admit` adopts the newest supported study of the exact current configuration, as `integration.maintain` does now, and `watch` always returns `None`. There is still no probation and no automatic restore. `within()` and `contracts()` run before `admit` under every policy, so a policy can refuse an adoption but cannot widen one.

The rollout policy is a package constant, `ROLLOUT`, not an operator setting. The experiment policy still decides whether Obo adopts or offers. A later guarded policy that restores a change after live regressions would still be L3, because its rule is fixed in advance. It would need its own specification, a manual update and a change to [What this does not establish](recursive-self-improvement.md#what-this-does-not-establish).

`assurance.verdict` and `comparison.regressed_metrics` stay as they are. They get an identity, `VERDICT = "strict-dominance-v1"`, which joins `POLICY`. Today `POLICY` stays the same when the verdict code changes, unless a maintainer edits the `"experiment-v2"` literal by hand.

## 10. Context and coupling

**Current state.** Stage functions take `app` and use `app.db`, `app.config`, `app.stop_scan` and `app.automatic_total`. `integration.py` imports `self_improvement.py`, which calls `integration.recent`.

Rules:

- **Extensions receive a `Context`, never `app`.** It holds a read-only view of the project configuration, the `EvidenceView`, the clock, a stop signal and a progress callback. A suite's validation function also receives the `replay` function it gets today. Detectors get no sender.
- **Stage entry points may keep `app` for now.** `run_one` and `maintain` build the `Context` in this version.
- **Shared queries move to a ledger.** Queries about studies and adoptions that several stages share move to `obo/ledger.py`. `self_improvement.py` and `integration.py` both import it, and neither imports the other. A test fails on any import cycle among improvement modules.
- **One list of improvement modules.** `obo/registry.py` lists them. `guidance.HARNESSES[EXPERIMENT_HARNESS]`, which the Library uses to show the Self-Improvement harness, is derived from it, so the Library and the identity cannot disagree.

## 11. Identity and migration

| Identity | Today | After |
| --- | --- | --- |
| `outcomes.identity(cfg)` | Location, worktrees, connection and the Discovery snapshot | Adds the provider and ecosystem ids and versions, plus the digest of any third-party extension |
| `discovery_harness.IMPLEMENTATION` | Digests `app.py`, `discovery.py`, `discussion.py`, `discovery_harness.py`, `model.py`, `codex.py` and `contracts.py` | The same Discovery files, with the built-in provider modules in place of `model.py` and `codex.py` |
| `POLICY` | The planner prompt, the suite digests and two literals | Adds `VERDICT`, `ROLLOUT`, `detectors.toml` and the digest of every registry entry |
| Execution record | The connection's model label | Adds the provider, the ecosystem and the reported model |

What an upgrade does:

- **Each phase starts a new comparable scope.** Every phase edits a file in `IMPLEMENTATION`, so `outcomes.identity` changes, as it does today for any release that touches those files. Earlier requests stay in History under a previous configuration. Live detectors see no comparable requests until new ones arrive, so objectives based on live counts retire for a while. Releasing phases 1 to 3 together keeps this to one reset.
- **A new `POLICY` starts new studies.** Study signatures and `experience()` both filter on `POLICY`, so the planner stops treating earlier results as comparable. Earlier studies stay in History.
- **Saved configurations keep working.** A missing `provider` means `api` and a missing `ecosystem` means `codex`. Obo adds both keys when it loads a configuration, so the identity changes once, at the upgrade.
- **Adopted changes survive.** Adopted settings and guidance edits use keys and files that do not move. The startup check that drops edits which no longer match the installed text still applies.

The visible changes are the exceptions to goal G5:

- Settings lists the registered providers, the project's ecosystem and any third-party extensions.
- A study can end inconclusive because the model changed.
- Experiments shows the reported model and each held-out suite's decision count.

## 12. Invariants and their tests

| Invariant | Test |
| --- | --- |
| **I1 · No adoption reaches an extension** | `integration.within()` reports a problem for any change to `connection.provider`, `ecosystem`, the enabled extensions or any key outside `MUTABLE`. This extends `test_the_mutable_surface_is_declared_and_excludes_the_improver` |
| **I2 · Improvement code comes from the package** | Every registry entry's module file resolves inside the installed `obo` directory. An `obo.agent` entry point that offers a detector, suite, kind of change or rollout policy is ignored |
| **I3 · No editable text reaches improvement data** | `detectors.toml` and every suite file lie outside `guidance.SOURCES`. The existing `FIXED` closure test still passes |
| **I4 · Every extension is part of an identity** | Changing any registry entry's version or code changes `POLICY`. Changing a provider or ecosystem version changes `outcomes.identity` |
| **I5 · Detectors decide locally** | With a sender that fails on any call and a read-only database, every detector produces the same objectives as before the move |
| **I6 · Held-out text stays local** | No planner, practice writer, practice check or problem review request contains the text of a held-out or calibration case |
| **I7 · One kind per study** | Every study the built-in detectors can produce matches exactly one kind, and every kind's candidates pass `within()` |
| **I8 · No provider branches** | Outside the provider modules, no source file compares the connection's provider with a literal |
| **I9 · No import cycles in *Imp*** | An import-graph test over the registry's modules |
| **I10 · Built-ins behave as before** | Suite digests equal their base-commit values. The existing tests pass, apart from the changes listed in section 11 |

## 13. Delivery phases

The phases follow the order the research recommends. Each phase ships with its documentation. Phases 1 and 2 change screens, so they also follow the [documentation audit](../harnesses/documentation-audit.md).

| Phase | Work | Done when | Documentation |
| --- | --- | --- | --- |
| **1 · Agent seams** | The provider protocol with `api` and `codex`. Capabilities replace the nine branches. The reported model and the model-change rule. The ecosystem adapter with `codex`. Third-party loading | I1, I4 for agent extensions, I8 and I10. A test-only provider and a test-only ecosystem with its own synthetic session format index, scan with a scripted sender and inventory a temporary project | README provider details, sections 2, 3, 7 and 8 of the [specification](obo-specification.md) and the manual's Settings topics |
| **2 · Data** | Suites in `obo/evaluation/` with roles. `detectors.toml`. The suite use table and the count in Experiments | I3, I5 and I6, with suite digests pinned | Sections 10 and 11 of the specification and the manual's Experiments topic |
| **3 · Registry** | `obo/registry.py`, kinds of change, `Context`, `obo/ledger.py`, and `VERDICT` in `POLICY` | I2, I4 for improvement extensions, I7 and I9 | Section 11 of the specification and the fixed mechanism row in [How Obo meets each requirement](recursive-self-improvement.md#how-obo-meets-each-requirement) |
| **4 · Rollout** | `RolloutPolicy` with `immediate`, called from `integration.maintain` | The integration tests pass unchanged | Section 11 of the specification |

None of these phases widens the search space. The optimizer evaluation should run before any change that does.

## 14. Open questions

1. **Does `codex exec --json` report the model that answered?** This specification has not checked. If it does not, Codex studies keep only the subscription label, and a silent model change inside a study stays undetected.
2. **When is a held-out suite worn out?** This version counts decisions and shows the count. Choosing a threshold, and deciding whether reaching it should block adoption, needs evidence from the optimizer evaluation.
3. **How does an operator install a third-party agent extension?** Entry points need the extension in the same Python environment as Obo. That depends on how Obo is packaged on each platform.
4. **Should one project read several ecosystems?** An operator who uses Codex and another agent in the same checkout would need two history folders and evidence that never mixes. This version allows one.
5. **Which statistical decision rule should replace strict dominance?** The research recommends paired, repeated runs with uncertainty and sequential testing. That needs its own specification and a new `VERDICT`.
