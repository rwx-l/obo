# Obo product and engineering specification

**Snapshot · 30 December 2026 · Linux desktop · package 0.1.0**

Obo helps someone who works with Codex answer three questions. **What do I keep correcting? Where could I change that behaviour? Did the change actually work?** It also measures how well its own Discovery process answers those questions.

This describes the working tree on `fix/discovery-reassessment` at base `0d1ba7f`, including local Python, UI and test changes. In particular, the manual reader, tutorial, problem reviews and investigations have implementation files outside that base commit. Checking out the base alone will give a different application. The [manual](user-manual.md) covers everyday operation. This document explains the system behind it.

## Contents

1. [Product model and worked example](#1-product-model-and-worked-example)
2. [Runtime architecture](#2-runtime-architecture)
3. [State, identity and evidence](#3-state-identity-and-evidence)
4. [The interface](#4-the-interface)
5. [Discovery from transcript to decision](#5-discovery-from-transcript-to-decision)
6. [Reviews, writes and recovery](#6-reviews-writes-and-recovery)
7. [Agent files and the four harnesses](#7-agent-files-and-the-four-harnesses)
8. [Model contracts and data boundaries](#8-model-contracts-and-data-boundaries)
9. [Scheduling and authority](#9-scheduling-and-authority)
10. [How Obo improves Discovery](#10-how-obo-improves-discovery)
11. [Experiments, scoring and rollout](#11-experiments-scoring-and-rollout)
12. [Design history and failure evidence](#12-design-history-and-failure-evidence)
13. [Documentation as part of the application](#13-documentation-as-part-of-the-application)
14. [Verification and remaining uncertainty](#14-verification-and-remaining-uncertainty)

## 1. Product model and worked example

The primary user is the person operating a coding agent in one or more local checkouts. The same person can be the reviewer of project rules and the operator deciding how much work Obo may perform unattended. A maintainer also needs to know which prompt, setting, code path or model produced a result. These roles share a desktop session and its local permissions. There is no team approval service in this architecture.

Obo has two related processes with different units of success.

| Question | Improve the project | Improve Discovery |
| --- | --- | --- |
| What started it? | A correction, repeated need or manually selected example | Measured misses, repeated decisions, a backlog, a failed check or inadequate evidence |
| What is being judged? | An instruction, skill, spec, prompt or workflow | An operation and its configuration under a project policy |
| What could change? | A reviewed passage, new local skill or manually edited asset | A bounded setting, a tested passage of discussion guidance, an evaluation priority, the scope of a trial or the synthetic cases a comparison uses |
| Who decides? | The user chooses the file and approves a write | The operator sets priorities, budget and permissions. Code checks any delegated trial or adoption |
| What counts as evidence? | The relevant task succeeds in a fresh session with the intended file | Comparable requests, controlled replays, independent scoring and follow-up on real use |

### A correction followed through both processes

Suppose two conversations in the same repository show Codex recommending npm. In each, the user reminds it that this repository uses pnpm. This is an illustrative scenario, adapted from [Follow one fix](user-manual.md#follow-one-fix).

1. **Index.** Each conversation contributes a request, an assistant reply and a follow-up. The user can inspect all six messages locally. A search hit has no implied judgment.
2. **Scan.** The user previews the two exchanges. A model can group them under one title and cite both. One response can also classify the gap as an instruction improvement. Several exchanges can support one finding.
3. **Check the present.** A lockfile supports the project convention. If the current project instructions already specify pnpm, check which copy was available to the agent. Adding a duplicate rule could conceal a loading problem. If the rule is absent, the user can confirm a project-only next step.
4. **Review.** A proposed edit points to the project's `AGENTS.md`. Its test asks for the install command without mentioning pnpm. A counterexample might be a nested example that deliberately uses npm. The reviewer checks the path, change and exception.
5. **Decide and write.** Accept records agreement with specific text. Apply checks that agreement against current inputs and writes the file. A successful write creates a reason to test.
6. **Observe.** A fresh session chooses pnpm unprompted. The reviewer records **worked** with the observation. If the session used the wrong checkout, the appropriate outcome is **inconclusive**. If it repeated the mistake under the intended conditions, **recurred** returns the finding for investigation.
7. **Evaluate Discovery independently.** The scan may deserve **Goal met** even if the patch failed. If the operator repeatedly has to narrow proposed changes from global to project scope, Evolution can surface that extra work as an objective. It still needs evidence about the cause.

The most important design property is that each claim can be challenged separately. The transcript establishes what was said. A file read establishes current contents. An accepted diff establishes intent. A recorded observation supplies evidence about behaviour on a particular task. Combining those facts into one success flag would make it impossible to tell which part failed.

## 2. Runtime architecture

Obo is a single-user Python application with a bundled React interface and a separate native terminal. It uses a function bridge inside the desktop window. The normal installed application requires neither a running JavaScript development server nor a hosted Obo backend.

```mermaid
flowchart TD
    User[Operator] --> UI[React in GTK WebKit]
    User --> Terminal[Native VTE terminal]
    Terminal --> Interactive[Interactive Codex CLI]
    Interactive --> Project[Project and worktrees]
    Interactive --> Sessions[Codex session files]
    UI --> Bridge[pywebview invoke]
    Bridge --> App[Python App]
    App --> Index[History and instruction traces]
    Sessions --> Index
    App --> Inventory[Library and workflow checks]
    Project --> Inventory
    App --> Review[Review and verification]
    Review --> Files[Approved files and local skills]
    App --> Discovery[Discovery and Evolution]
    Discovery --> Requests[Request builder and validators]
    Review --> Requests
    Requests --> Exec[Read-only codex exec]
    Requests --> API[Chat Completions endpoint]
    App --> DB[(Private SQLite)]
    Index --> DB
    Discovery --> DB
    Review --> DB
```

The arrows show responsibilities and data movement. In particular, the interactive terminal can change a project outside the review system. Its saved sessions can later supply evidence to Obo. The model used by Obo to analyse that evidence has a separate execution path.

### Startup and packaging

- [Package metadata](../pyproject.toml) requires Python 3.11 or newer. The GUI entry point is `obo.desktop:main`. GTK 3 and WebKit provide the window. VTE supplies the optional terminal. The build uses TypeScript, React 19 and Vite.
- [Vite](../vite.config.ts) builds the files under `obo/assets/`. The package also includes evaluation cases, the provider limits and built-in Markdown guidance. The app reads its installed assets. Building a checkout alone does not update an existing installation.
- [Desktop startup](../obo/desktop.py) creates a 1280 × 840 window with a 940 × 660 minimum. It inlines the built CSS and JavaScript in a document with a fresh nonce. The content policy disables browser connections, framing and forms. GTK navigation policy blocks external navigation and new windows. Provider traffic goes through Python.
- [App initialization](../obo/app.py) validates private state, acquires an exclusive lock, opens SQLite, initializes tables, loads settings, checks saved Discovery options and reconciles unfinished writes. The UI requests `info`. Missing setup opens Settings. A ready project refreshes and normally starts in Evolution.
- [Development mode](../dev.py) uses the checkout and the operator's ordinary data. Reload can replace the running application while retaining the lock. A development reload has special resume behaviour. Use disposable state for tests.

### Component and interface map

| Boundary | Inputs and outputs | Responsibility and reason |
| --- | --- | --- |
| [UI shell](../ui/main.tsx) and [typed client](../ui/api.ts) | Views, selected identifiers, settings, forms, preview tokens and results | Keep navigation, drafts, focus and pending states near the view. A disabled button helps the user, while Python enforces the decision |
| [Bridge](../obo/desktop.py) | `invoke(action, args)` returns a value or error envelope | Expose one entry point, dispatch named actions, mediate native pickers and reject invalid or stale operations |
| [Application service](../obo/app.py) | Project configuration, in-memory plans, database, clock and sender | Coordinate workflows that span evidence, model calls, user decisions and filesystem changes. Tests can supply a scripted sender |
| [History](../obo/history.py) and [signals](../obo/signals.py) | Session records → searchable turns and separate instruction events | Recover original evidence without mixing tool output into conversation search |
| [Configuration](../obo/configuration.py), [inventory](../obo/inventory.py) and [routes](../obo/routes.py) | Known roots and files → versioned assets, dependencies, possible callers and evidence selections | Discover what exists locally and explain reachability without importing project code |
| [Discovery](../obo/discovery.py), [discussion](../obo/discussion.py) and [drafts](../obo/drafts.py) | Cited exchanges → patterns, assessments, advice, dialogue or a skill draft | Keep each operation independently callable and preserve its own evidence |
| [Workflow](../obo/workflow.py), [skills](../obo/skills.py) and [verification](../obo/verification.py) | Candidate text and evidence → checks, a controlled write, presence checks and outcomes | Detect stale approvals and distinguish a file match from a task result |
| [Evolution](../obo/evolution.py), [outcomes](../obo/outcomes.py) and [journal](../obo/journal.py) | Measurements and operator priorities → objectives, transitions and history | Explain why work appeared, why it stopped and what changed afterward |
| [Model](../obo/model.py), [Codex adapter](../obo/codex.py) and [response contracts](../obo/contracts.py) | Instructions and serialized evidence → structured reply plus available usage | Centralize transport limits. Each consumer checks the meaning and referential validity of its reply |

### Concurrency and the lifetime of a request

pywebview can dispatch calls on worker threads. The bridge serializes ordinary database and file work with a condition lock. Progress and cancellation have separate paths so a slow operation can still be observed or stopped. During an unattended provider call the bridge releases the lock, then reacquires it to process the answer. Browsing remains possible. Conflicting actions such as switching projects, changing the mandate, deleting data or launching another analysis are guarded during that work.

A typical manual operation has two calls. The preview builds an in-memory plan, returns the content and an opaque token, and captures the relevant identity. The consuming call checks the token and current inputs. The precise checks depend on the operation. For example, a scan binds the exchange selection and settings, while a file edit also depends on the source version. A stale plan calls for a fresh preview. Persisted review decisions have their own binding because they can survive a restart.

Stopping a scan normally takes effect between requests. A request already sent can consume quota and produce a saved result. Closing sets a stop signal and waits for automatic work to leave its critical path before closing the application. This explains why cancellation is different from undo.

## 3. State, identity and evidence

### Where data lives

The state directory is `$XDG_STATE_HOME/obo` or `~/.local/state/obo`. It must be absolute, resolved, owned by the current user and outside Git checkouts. Obo sets directory mode 0700. It uses a lock file, `private.sqlite` and a shared `skills/` directory. SQLite secure deletion is enabled. **The database is unencrypted.** It can contain private paths, words, conversation evidence, model replies, decisions, and complete before and after versions of files even when only selected lines went to a model.

| Lifetime or scope | Representative records | Consequence |
| --- | --- | --- |
| App installation | Built assets, defaults, prompts, implementation and evaluation cases | A source change in another checkout need not affect what runs |
| Private state across projects | Saved profiles, registered harnesses, local skill files | The same skill name can exist in several places. Its path matters |
| Active project, history source and worktrees | `sources`, `turns`, `words`, `instruction_events` | Switching this target clears the active search index. Refresh reconstructs it from session files |
| Project | Reviews, schedule allowance and pause, project usage | A new day can replenish allowance. A project switch must not apply another project's approval |
| Project and history source | Scans, assessments, decisions, attempts, discussions, fixes, studies and Evolution events | A decision about one set of conversations cannot be assumed to apply to a different history |
| Comparable configuration | Request identities, operation versions, benchmark suites and trial scopes | Combining unrelated versions would hide regressions. Each evaluator defines the dependencies relevant to it |
| Process memory | Preview plans, temporary evidence, live audit queue and caches | Restart can discard a preview or unsent sample. Durable decisions and saved experiment progress can survive |

**Delete reviews** requires the typed confirmation `DELETE`. It removes the active project's review and undo data and associated records such as findings, study history, ratings and deployments of experimental settings. It does not reverse working files, remove Library skills, erase original conversations or reach external backups. The [deletion routine](../obo/app.py) is the detailed table list. Review history is valuable recovery material until deletion.

### How history becomes trustworthy enough to cite

1. Read plain `.jsonl` or Zstandard `.jsonl.zst` in place. Inspect session metadata and selected roots. Reject ambiguous or out-of-scope paths, including escapes through symlinks. Internal `guardian_review` sessions are skipped.
2. Recognize completed user and agent text and supported older message records. Keep reasoning, tool results, configuration and response mirrors out of message search. Surface unsupported or mixed inputs in the import report. A session with no eligible follow-up can be searchable yet contribute no scan exchange.
3. Track file identity, position, complete lines and a prefix digest. Verify the indexed prefix before treating extra bytes as an append. This costs a sequential read but catches edits made in place. A partial last record can wait for a later refresh.
4. Store turn metadata and a contentless FTS5 word index. Ranked search uses BM25. Literal search checks original text, useful for punctuation such as `--format`. Context and citations return to source, so moving a file or changing an earlier line can invalidate a previous selection.
5. Bind a reference to session, relative path, position in the uncompressed stream and content digest. Resolve it again when needed. Two equal sentences at different positions remain distinguishable.

The instruction trace answers a narrower question. A skill can have been **listed**, mentioned, read, or supplied in an instruction block. Related-turn lookup associates supported reads or blocks with later replies. A filename in chat gives no authority to open that path. A recorded read is stronger evidence than a name match, yet neither demonstrates that the agent followed the instruction. See [signal extraction](../obo/signals.py) and the [history fixture](../tests/fixtures/codex-0.172.0-alpha.2.jsonl).

## 4. The interface

### Shell and navigation

The dark top bar anchors two workspaces, **Evolution** and **Codex**. The project selector, refresh action, Docs and Settings stay available across them. The lower status area carries the import summary, active location and Codex usage. The light content area changes between the dashboard, evidence lists and detail views. A highlighted Evolution tab indicates the workspace. A separate attention dot can remain visible from Codex.

```text
Obo    Evolution    Codex                          Project    Refresh    Docs    Settings
       Evolution                                  Checked    Edit priorities    Check now
       Direction     Progress     History

       Weekly briefing          Current decisions and checks, recent outcomes, next objective
       Needs attention          Pending scans, findings and file decisions        Find evidence
       Awaiting verification    Applied changes or detected fixes needing a result
       Resolved findings        Recent examples and how they were closed
       Current objectives       Evidence, next action and success criteria
       Investigations           Persistent cases and the evidence still needed
       Improving Discovery      Experiments and comparisons

       Turns and sessions       Active project and connection                  Codex usage
```

This is a map of possible content. Cards depend on available work and evidence. A clean project can show **No open findings in this project** and **Review 2 pending exchanges** together. One describes known issues and the other describes unexamined input. Empty sections such as Awaiting verification disappear. A user should never need to create sample activity to fill the page.

### Screens and decisions

| Surface | What the reader sees | Important interaction or consequence |
| --- | --- | --- |
| **Set up Obo / Settings** | Detected project and history, optional worktrees, local Library location, connection and schedule | Confirm the working directory, especially when launching from Obo's own checkout. Save and index commits the profile and refreshes local evidence. An unavailable folder requires repair |
| **Direction** | Weekly briefing, pending work and evidence-backed priorities | **Check now** refreshes local checks. The pending exchanges control enters scan selection. A connection prompt can replace the scan action |
| **Find evidence** | Search results with surrounding turns, selected evidence and skill context | Ranked search finds related wording. Literal search preserves punctuation. Selecting counterexamples limits overgeneralization in a review |
| **Pending exchanges** | Paged request, reply and follow-up excerpts, selection and preview | All pending exchanges start selected across pages. Clear selection before a narrow scan. One approval may cover several provider calls |
| **Finding** | Cited examples, assessment, uncertainty, current evidence and saved decision | Investigate, confirm a concrete next step, discuss, reassess, dismiss or inspect a review. A discussion has no file-write action |
| **File review** | Target name and path, state, evidence, workflow check, diagnosis, uncertainty, diff and verification plan | The proposal view offers Reject, Revise and Accept. The accepted state exposes Apply. An applied review shows follow-up and Undo while the saved change is eligible |
| **Settings → Agent files** | Searchable Library grouped by five categories, source, affected workflows and integrity findings | Check whether the selected copy is installed, project-local or in the shared Library. Inspect definitions, possible call paths and changes before editing |
| **Progress** | Project review outcomes, weekly request and fix measures, change follow-up and audit results where available | Compare counts and denominators before comparing rates. Experiments provides access to synthetic scores and trial details |
| **History** | Findings and file changes, analysis runs, individual requests and Evolution events | Search a title, path or category. A stopped run can contain completed requests. A finding can have several reviews. Undo applies to one eligible review |
| **Docs** | Searchable offline manual and an eight-chapter practice tutorial | Practice decisions stay in the tutorial. The reader can resume an exercise after consulting a topic |
| **Codex** | An interactive native terminal in the active project | Returning to Evolution leaves the session alive. An existing session can still carry old instructions. Exit and start a fresh session for a clean test |

The [navigation manifest](../ui/navigation.ts) also feeds the built `navigation.json`. Discovery receives a small description of Obo's menu. A navigation fact can invalidate an earlier conclusion about where a feature was missing. It cannot establish what appeared on a user's particular screen.

### Which rows and counts belong together

[Queue logic](../ui/verification.ts) counts findings awaiting investigation or a confirmed change and adds proposed or accepted reviews that have no matching ready finding. This prevents a linked proposal from inflating the decision count. The verification count combines findings waiting for follow-up and independent applied reviews still needing a result. A paused schedule or a batch awaiting approval can draw attention independently of either count.

[Direction, Progress and History](../ui/evolution.tsx) answer different time questions. The briefing combines a snapshot with the last seven UTC dates, including the current partial day. Progress groups live activity in four seven-day periods. Resolved findings describe current state, including older resolutions. Direction shows up to three resolved examples. History preserves the broader record.

For example, suppose there are ten live requests, four rated, three rated successful, two successful fix tests, one recurrence and two inconclusive tests. The goal rate is **3/4**. The conclusive fix rate is **2/3**. The other six requests have unknown quality and two tests still need follow-up. A later rating belongs to the request's date. A later recurrence can reopen a finding whose earlier passing check still belongs to an earlier reporting period. Human decisions count actions, so they are an imperfect proxy for effort.

### Native terminal and usage

[CodexTabs](../obo/terminal.py) keeps one terminal per folder. The CLI starts in the selected directory with workspace write access and on-request approval, without the shared daemon or alternate screen. It receives no initial review prompt. The terminal keeps 10,000 scrollback lines and allows ten seconds for startup. Switching projects returns to Direction. Returning to the previous folder can resume its session. A missing CLI does not prevent use of Evolution.

The [usage panel](../ui/subscription.tsx) distinguishes account windows from locally recorded project activity. [Subscription code](../obo/subscription.py) asks the CLI for account readings without starting a model turn. Project totals count metered Codex replies to Obo requests, including evaluations, and exclude the interactive terminal. Account usage can include activity elsewhere. A missing reading is unknown. Remaining percentage, reset time and a pace estimate are different quantities. The reserve only guards scheduled work.

## 5. Discovery from transcript to decision

### Selecting the evidence

[The exchange query](../obo/discovery.py) orders visible messages within each source file. An eligible row is a user follow-up immediately after an assistant reply with an earlier user request. When several assistant messages occur, the preceding visible reply is the one paired. The same follow-up may become the next request. It should count only once as evidence for a particular correction.

The scan lookup joins all three references and the project and source. A change to any member can make the exchange pending again. Completed negative results are stored too. Without them every refresh could resend ordinary conversation indefinitely. An explicit recheck can revisit selected earlier negatives. An investigative replay has different semantics and preserves the original result.

### How a batch runs

```mermaid
sequenceDiagram
    participant U as Operator
    participant A as App
    participant H as History
    participant M as Model
    participant D as SQLite
    U->>A: Preview selected exchanges
    A->>H: Resolve turns and selected assets
    A-->>U: Show excerpts, hints, destination and planned requests
    U->>A: Analyse with preview token
    loop Each approved part
        A->>H: Recheck references and evidence version
        A->>M: Send instructions and JSON evidence
        M-->>A: Return patterns and citations
        A->>A: Validate the whole reply
        A->>D: Save accepted patterns and scanned negatives
    end
    A-->>U: Return run state, coverage and grouped findings
```

The preview starts with at most the configured batch size. For each long message the scan keeps the first and last 500 characters with a shortening marker. Assessment and diagnosis use the excerpt helper's larger default of 800 at each end. Information in the middle can disappear. The full serialized request has a separate 64 KiB limit. If it is too large, Obo repeatedly halves the number of optional matching hints. If it still cannot fit, it halves the group of exchanges and continues with the remainder. A single oversized exchange requires a narrower input. This preserves selected exchanges and explains why twelve exchanges can cost more than one request.

Previous titles and known categories appear under short aliases such as `P1`. Manual scans can omit prior hints. The plan records the earlier hints shown in the preview. New results in a run can help match later parts. A bad reply cannot partially commit its batch. Previously completed batches survive a later error or stop. Compare the run history with the remaining pending exchanges before retrying.

### Four independently callable operations

| Operation | What goes in | Valid useful result | Empty or unsuccessful result |
| --- | --- | --- | --- |
| Scan | Selected exchange excerpts, setup, optional prior titles and current assets | Cited findings with optional full assessments | Empty patterns mark completed negatives. Invalid structure fails the part |
| Assessment | Selected examples, known category or creation intent where applicable, setup and optional evidence | A full current assessment tied to the examples | Null assessment or a failed request can leave the previous assessment visible with a separate latest-attempt message |
| Diagnosis | One or more selected examples within the limit | A specific finding, explanation, uncertainty and check | Null finding leaves no new diagnosis. An existing assessment survives |
| Discussion | Current examples, question, compatible recent thread, approved optional context | One nonempty reply stored with local discussion context | A failed call should allow the draft to be retried. A changed outgoing context requires renewed preview |

A scan can supply an assessment in the same response. These operations do not imply a mandatory four-call chain. A user can start with a direct manual skill review even without a Discovery finding.

### Shape and meaning of a finding

Here is a minimal illustrative scan reply for an isolated example. The compact identifier refers only to an exchange present in this request.

```json
{
  "patterns": [
    {
      "title": "Wrong project installer",
      "observation": "The reply recommended npm install.",
      "expected_behavior": "Use pnpm for dependencies in this repository.",
      "citations": ["E1"]
    }
  ]
}
```

[The scan prompt](../obo/agent/system-prompts/discovery-scan.md) asks for semantic grouping across paraphrases and languages, preservation of scope and exceptions, and exclusion of acknowledgements or one-off details. [The parser](../obo/discovery.py) checks a different set of facts.

- The outer object has only `patterns`. At most 32 patterns can be returned. A new title is printable, nonempty and at most 240 characters. Each pattern needs an observation, expected behaviour and nonempty, distinct, supplied citation IDs. Separate gaps may share evidence.
- An existing match uses a known alias. A known classification constrains the match. A new titled pattern with an assessment requires at least two citations. Unsupported old broad categories have a compatibility path that skips the offending pattern.
- Ordinary groups require two distinct sessions to appear as recurring. A new-skill proposal can qualify through distinct substantive follow-ups within one conversation. Storing one example allows future matching without presenting a single ordinary correction as a recurring problem.
- A protected decision requires fresh recurrence evidence. The supplied quote must occur in the cited follow-up, be more than a reference taken from the title, and postdate the protected decision. Filtering out references can also remove the associated summary because the remaining citations may no longer support it.

A well-formed citation proves that the identifier was available. Whether the quoted words express a standing requirement still demands judgment.

### Full assessment and placement

The [assessment spec](../obo/agent/specs/assessment.md) and [validator](../obo/discovery.py) require exactly eight fields.

| Field | Contract and use |
| --- | --- |
| `classification` | One of Spec, Instruction, Skill, Harness or System prompt improvement. It chooses the kind of target to investigate |
| `target` | Null for a proposed new asset or unknown match. Otherwise a printable trimmed name up to 255 characters with no path separators. It cannot grant filesystem access |
| `status` | Needs review, Potentially resolved or Unclear. This is the model's assessment of the evidence |
| `new_asset` | Boolean distinguishing creation from an existing-asset proposal |
| `recommendation` | The scoped change, or what must first be verified |
| `reasoning` | How the cited observations support that advice |
| `exceptions` | Limits, counterexamples and remaining uncertainty |
| `next_step` | A concrete check and expected result |

Card placement combines that assessment with current evidence, user decisions, prior navigation facts, dismissal and fix history. An assessment of **Potentially resolved** alone cannot close the item. An outdated assessment, changed relevant fact or fresh correction can require investigation. Confirming a current next step leads to review. Dismissal preserves a separate history state. Reopening restores work without touching the file.

[Discussion history](../obo/discussion.py) admits only consecutive compatible turns up to the effective limit. A gap in compatible evidence or connection settings breaks continuity. The saved thread can be longer than the outgoing context. This prevents a model from continuing an old answer as though it applied to changed evidence.

## 6. Reviews, writes and recovery

### Three ways to change something

| Path | Permission and scope | What happens afterward |
| --- | --- | --- |
| Reviewed edit | A standing rule, a validated proposal and explicit approval of a particular diff | Apply writes the selected file. Undo is conditional on the applied version still being present |
| Direct Library edit | A writable item, local draft, checked diff and explicit save | The selected source changes and the inventory refreshes. The manual edit has its own previous version and reverse preview |
| New skill | A qualifying draft, valid skill metadata, reviewed destination and installation confirmation | Obo saves a local Library copy. The agent must separately load the intended copy for it to affect a task |

Interactive terminal edits belong to the CLI session. Obo can sometimes recognize an exact match to a proposed fix but cannot generally undo external work. Use the project's version history for such edits.

### From intent to a valid diff

A manual review selects supporting turns and optional counterexamples. At least one supporting turn must remain. A finding-based review additionally checks ownership of the examples, current finding version, category and file digest. An **exception** is recorded locally. **Uncertain** requests diagnosis. A **standing** rule permits a proposal.

The [review contract](../obo/contracts.py) requires `decision`, `reason`, `uncertainty`, `citations`, `instruction`, `task`, `expected` and `preserve`. The last three describe the test, the observable success condition and a behaviour that must survive the change. Citations must account for the supplied IDs. Only an `edit` may add `old` and `replacement`. A diagnosis-only request that returns an edit is downgraded to `needs_context` with its edit fields removed. A valid `no_change` by itself does not resolve a finding.

[Passage substitution](../obo/skills.py) requires one unique, nonblank original passage. Include a neighbouring line to disambiguate repeated text or anchor an insertion. A replacement may delete text. It must change the original, respect the selected range and leave excluded diagrams intact. Existing skill changes stay in the Markdown body and preserve the YAML header. Mixed line endings in the editable text require manual repair. The resulting file must fit the size bound.

The review UI puts the evidence next to the diagnosis and diff. Split and unified views show the same candidate. A local workflow check can flag effects beyond that file. A separate optional model review looks for risks and suggests a test. It omits the original chat and the first model's rationale, and can include related text by choice. This reduces the chance of simply repeating the editor's explanation, although both calls can share a model's blind spots.

### Durable review transitions

| Current state | Action or observation | Result and invariant |
| --- | --- | --- |
| Proposed or accepted | Reject with reason | Rejected. No write |
| Proposed or accepted | Revise replacement | Recompute diff, return to proposed and clear prior acceptance |
| Proposed | Accept | Recheck inputs and workflow, record binding and signature. Original bytes stay on disk |
| Accepted | Apply | Verify binding, scope, source, current text, mode and applicable workflow signature. Save applying intent before replacement |
| Applying | Reconcile | Desired bytes → applied. Original bytes → accepted. Unexpected state → conflict |
| Applied | Undo | Require the corresponding applied file and mode. Check reverse prompt assembly where applicable. Save undoing intent |
| Undoing | Reconcile | Original bytes → undone. Applied bytes → applied. Unexpected state → conflict |
| Conflict | Inspect current file and saved versions | Preserve later work. Use the reverse diff to recover manually |

The [acceptance binding](../obo/app.py) covers target, intent, evidence references, counterexamples, selected source, path, before and after text, and mode. An accepted sentence cannot silently authorize a different destination or replacement. A change to workflow context can require fresh acceptance even when the visible passage is unchanged.

### What survives a crash

SQLite and the filesystem cannot be committed as one transaction here. Obo records the intent and both versions first. [The writer](../obo/skills.py) checks the directory identity, reads the current text and mode, creates a private temporary file in that directory, writes and syncs it, preserves the mode, and checks the target again. It replaces the directory entry, syncs the directory and verifies the result. Reconciliation runs after the attempt and on recovery for applicable unfinished reviews.

This ordering distinguishes “crashed before replacement” from “crashed after replacement but before saving the final state.” Unexpected contents are a conflict. The checks narrow the race with another editor, but there is no cross-application editing lock. Avoid concurrent replacement. Custom ACLs and extended attributes fall outside the preservation guarantee.

Reviewed attachments must be regular UTF-8 files owned by the user, without hard links, symbolic links or special mode bits, up to 2,000,000 bytes. [Attachment validation](../obo/review_files.py) excludes Git metadata, private state and the active history. Native file selection can identify an eligible file outside the project. A line selection narrows transmitted file content. The local review can still retain the whole file.

### Why an applied edit still needs testing

[Verification](../obo/verification.py) compares the expected file, version and other applicable metadata. It can recognize an externally applied matching proposal or an installed draft. It cannot know that a fresh agent loaded that copy, that the relevant branch ran or that another instruction took precedence.

| Evidence | Visible consequence | Meaning |
| --- | --- | --- |
| Matching fix without a conclusive result | Awaiting verification | The change appears present |
| Worked | Resolved by user for a linked finding | A recorded observation supports this case |
| Problem recurred | Investigate | The behaviour returned. The file is left in place |
| Inconclusive | Remains available for verification | The test did not settle the question |
| Authorized model closure with matching quote | Model judgment | The reviewer found apparent coverage. Exclude this from successful task tests |
| Missing, changed or superseded fix | Recheck or reopen as applicable | Earlier evidence may no longer describe the active file |

A linked turn must postdate the fix. An observation can explain the task and result when a linked turn is unavailable. Standalone reviews have their own outcome with no finding to close. Undo changes bytes. Reopen changes a decision. Retesting after restoration preserves the earlier observation separately.

## 7. Agent files and the four harnesses

### Five asset categories

The Library is an inventory assembled from the active project, configured worktrees, Obo's packaged guidance, the local skill store, registered harnesses and relevant attachments. Identical installed and project guidance can appear as a single project copy. Installed guidance is read-only in the Library. The [configuration code](../obo/configuration.py) owns discovery and editing eligibility.

| Asset | Question it answers | Example and common mistake |
| --- | --- | --- |
| Spec | What result must be observable? | A response needs a check and an expected outcome. Writing a requirement does not implement its validator |
| Instruction | What rule should the agent follow, and when? | Prefer pnpm in this repository. Duplicating a rule cannot fix a loader that never supplied it |
| Skill | What reusable procedure should be available? | Produce a release SBOM and preserve a separate vulnerability scan. An identically named copy can contain different instructions |
| Harness | What selects evidence, invokes operations, checks output and manages state? | Discovery limits, batching, parsing and grouping. An overview diagram describes part of the workflow |
| System prompt | What assembled directions does a particular model operation receive? | A scan prompt combines evidence rules and response requirements. Putting diagnosis rules here can affect every scan |

### The count and each responsibility

There are **four built-in harness documents** in [Obo's agent package](../obo/agent/harnesses). The Library can display additional project files. The repository's [documentation audit](../harnesses/documentation-audit.md) is one such file. Arbitrary registrations and detected runners mean there is no fixed total for a user's Library.

| Built-in | Entry condition | Work and output | Boundary |
| --- | --- | --- | --- |
| [Discovery](../obo/agent/harnesses/discovery.md) | Authorized scan or user-requested analysis | Builds evidence, runs a selected operation and validates findings, assessments, diagnoses or discussion | A return value cannot directly edit files |
| [Asset integrity](../obo/agent/harnesses/integrity.md) | Inventory and integrity checks, optional explicit review | Inspects dependencies and assembled requests, classifies defects, can check quoted model findings | A suspected inconsistency needs review. An absent caller can mean incomplete coverage |
| [Continuous improvement](../obo/agent/harnesses/continuous-improvement.md) | Active project at startup, project changes, Evolution and periodic local checks | Reads integrity results, recent outcomes, usage, backlogs and previous studies. Ranks objectives and journals transitions | Local observation can run with no analysis connection. It cannot grant model access or rollout permission |
| [Self-Improvement](../obo/agent/harnesses/self-improvement.md) | An eligible objective or continuing investigation under the current priorities | Probes alternatives locally, writes and checks practice cases, requests authorized reviews or proposals, compares candidates, adopts supported changes when delegated, tracks trials and later evidence | Runtime code owns the allowed settings, editable guidance, fixed and held-out test data, scoring, release, probation and rollback rules |

The four documents have different jobs. The four operations inside Discovery are a separate count. The native terminal, provider defaults and benchmark dataset are separate components. The [Library test](../tests/test_configuration.py) checks which files ship as built-in harnesses.

### What is executable

The [Discovery loader](../obo/discovery_harness.py) reads exactly one TOML defaults block and requires the four prompt mappings to match the trusted operation definitions. It rejects unknown options, non-integers, out-of-range values and an inverted assessment range. A diagram cannot redirect an operation to another file.

| Setting | Default | Valid range | Why it matters |
| --- | ---: | --- | --- |
| `scan_batch` | 12 | 1–64 | Trades request count against size and grouping reliability |
| `scan_output_tokens` | 6,000 | 256–32,000 | Gives the API room for several findings. The Codex path ignores this field |
| `previous_pattern_limit` | 64 | 0–128 | Earlier categories and titles help match patterns but consume context |
| `discussion_turns` | 8 | 0–32 | Limits consecutive compatible history. Zero omits previous turns from the request |
| `assessment_min_examples` | 2 | 2–8 | Sets the minimum evidence selection for reassessment |
| `assessment_max_examples` | 8 | 2–8 | Bounds how many examples enter one assessment |
| `diagnosis_max_examples` | 8 | 1–8 | Allows a focused single-example diagnosis |

Project overrides take precedence over loaded defaults. A version snapshot includes settings and dependencies such as source, implementation identity, prompt mappings and text, request limits and setup. Restoring historical settings uses today's loaded implementation. Reproducing the original run also depends on the historical code, prompt versions and provider.

### Diagrams, traces and local checks

[Diagram parsing](../obo/architecture.py) supports a bounded, acyclic top-down subset of Mermaid, up to 16,000 characters, 32 nodes and 48 edges. Metadata can identify a step's notes, assets, code references, synthetic sample or declared behaviour. Labels render as text. Cycles, unknown node references and unsupported layouts cannot silently define an execution order. The parser never executes the diagram.

[Behaviour outlines](../obo/semantics.py) organize observations into Execution, Data, State, Concurrency, Constraints and Failures. They distinguish declared rules, inferred behaviour and unknown effects. Tree-sitter support spans Python, JavaScript, TypeScript, Rust, Haskell, C++, Go, Java, Ruby, Bash and PowerShell. Scope is bounded. Dynamic dispatch, wrappers and omitted branches can hide effects.

[Prompt route tracing](../obo/routes.py) has narrower coverage. It follows supported Python, JavaScript and TypeScript call sites, bindings, literal loaders and simple control flow within one checkout. The display is bounded to 12 paths of up to 24 calls. A confirmed static reference establishes that a call names a prompt. Only runtime evidence could establish that this branch actually ran. A dependency changing beneath an unchanged diagram is a reason to review it.

[Step editing](../obo/harness_steps.py) binds a change to the selected version and available fields. Descriptions affect the explanation. A bounded settings change can affect execution when loaded. A model proposal cannot choose new filenames or arbitrarily rewrite the runner. Registration saves a reusable file reference. Removing a registration leaves its underlying file in place.

[Asset integrity](../obo/integrity.py) separates reproducible failures such as a broken include from suspected overlap and unknown coverage. An optional semantic review sends selected evidence and rechecks versions. It can return up to eight findings with supplied asset ID, exact contiguous quote, reason, action and check type. A fabricated quote invalidates the review. A matching quote locates evidence but cannot validate the conclusion.

## 8. Model contracts and data boundaries

### How a request is assembled

[Guidance](../obo/guidance.py) gives each workflow its own trusted template. [Composition](../obo/composition.py) resolves ordered references to shared instructions and specs, including conditional blocks for inputs such as saved steps or route evidence. Class and status lists come from the runtime vocabulary. The response placeholder expands to the job's [wire format](../obo/contracts.py). A project file selected as evidence stays in the evidence payload.

The distinction matters when debugging a bad answer. If a rule is wrong everywhere, inspect the shared instruction. If it applies to one operation but appears in several, inspect template placement. If the preview omitted a needed optional block, inspect selection conditions and the input that activated them. If the prompt was correct but an invented citation passed, inspect the consumer's validator. Editing prose would leave the last defect in place.

Local workflow checks exercise affected condition combinations, assemble synthetic API and Codex envelopes and check required sections, boundaries, vocabulary, request size and fingerprints. Broken dependencies, loops, duplicates, split instructions and recognized contradictions can prevent approval or saving. Warnings can require acknowledgment. Neighbouring project text and inferred call paths have limited coverage. A green structural check predicts neither semantic agreement nor provider quality.

### Which prompt owns each answer

The snapshot ships fifteen [system prompts](../obo/agent/system-prompts). This inventory answers a different question from the harness count. Some harness operations are local, several use different prompts and projects can supply additional detectable prompts.

| Prompt file | Responsibility | Result boundary |
| --- | --- | --- |
| [discovery-scan](../obo/agent/system-prompts/discovery-scan.md) | Group reusable gaps and match earlier patterns | Cited patterns, including an empty list when appropriate |
| [discovery-assessment](../obo/agent/system-prompts/discovery-assessment.md) | Judge what kind of improvement the evidence supports | Full assessment or null with citations |
| [discovery-diagnosis](../obo/agent/system-prompts/discovery-diagnosis.md) | Explain a specific problem and uncertainty | Cited diagnosis or null finding |
| [discovery-discussion](../obo/agent/system-prompts/discovery-discussion.md) | Answer the user's question in context | One reply string |
| [file-review](../obo/agent/system-prompts/file-review.md) | Assess a selected non-skill file against the requirement | Review decision with at most one passage replacement |
| [skill-review](../obo/agent/system-prompts/skill-review.md) | Review a local skill with supporting and contrary evidence | Review decision restricted to the body |
| [skill-draft](../obo/agent/system-prompts/skill-draft.md) | Turn a supported recurring procedure into a new skill | Cited complete draft or null. Saving is separate |
| [harness-change](../obo/agent/system-prompts/harness-change.md) | Suggest a bounded change to an available step | Reason and permitted changed fields |
| [workflow-review](../obo/agent/system-prompts/workflow-review.md) | Independently inspect a diff for consequences | Up to five risks and a proposed regression check |
| [integrity-review](../obo/agent/system-prompts/integrity-review.md) | Check selected assets for semantic problems | Quoted findings and review limits |
| [discovery-audit](../obo/agent/system-prompts/discovery-audit.md) | Review a sampled operation using its original evidence | Issue label and example position |
| [problem-review](../obo/agent/system-prompts/problem-review.md) | Explain aggregate evidence and suggest how to investigate | Advisory problem, optional cause and fix, required check |
| [experiment](../obo/agent/system-prompts/experiment.md) | Predict a change worth comparing | One bounded proposal or a decline |
| [practice-case](../obo/agent/system-prompts/practice-case.md) | Write a synthetic case and contrasting control for an observed weakness | Two to four examples per item with a decision for each, or a decline |
| [practice-check](../obo/agent/system-prompts/practice-check.md) | Decide each practice item without the writer's answer key | One decision per item. A disagreement rejects the case |

### Connections

| Mode | Transport and authority | Limits or failure handling |
| --- | --- | --- |
| Off · local only | Local search, inventory, checks, saved records and manual editing remain useful | No analysis sender. The independently launched terminal retains its own connection |
| Codex subscription | [Adapter](../obo/codex.py) checks ChatGPT sign-in and starts an ephemeral read-only `codex exec` in a temporary directory. The assembled instructions go into a temporary file and JSON evidence goes to stdin | Default 120 seconds. User configuration, skill injection, shell, search, plugins, hooks and other features are disabled for this call. CLI scaffolding can add context beyond the preview. No fallback to an API key |
| Chat Completions API | [Model client](../obo/model.py) sends system instructions and a JSON user message to a configured endpoint ending in `/chat/completions`. Remote calls require HTTPS. Plain HTTP is limited to loopback | Default 45 seconds, JSON object response and complete stop required. Optional credential is read by an `OBO_` environment variable name. Authentication, quota, malformed responses, truncation and timeout have failure paths |

[Shared limits](../obo/agent/model-requests.toml) set ordinary API output to 1,800 tokens. Scans have a separate API setting. The serialized input ceiling is 64 KiB. The API checks the response body size and the CLI adapter limits the final answer. A token allowance cannot override a byte limit. There is no silent retry or endpoint redirect in the API sender.

### What can leave the machine

| Activity | Provider-visible material | Important boundary |
| --- | --- | --- |
| Index, search, inspect, local integrity, verification, local probes | None from these operations | Local activity can still read private files and save sensitive state |
| Manual Discovery | Approved excerpts, menu context, optional earlier titles, selected current assets, question or compatible history as appropriate | Check the outgoing selection. Names, paths and quoted passages can themselves disclose information |
| Scheduled scan | Pending excerpts, earlier matching hints and setup | No manual current-asset selection. Consent covers existing and future eligible exchanges |
| Manual file or skill review | Selected turns, counterexamples, selected file or excerpt, optional saved step and applicable workflow information | Turns can be complete. File line limits do not redact the selected conversations |
| Automatic source review | Confirmed requirement, title, examples and one matching source or excerpt | This is separate consent. A previously linked source can be outside the project |
| Integrity or workflow second opinion | Selected asset text or applicable diff, optional related context | This is an additional request even if the original proposal already used a model |
| Benchmark, comparison and validation | Synthetic cases, prompts, settings or setup needed for the operation | Expected labels and local scoring logic stay out of the replay input |
| Problem review and experiment planning | Aggregates, priorities, relevant limits and permitted structured results. A discussion planner also gets the synthetic reference cases with their replies and expected decisions, the editable prompt and any matching review. A planner sees the practice case its study targets | Neither requires raw conversations. Held-out keys stay local |
| Practice case writing and check | The writer gets the operation, defect type, counts, any advisory review and earlier practice outcomes. The check gets the synthetic examples alone | No conversations, fixed or held-out cases. The check never sees the writer's decisions |
| Live audit | A sampled original input and validated reply, potentially including shared file text or discussion history | Explicit permission allows resending real evidence even under Manual scanning |
| Empty-scan recheck | Unchanged excerpts from the original unrated scans | Requires its own permission. Omits matching hints and assets. Preserves original outcomes |

The word **local** describes where a particular operation runs. It is important to check other enabled operations in the same window. For example, a five-minute local integrity scan can run while a separately authorized audit sends a sample. An API call to a local endpoint also leaves the Obo process. The endpoint's own retention policy lies outside this codebase.

### Evidence recorded for later comparison

[Execution records](../obo/outcomes.py) start before a real Discovery request and cover validation and saving. They track operation, units, comparable scope, timestamps, state, automatic or trial origin, version, settings, model label, prompt and contract fingerprints, component versions where identifiable, input digest, relevant asset digest, linked patterns and available usage. A failed validation can therefore count as a failed request even if transport succeeded.

The execution record is deliberately narrower than a full replay log. A fingerprint can show that inputs differed but cannot reconstruct the missing prose. The validated reply used for sampling is transient in the execution object. Other tables can still retain substantive results, conversations or file copies. The subscription label does not guarantee the same underlying model across runs.

## 9. Scheduling and authority

### Three clocks and their purpose

| Trigger while Obo is open | Work | Why separate it |
| --- | --- | --- |
| View changes and roughly every minute | [Verification queue](../ui/verification.ts) rechecks files in the active scope | External edits and missing fixes matter even with all analysis off |
| Project readiness, entering Evolution and roughly every five minutes | [Local check hook](../ui/evaluations.tsx) runs integrity and continuous improvement | Suggestions and experiments can be inspected without spending model quota |
| Startup or scope change and roughly every minute with scheduling enabled | [Schedule hook](../ui/automatic.tsx) refreshes the active project, evaluates triggers and dispatches eligible work | A short polling interval allows notifications, bounded work and resumable evaluations across both tabs |

These are UI timers. Open dialogs can defer work and closing the app stops it. The shell has an additional five-minute refresh for visible idle Evolution when there is no schedule scope. Development reload avoids initiating an extra startup analysis. Each tick checks eligibility. Many ticks require no provider call.

### Default authority and dispatch order

[Schedule defaults](../obo/automatic.py) are Manual, source review off, evaluation off, live audit off, delegated adoption and empty-scan recheck off. Without a model connection, the experiment policy defaults to local checks only, and an explicit model policy is rejected. Practice cases default to on but take effect only while model comparisons are enabled. The experiment policies are local checks only, model comparisons, delegated batch trials and delegated adoption. Only delegated adoption lets Obo save a supported change itself. Notify indicates a ready batch but leaves selection and approval to the operator. Automatic permits unattended scanning. The Settings UI resets scan scheduling to Manual and the experiment policy to its default on connection, history or worktree changes. Inspect the other permissions independently.

The default triggers are five distinct pending conversations, twelve pending exchanges, a compaction after pending evidence in that session, or fifteen minutes since the latest visible project message. A zero numeric threshold disables that trigger. A deferred unfinished batch can qualify before the normal thresholds are met again. **The exchange trigger and maximum batch size are separate settings** even though both start at twelve.

[The dispatcher](../obo/app.py) checks the schedule identity, refreshes the index and checks the connection and folder availability. Before the pause and allowance, it checks any adopted change on probation. That costs no requests. A restore ends the check, so the next one uses the earlier configuration. It then checks the pause and allowance. Its effective order is as follows.

1. Process a due automatic scan oldest first. Splitting and evidence checks follow the manual path. A scan can use several of the day's remaining requests. A pilot in its trial phase permits one candidate part per check.
2. When no scan is due, attempt one eligible automatic source review, if enabled under Automatic.
3. If that did not take the slot, advance a separately authorized scheduled benchmark.
4. Next, advance reviewer calibration or a live audit if authorized.
5. Finally, advance eligible Self-Improvement work under its policy. A quality study first writes and checks its practice case, then plans and replays. It uses at most one provider request per available check. A long comparison spans checks, restarts or UTC days.

The default allowance is **ten scheduled attempts per project per UTC day**. The database reserves an attempt and sets an interruption marker before sending. Even a crash after reservation can consume an attempt. This conservative accounting avoids resending something that might already have been billed. Errors and explicit stops can leave scheduled work paused. A new allowance does not repair a bad credential. Manual requests are separately approved and fall outside this scheduled count.

For subscription use, an optional 1–99% reserve guards scheduled requests. Zero disables it. A reported window at the reserve or missing readings can pause work. An in-flight request may cross the threshold.

### Automatic source review

[Automatic review](../obo/auto_review.py) considers a confirmed, current and eligible requirement. It looks for a single linked file, a named local skill or an unambiguous tracked project match. It can attach the project match. A detached source suppresses automatic reselection for that confirmation until another is linked. Ambiguity returns the decision to the operator.

The request can include up to eight example excerpts and one file, sent in full up to 24,000 bytes or as selected lines for a longer file. A signature covers the evidence, confirmation, target, mode, connection and review policy so identical work can be skipped. On return Obo checks that the file, decision, card and fix still match.

**Diagnose and propose edits** can produce a review. **Propose edits and auto-resolve** additionally allows a `no_change` judgment with matching citations and a supporting quote of at least eight characters found in the supplied passage. The resulting record keeps the judgment, model, quote and rationale. It can be reopened on drift. Neither policy approves a proposed edit or applies it.

## 10. How Obo improves Discovery

### Goals, objectives and evidence

A **goal** is an enduring preference. An **objective** is a particular opportunity supported by current evidence. A **study** compares a specific alternative. An **investigation** follows a reviewed problem even after it leaves the rolling list of objectives. A **trial** temporarily exposes real requests to an approved setting. **Adoption** changes the saved setting for future work.

The [mandate](../obo/evolution.py) stores five ordered goals for the project and history folder. All five must be represented once, at least one enabled, with the expected revision. This prevents a stale editor from overwriting a later decision. Operators reorder or suspend these goals. Evidence produces the individual objectives. The current editor has no free-text objective builder.

| Default order | Success criterion | Easy way to misread it |
| --- | --- | --- |
| 1. Improve accuracy and reliability | Fewer misses or failures on comparable work without a benchmark loss | Fewer findings could mean missed feedback |
| 2. Reduce human intervention | Fewer repeat corrections and reopenings without higher recurrence | Fewer actions could mean less work arrived |
| 3. Expand agent capabilities | Recover useful omitted context and improve recall while retaining precision | Supplying more text alone demonstrates only capacity |
| 4. Reduce unnecessary computation | Fewer requests with exact grouping and acceptable latency | Larger batches can drop examples or merge unrelated issues |
| 5. Improve execution speed | Less time per exchange without more failures or missed goals | A different provider or easier workload can change latency |

[The local review](../obo/improvements.py) builds synthetic requests in memory, looks for incomplete context, reads comparable outcomes and evaluation results, and checks whether a backlog makes a larger batch worth exploring. [Evolution](../obo/evolution.py) combines this with integrity, audit and follow-up evidence. The journal records transitions and assessments. An objective can retire because evidence aged out. Retirement supplies no proof of success.

Examples of the actual trigger rules follow.

- For each operation, examine up to 20 recent non-running, non-trial requests under the current configuration over 30 days. Two or more missed goals or two or more failed requests can produce separate suggestions. Missed discussion goals carry aggregate counts so a problem review can reach the planner.
- Two next-step edits or reopenings in 30 days can surface repeated manual correction. Count the affected findings as well as the actions.
- For ten comparable completed scans, compare the mean of the five newest per-exchange times with the previous five. A slowdown requires the new mean to exceed both 1.5 times the old mean and the old mean plus 0.1 seconds.
- Three latest non-running scans within 30 days, all completed outside trials under the same configuration, with zero findings and no conclusive ratings, raise a question about missed feedback. A previous configuration is identified explicitly.
- Longer discussion history becomes worth automatic exploration when measured compatible requests could actually have carried extra turns. A hypothetical improvement on a synthetic example alone says little about frequency in practice.

### Problem review and the empty-scan investigation

[Problem review](../obo/problem_review.py) can request one advisory opinion using the priority and aggregate diagnostics. The contract has four fields, `problem`, `cause`, `fix` and `check`. A check-only reply leaves both cause and fix null. A matching signature reuses advice. Changed evidence for the same objective waits at least seven days after the last review. This bounds repeat spending and preserves the distinction between observation and hypothesis.

Consider three apparently empty scans. They might have missed a correction, or all three might have correctly contained nothing reusable. [Investigation logic](../obo/investigations.py) handles this ambiguity explicitly.

| Evidence or event | What Obo does | Reason |
| --- | --- | --- |
| Reviewed problem identified | Retain the original scan IDs and state across restarts and changes to the objective list | A rolling list can drop a case before there is enough evidence to close it |
| All three originals rated Goal met | Mark the suspicion disproven for this group | One good result cannot clear the other two |
| Recheck permission enabled | Reconstruct eligible unchanged excerpts and replay up to three original unrated scans without earlier titles or assets | A second opinion can point to overlooked evidence. It cannot rewrite the original rating |
| Comparisons authorized | Test one synthetic known correction and a similar no-change control | A more aggressive detector could appear to improve recall by flagging everything |
| Control fails | Block further recall expansion | Resolve false positives first |
| Both tests pass | Seek original ratings. A rated miss can justify a broader recall comparison. A disagreement needs inspection | Synthetic success cannot settle the original conversations |
| Correction missed, control passes | Compare a bounded change with baseline | A reproducible target and guard against over-reporting now exist |
| Unsupported or regressing proposal | Allow at most one different follow-up comparison after a rejection or inconclusive result | Two attempts bound the search. A decline or repeated proposal can end it earlier |
| Supported candidate | Show Needs approval, or adopt under delegated adoption. Track adoption of the exact candidate | Passing cases cannot grant production authority. Only the operator's policy can |
| After adoption | Monitor for three later successful scans rated Goal met. A failure, miss or linked correction can reopen the case | A setting deserves credit only after relevant later observations |

Unavailable evidence, stale configuration, disabled comparisons or aged evidence can block work. A paused goal suspends the relevant work. Other investigations use different measures. Request failure recovery looks for three later completed requests. Speed uses five later scans. Repeated corrections follow successful verification of each affected finding. A recovered service can complete three calls while still giving poor answers.

### Live audits

[Live auditing](../obo/live_audit.py) is separately enabled. It starts with five synthetic calibration cases, one legitimate empty scan and four planted defects. A mismatched label blocks live audits for that configuration and reviewer suite for the rest of the UTC month. This small gate can catch a broken reviewer. It cannot establish independent judgment when both calls use the same provider.

The sampler takes completed requests 1, 6, 11 and so on per operation. Its in-memory queue holds eight samples, drops the oldest when full and expires entries after one hour. An oversized sample is skipped. Saving settings, switching project, deleting reviews or closing clears pending samples. Clearing a discussion discards pending discussion samples.

The reviewer supplies a label and a one-based example position, or null for a clear result. **Missed**, **inaccurate**, **unsupported** and **unnecessary** are defect types. **Uncertain** and **consequential** call for attention. A clear judgment leaves the human rating untouched. A defect needs a linked correction, recurrence or missed goal to support an objective. A human Goal met rating overrides that signal for planning. Audit records store the label and reference alongside usage and timing. The original sampled body is absent from the audit record.

After an audit-driven adoption, Obo watches for the same operation and defect type over 30 days up to the next adoption. A corroborated repeat can reopen investigation. Its effect is to direct attention, without automatically restoring a setting. Only the probation of a delegated adoption restores a setting, and only on its own live measures.

## 11. Experiments, scoring and rollout

### Keep the proposer and the judge separate

```mermaid
flowchart TD
    Signal[Observed problem or unmet goal] --> Probe[Local measurement]
    Signal --> Practice[Write and check a practice case]
    Practice --> Planner
    Practice --> Replay
    Probe --> Options[Compute allowed values]
    Options --> Planner[Planner selects one change or declines]
    Planner --> Replay[Replay baseline and candidate]
    Replay --> Score[Local answer keys and regression checks]
    Score --> Stop[Rejected or inconclusive]
    Score --> Validate[Additional validation where required]
    Validate --> Review[Review supported result]
    Review --> Adopt[Explicit settings adoption]
    Review --> Pilot[Authorized bounded trial]
    Score --> Delegated[Delegated adoption on probation]
    Pilot --> Delegated
    Delegated --> Restore[Restore on a live regression]
    Pilot --> Observe[Observe comparable live requests]
    Adopt --> Observe
    Delegated --> Observe
    Observe --> Revisit[Reopen, stop a trial or consider adoption]
```

[Self-Improvement](../obo/self_improvement.py) constrains a proposal before asking for it. The planner sees the operation, objective, priority, measurements, allowed inclusive ranges, relevant current settings and up to three comparable earlier structured results. Its answer must have exactly `field`, `value` and `hypothesis`. A decline uses two nulls. A change must use an allowed field and a different integer within bounds. A complete configuration is validated again.

The permitted subset is smaller than the settings editor. Examples include earlier matching hints, an API scan reply allowance, the maximum assessment or diagnosis examples, a discussion window reachable by the fixture, or a bounded larger scan batch. The planner cannot pick the model, raise the budget, supply answer keys or remove rollback conditions. A provider outage can require a different intervention.

**A discussion objective without a context probe can also test a guidance edit.** Missed goals and audit defects qualify. The study first replays the four discussion reference requests under the installed guidance. The planner then receives those synthetic cases with their replies and expected decisions, the text it may edit and the cause, fix and check of a matching problem review. A pending review runs first. The answer adds a fourth key, `guidance`. It is either null or a `file`, an `old` passage of 8 to 600 characters that occurs exactly once, and a `new` passage of up to 600 characters. Field and value must then be null. Neither passage can contain braces, so includes, conditions and the response reference stay fixed. The edited sources must still render.

[The harness](../obo/discovery_harness.py) allows only files whose text reaches no other response prompt. For discussion that is the system prompt alone. The shared Discovery instructions also reach scans, assessments and diagnoses, which the study would leave untested. The edit lives in the candidate configuration and changes its prompt versions, so baselines and earlier results stay separate. Once Obo loads the saved text, its version matches the candidate. Development mode reloads on save. An installed app needs a rebuild and reinstall. Live requests never use an unsaved edit.

The baseline replies used for diagnosis become the measured baseline, so the request count is unchanged. A reference gain then moves the study to [held-out decisions](../obo/discussion_validation.py). Four discussions ask the reference question about new topics. Two repeat a named project rule and expect CHANGE. Two are one-off or explicitly temporary and expect KEEP. Each side answers them twice, with case and side order reversed on the second pass. Support requires more correct answers than the baseline, all eight correct, no added false CHANGE answers, no loss of repeatability, complete token counts and time and tokens per request within 150% of the baseline. A setting change from the same study keeps the five-policy memory check.

Operator adoption of an edit is a [checked Library edit](../obo/app.py). Obo requires a supported study under the current configuration and one Obo checkout in the project whose file matches the tested source. The operator reviews the diff and workflow warnings and saves. Installed copies are read-only. Under delegated adoption, Obo instead saves the edit in the project's configuration, as described below.

### Practice cases choose the experience a comparison needs

The fixed audit cases describe one checksum policy. They can miss the weakness that a live audit or a missed goal revealed. A study that passes such a case proves nothing about that weakness, and one that fails it may be measuring the wrong thing. [Practice cases](../obo/practice.py) let Self-Improvement decide what synthetic experience the next comparison needs. They improve Obo's evaluation data. On their own they do not change Obo's [self-improvement level](recursive-self-improvement.md).

A quality study for one operation qualifies before planning. The study comes from a corroborated audit defect, repeated missed goals or an empty-scan investigation. Studies for cost, speed, capacity or request failures do not qualify. If an open case exists for the same operation and weakness, Obo reuses it. Otherwise it writes one, unless two attempts for that weakness have already failed under the current configuration.

| Step | Request | Outcome |
| --- | --- | --- |
| Write | The [writer](../obo/agent/system-prompts/practice-case.md) gets the operation, defect type, counts, any advisory review and earlier practice outcomes | Malformed output is rejected. A decline ends the attempt |
| Screen | None | Rejects equal decisions, a case on the wrong side for the defect, wording shared with a fixed or held-out case and a duplicate |
| Check | The [check](../obo/agent/system-prompts/practice-check.md) decides both items in an order set by their content | Any disagreement with the writer rejects the key. Scans and discussions compare change against no change. Assessment and diagnosis compare the category |
| Replay the case | The current version's own Discovery request | A pass means the weakness was not reproduced |
| Replay the control | The same request with the control | A failure means the pair cannot isolate the weakness |

An admitted case targets its study. After the operation's reference cases, each side of the comparison replays up to one retained guard, the practice control and the practice case. That adds up to six requests to the comparison. The verdict keeps the [existing regression rule](../obo/assurance.py). The target becomes `practice_case`, and support also requires every control to pass. A guidance edit still needs the held-out decisions afterwards.

After the study, Obo records the result on each case it replayed. A case the current version passes in the comparison becomes a regression guard, and so does one passed by a candidate Obo later adopts. A case that two comparisons fail to solve retires. Obo keeps four guards per operation and replays the least recent guard first. The operator can retire any open case or guard in Experiments. **Write practice cases** in Settings stops both writing and replay. Writing requests are charged to the study's priority.

A practice case can add a requirement. It can make an unsupported change look supported only through a wrong key, which needs the writer and the blind check to make the same mistake. Adoption stays with the operator unless the operator delegated it. The planner cannot edit the writer, the check or any scoring rule, and both prompts always use the installed text.

### Delegated adoption completes the loop

With delegated adoption, the default once a model is connected, [integration](../obo/integration.py) applies supported changes without per-change approval. This is the Integrate stage that makes Obo [fully L3](recursive-self-improvement.md). Adoption runs in the improvement cycle, when a scheduler check reaches Self-Improvement or Evolution opens. Probation is also checked at the start of every scheduler check.

| Step | Rule | Why |
| --- | --- | --- |
| Select | The newest supported study of the exact current configuration that no adoption has used. Batch studies go through the pilot instead. The candidate's version must still match | A change supported under another configuration was not tested against this one |
| Wait | Nothing is adopted while another change is on probation or a batch or discussion trial runs | A new configuration would end the trial and mix the evidence |
| Apply | Save the tested settings. Append a guidance edit to the configuration's list of adopted edits, at most four. Record the change in History with the same boundary as an operator adoption | Later studies start from the adopted configuration. Investigations and follow-up see the same record |
| Probation | Watch completed live requests of the changed operation under the new configuration, after the boundary | Three requests are a short, cheap check. They do not prove a gain |
| Restore | A missed goal, a failed request, a correction or recurrence, or time or tokens per request above 150% of up to 20 earlier requests restores the earlier values. The cost test needs three requests on each side. Scans compare per exchange | The same signals the follow-up uses to flag a regression |
| Keep | Three completed requests without those signals end probation | The next change can then be adopted |
| Batch | A deployed pilot becomes the saved scan limit and needs no further probation | Three larger batches already passed the pilot's live checks |

Live scans, assessments, diagnoses and discussions compose their prompts from the installed guidance plus the adopted edits. A candidate edit applies after those edits, and the planner sees the text in effect. Restoring an edit removes the edits tested on top of it. The operator can restore any adopted change, which leaves later changes to other values in place. At startup, Obo drops saved edits that no longer match the installed text and records this. A configuration change by the operator during probation ends the watch and keeps the change.

The planner, the practice case writer and check, the problem reviewer and the auditor never read adopted edits, because editable guidance must reach exactly one Discovery operation. Scoring, held-out data and these rules are code. Obo therefore cannot change its improvement mechanism, which keeps it below L4.

### Which checks answer which question

| Check | Design and typical cost at defaults | Evidence it provides |
| --- | --- | --- |
| Local context probe | Build alternatives in memory, zero provider requests | Whether different limits change available context or projected calls |
| [Scan benchmark](../obo/benchmark.py) | Twelve [versioned exchanges](../obo/evaluation/discovery.json), five category pairs and two negatives. Twice in order, once reversed, once split into two groups. Five requests | Exact grouping, classification and sensitivity to input order or batch boundaries |
| [Scheduled evaluation](../obo/evaluation_watch.py) | Initial baseline of 17 requests, five scans and four each for assessment, diagnosis and discussion | Detects changes in affected operations. At a daily cap of ten this baseline needs at least two UTC days |
| [Manual comparison](../obo/comparison.py) | Both complete configurations, normally 34 calls. Paired positive and negative cases for non-scan operations | Shows tradeoffs by operation. A manual settings change can also be adopted without evaluation after confirmation |
| [Planner-led comparison](../obo/self_improvement.py) | One planning call plus baseline and candidate replays. Normally 11 calls for scan quality, 9 for a non-scan operation or 13 for a larger batch | Tests one hypothesis. A decline ends planning without a scored change. A discussion study can decline after its four baseline calls |
| [Practice case](../obo/practice.py) | Up to four calls to write, check and replay the pair on the current version. Up to six more in each comparison that replays it | Whether a change fixes the observed weakness without failing its control or an earlier solved case |
| [Targeted audit cases](../obo/audit_cases.py) | Four extra calls for baseline and candidate on a defect and control | Requires a changed target request, a previous miss repaired and a passing control without measured regression |
| [Held-out discussion validation](../obo/discussion_validation.py) | Twenty additional calls. Five policies twice per side with case and side order reversed | Tests transfer to separate tasks, repeated correctness and resource overhead |
| [Held-out decision validation](../obo/discussion_validation.py) | Sixteen additional calls for a guidance edit. Four decisions twice per side with case and side order reversed | Tests whether an edit chosen from visible reference failures transfers to unseen decisions without new false positives |
| Offline optional instruction selection | Pasted paired scores, at least 20 training and 10 independent test pairs, no model calls | Estimates when omitting an optional section might help. Sparse, unseen or tied contexts retain it. No live policy change |

Costs can change with input splitting, early stops or a planner decline. Evaluations use synthetic conversations. The separate live audit and permitted empty-scan replay are the paths that can re-expose earlier real evidence.

### Scoring details

A scan prediction is keyed by category and the exact set of cited case IDs. Successful grouping can survive a wording change to the title. A wrong category can count as both an extra prediction and a missed expected group. A singleton or duplicate can reduce precision. For five expected groups, one missing group reduces recall by twenty percentage points.

- **Precision** divides correct predicted groups by predicted groups. **Recall** divides correct groups by expected groups. If no predictions exist, precision is undefined.
- **Repeatability** compares predictions across identical runs by intersection over union with multiplicity. The same comparison against reversed and split inputs measures order and batch agreement. Two empty predictions give no agreement score.
- **Decision accuracy** and **memory** can move independently. Remembering a code does not ensure the model chose the correct action. False positives and missing measurements remain visible.
- [The quality verdict](../obo/assurance.py) rejects a measured regression. An unchanged request, tie or failure to improve a required target is inconclusive. A supported result requires a measured gain without a measured loss. The stricter batch and discussion checks add separate conditions.

A stopped manual comparison saves no partial score. Scheduled studies can save validated synthetic replies and advance later. Baselines are comparable only under the relevant operation, configuration and suite identities. When a shared prompt changes, several operations can require evaluation. A changed file that the running installation never loaded cannot explain a change to its assembled prompt.

### Two temporary production policies

| Decision | [Larger scheduled scan batches](../obo/pilot.py) | [Longer discussion history](../obo/history_trial.py) |
| --- | --- | --- |
| Eligibility | Current limit 6–23, two full comparable scans among up to 20 in 30 days and at least one with more queued work | Current eight-turn configuration, supported validated eight-to-twelve study, comparison permission and recent evidence of affected requests |
| Candidate | Up to twice the original limit, capped at 24. Manual scans retain their setting | Up to twelve compatible turns only where additional history fits. Stored default stays at eight |
| Independent gate | Reference and reserved cases in both orders. Exact groups, fewer calls every replay and total candidate time at most the larger of one second or 125% of baseline | Higher held-out accuracy, ten correct candidate answers, complete usage and acceptable time and token cost |
| Authority | Automatic mode plus explicit delegation of a passing evaluation or an eligible delegated trial policy | Explicit project approval for the supported study. Under delegated adoption, Obo saves twelve instead and watches it on probation |
| Exposure | One candidate request per check during the first three qualifying larger batches, then monitored eligible runs | Existing discussion requests only, ending after ten longer requests or 30 days |
| Early stop | Failure, interruption, reported missed goal, excessive latency, withdrawal or scope change. Authority expires 30 days after evaluation | Failure, interruption, missed goal, linked correction, recurrence, excessive overhead, withdrawal or scope change |
| Result | Old limit resumes when delegation ends, unless delegated adoption saved the larger limit. Already saved findings remain | Consider adoption only with sufficient live evidence. The operator separately adopts twelve |

For a batch, the live latency cutoff is the larger of one second and 1.5 times the baseline median seconds per exchange multiplied by the larger request's exchange count. For discussion, [follow-up](../obo/followup.py) compares affected requests. With at least three per side, mean time or tokens above 150% can flag overhead. Time must also rise by more than 0.1 seconds. A recommendation to adopt needs complete timing and tokens, at least three fully rated requests per side, a baseline miss, all longer goals met and no regression. Unequal workloads and related questions still limit causal inference.

## 12. Design history and failure evidence

The history below distinguishes observed failures, measured limitations, design changes and deliberately constructed tests. Commit IDs are local Git references. Where the record supplies only a change, the rationale explains the consequence of that design. It does not attribute a motive to the author or claim a measured improvement.

### A real failure that hid the operator's next action

**Recorded regression · [reassessment incident and reproducer](plans/2026-12-29-fix-discovery-reassessment.md) · fix `2844934`.** A finding had old advice. The user chose Analyse. A model could return no qualifying improvement, or the request could fail. Neither outcome replaced the saved assessment. Once the transient message disappeared, the old assessment remained stale and the UI's freshness condition hid **Still an issue**. The user had paid the cost of reassessment and could end up looking at the same screen with no way to confirm the problem.

The browser regression originally timed out waiting for **No improvement found**. The fix stores the latest empty or failed attempt separately, keyed to project, source, finding and evidence version. A new assessment clears the attempt. A categorized finding can accept a user-written next step while checks still prevent decisions on superseded evidence. The [test](../tests/test_discovery.py) exercises empty output, failure, reload and subsequent decisions.

The important distinction is between the last successful answer, the result of the last attempt and the user's current judgment. Preserving only one of the three destroys useful information. The old records cannot tell us which failure occurred on an individual pre-fix request.

### A measured experiment with both wins and misses

**Recorded provider exercise · 29 December 2026 · [trial data](trials/2026-12-29-discovery-discussion.json) and [run notes](../README.md#validate-a-discovery-improvement-on-fresh-discussions).** The question was whether keeping twelve earlier discussion turns instead of eight helped a model use policies near the edge of memory. The planner-led run started from `984a8dd`. It used Codex CLI 0.180.0 with subscription sign-in. The model version was unavailable.

| Measure in the planner-led exercise | Eight turns | Twelve turns | What changed |
| --- | ---: | ---: | --- |
| Reference review code recalled | 2/4 | 4/4 | The older code reached the request |
| Reference CHANGE or KEEP decision correct | 2/4 | 2/4 | The model answered KEEP on every case |
| Reserved reporting policies correct | 4/10 | 10/10 | Recall rose from 25% to 100% |
| Reporting tokens | 62,318 | 63,232 | More context used more tokens |
| Separate installer policies correct | 6/10 | 10/10 | Recall rose from 50% to 100% |
| Installer tokens | 60,498 | 61,244 | The second comparison also used more tokens |

Three details limit the conclusion.

1. **The reference task still exposed a disagreement.** Repeated corrections were visible, but the current rule was missing. The model asked for verification where the key expected CHANGE. Better memory did not fix this decision. The disagreement could reflect the task specification or the key as well as the model.
2. **The improvement came from answering previously unresolved cases.** Both settings had perfect precision and repeatability on the two policy sets. The shorter history sometimes led to a request for more context. A correct abstention has value when policy is unknown. Where the task supplies a policy outside the visible window, that abstention still leaves the task unresolved.
3. **One request timed out.** An eight-turn reporting call exceeded 120 seconds. The recorded recovery manually restored a checkpoint in a fresh disposable project, checked request fingerprints and retried. The 49 completed requests used 302,490 reported tokens and 279.42 seconds across 50 attempts. Those totals exclude the timeout and its unknown usage. The trial operator performed this recovery manually.

A separate fixed comparison also scored 6/10 versus 10/10 on installers, but twelve turns took 66.79 seconds versus 57.79. It is a different run. Combining its timings with the planner-led results would conceal variability. These tasks deliberately placed information near a history boundary. They establish a possible benefit on those tasks and leave the real frequency of that situation open. The default remains eight.

### What changed, and what the older design could not establish

| Earlier implementation or proposal | Constraint exposed by the design | Current approach and remaining cost |
| --- | --- | --- |
| Local correction fingerprints in `d211968` | The code matched explicit cues and normalized selected tool preferences. It skipped multiline, fenced and over-600-character corrections. Equivalent wording could miss the same fingerprint | The scan prompt asks for meaning, direction, negation and scope across paraphrases. This introduces provider cost and possible classification errors. No measured recall gain is assumed |
| Shared Git libraries and checkout-wide updates in `932e834`, `7e9f49b` and `6e2af3c` | One source could affect several project installations. Reviewing a passage also required reasoning about publishing and update scope | `33635cb` moved to a local writable skill Library and read-only project comparisons. This narrows the write target but makes it necessary to verify which copy the agent loads |
| Findings and assessments more tightly coupled before `33635cb` | Evidence of a repeated gap can be stronger than evidence identifying its cause or asset category | Save the observation and expected behaviour independently. Add a full assessment when supported. A finding can still need classification |
| Editable guidance with shared sections, developed across `9330072`, `88e969e`, `47b7634` and `c077ee5` | A locally plausible edit can break or duplicate instructions in several assembled requests | Track dependencies, check boundaries and exercise variants. Syntactic checks still miss semantic contradictions |
| Interactive Codex represented as a harness before `5f5d306` | A long-lived, writable user session has different lifecycle and permissions from a bounded review call | Native terminal owns sessions and launch policy. The terminal's external edits remain outside Obo undo |
| Provider limits and benchmark material grouped with harness assets | Shared transport policy and test keys have different consumers from editable workflow guidance | `8b44040` and `4d1c1bf` separated limits. `eebe469` and `cd47558` separated the runner and dataset. The Library count now describes built-in workflows |
| A score on the same cases used to propose a change | A model can learn the narrow decision while failing a different policy or exceeding the usage budget | `7c02135`, `3a80e11`, `8554cc3` and `7bb66b1` add separate cases, validation, live exposure evidence and an opt-in trial. More confidence costs more calls |
| Proposed instruction frontmatter in [ADR 0001](adr/0001-use-toml-frontmatter-for-instructions.md) | Prose alone cannot declare all compatibility and activation constraints mechanically | The ADR is proposed. Its sample fields are not a supported activation contract. Current loaders use their own registered mappings and conditions |

### Counterexamples used in development

[Scripted discussion tests](../tests/test_discovery_trial.py) intentionally make one model pass the study and then ignore project exceptions. The candidate ties the baseline on fresh tasks and the recommendation retains the baseline. Another fixture reaches perfect accuracy with excessive token use. Another makes a four-turn window lose a rule six turns back. A planner can also decline while a separately forced comparison wins. These synthetic examples make it possible to test the decision rules without exposing a live project to the failure.

The distinction matters for future work. A request-size failure suggests reducing or selecting context. A valid but wrong answer calls for checking evidence, task definition and model behaviour. A correct answer with poor transfer needs different validation cases. A successful file edit with repeated mistakes calls for checking deployment, precedence and the actual session. These failures occur at different points and need different repairs.

## 13. Documentation as part of the application

| Source | Audience and role | Maintenance constraint |
| --- | --- | --- |
| [README](../README.md) | Installation, workflows, settings, provider details, evaluation protocols and historical runs | Match the built UI and distinguish current commands from historical results |
| [User manual](user-manual.md) | Operators deciding what a displayed result means and what to do next | Level-two headings are topic identifiers. Some opening paragraphs are displayed verbatim on Direction cards |
| [Manual reader](../ui/manual.tsx) | Offline navigation, topic search and contextual links | Vite bundles the raw Markdown. Topic anchors derive from lowercased headings with spaces replaced by hyphens. Search matches all query words in normalized text |
| [Using Obo tutorial](../ui/tutorial.tsx) | Hands-on practice using local sample state | Each chapter can stand alone and links to a manual topic. No exercise needs real history, a model request or a project write |
| [Packaged agent guidance](../obo/agent) | Runtime templates, shared rules, response specs, harness descriptions and skills | Changes can alter model inputs or supported settings. Verify consumers, contracts and variants |
| [Documentation audit](../harnesses/documentation-audit.md) and [repository instructions](../AGENTS.md) | Maintainers reviewing a screen or explanation | Compare the claim with the actual screen and underlying effect, then separate discrepancies from missing evidence |
| [Design records](adr/README.md), [plans](plans/2026-12-29-fix-discovery-reassessment.md) and [trial data](trials/2026-12-29-discovery-discussion.json) | Maintainers reconstructing decisions or reproducing a result | Preserve status, baseline, date, failed attempts and limits of the conclusion |
| [Recursive self-improvement levels](recursive-self-improvement.md) | Maintainers deciding which improvement decisions Obo may make itself | Defines L1 to L5 and fully L3. Update it when Self-Improvement gains or loses a decision |
| [Autonomous improvement](autonomous-improvement-research.md), [harness engineering](harness-engineering-research.md) and [package research](agent-package-managers-research.md) | Background and possible directions | These documents are research. Check code and test evidence before treating a suggestion as shipped behaviour |

The eight tutorial chapters are **Understand Evolution**, **Set your priorities**, **Discover opportunities**, **Review improvements**, **Verify results**, **Measure progress**, **Manage autonomy** and **Use Codex**. The exercises use examples such as excluding a private exchange from a selection, distinguishing approval from a write and rating a request separately from testing a fix. The manual serves a different purpose. It explains exceptions such as why an inconclusive result stays open or why a changed file prevents undo.

The [manual reader](../ui/manual.tsx) splits the source at level-two headings, remembers a topic trail and renders matching internal links as navigation. README references direct the reader to the project documentation. A Direction card retrieves the first paragraph of its topic by exact title. Keep that paragraph plain and within 50 words. The rest of the topic should add a decision, example or exception. Renaming a heading can change the offline topic list, internal links, a tutorial reference and card help simultaneously.

A useful documentation review begins with the reader's location and existing knowledge. In an applied review the file path and status are already visible. The missing information is why a matching file still needs a fresh task, which copy to test, what to preserve and what happens if the outcome is inconclusive. Test the explanation on an empty screen, a populated screen and a relevant failure or recovery path.

## 14. Verification and remaining uncertainty

### What each layer can prove

| Layer | Representative acceptance checks | Evidence to inspect |
| --- | --- | --- |
| History and isolation | Appended, rewritten, compressed, truncated or malformed sessions. Ambiguous metadata. Project switch. Rebuild and cancellation | [Workflow tests](../tests/test_workflow.py), [folder tests](../tests/test_folders.py) |
| Request preparation | Revalidate selected turns and assets, omit excluded material, cap size, reject expired previews | [Asset evidence](../tests/test_asset_evidence.py), [Discovery](../tests/test_discovery.py), [discussion](../tests/test_discussion.py) |
| Response validation | Reject unknown citations, wrong categories, malformed contracts, unsupported decisions or fabricated quotes | [Discovery harness](../tests/test_discovery_harness.py), [automatic review](../tests/test_auto_review.py), [integrity](../tests/test_integrity.py) |
| Prompt and harness changes | Check variants and dependency drift. Keep diagrams out of executable settings. Check changed or ambiguous operations | [Composition](../tests/test_composition.py), [workflow checks](../tests/test_workflow_checks.py), [architecture](../tests/test_architecture.py), [steps](../tests/test_harness_steps.py), [routes](../tests/test_routes.py) |
| File decisions | Accept survives restart, approval is bound, Apply changes intended bytes, external edits block undo, interrupted writes reconcile | [Review files](../tests/test_review_files.py), [workflow](../tests/test_workflow.py), [local skills](../tests/test_local_skills.py) |
| Follow-up | An inconclusive result stays open, a successful observation resolves a linked fix and a recurrence returns it to investigation | [Window](../tests/test_window.py), [manual behaviour](../tests/test_documentation.py), [metrics](../tests/test_metrics.py) |
| Automation | Verify trigger order, daily allowance, pause, reserve, project scope and resumption | [Scheduling](../tests/test_automatic.py), [subscription](../tests/test_subscription.py), [evaluation watch](../tests/test_evaluation_watch.py) |
| Improvement | Recompute priorities without increasing authority, retain cases, respect cooling periods and separate ratings from audit labels | [Evolution](../tests/test_evolution.py), [problem reviews](../tests/test_problem_review.py), [investigations](../tests/test_investigations.py), [live audits](../tests/test_live_audit.py) |
| Experiment decisions | Check changed inputs, protected scoring, held-out failures, inactive configurations and rollback on regressions. Reject guidance edits that reach other operations, alter includes or fit only the reference cases. Admit practice cases only with an agreed key, a reproduced weakness and a passing control. Adopt only supported studies of the current configuration, one at a time, and restore on a live regression | [Benchmark](../tests/test_benchmark.py), [integration](../tests/test_integration.py), [Self-Improvement](../tests/test_self_improvement.py), [guidance experiments](../tests/test_guidance_experiments.py), [audit experiments](../tests/test_audit_experiments.py), [practice cases](../tests/test_practice.py), [batch pilot](../tests/test_pilot.py), [discussion trial](../tests/test_discussion_trial.py), [follow-up](../tests/test_followup.py) |
| Desktop and delivery | Build the typed UI, load the installed package, exercise the real bridge, check navigation, terminal and reload behaviour | [Desktop CI](../.github/workflows/desktop.yml), [native smoke](../tests/native_smoke.py), [development smoke](../tests/dev_smoke.py), [terminal](../tests/test_terminal.py) |

### Reproducing the checks

Start with [Linux setup](../README.md#install-on-linux) and [verification instructions](../README.md#verify). The app needs its built assets. Browser tests use Playwright with Chromium and synthetic projects. Temporary private state must live outside Git checkouts. If a fixture changes the home directory, point Playwright at its installed browser cache explicitly.

```sh
npm run audit:docs
.venv/bin/python -m pytest -q --tb=short
.venv/bin/ruff format --check .
.venv/bin/ruff check .
.venv/bin/ty check
```

The first command runs the TypeScript check and production bundle, then [documentation](../tests/test_documentation.py), [window](../tests/test_window.py) and [Evolution](../tests/test_evolution.py) tests. They exercise the built interface with a Python bridge and controlled responses. They also check manual links, redundant directions, card summaries, tutorial references, visible choices, reporting dates and test outcomes. A matching label cannot prove that an action works. The wider suite checks the contracts and transitions that are invisible to a screen reader or screenshot.

[Desktop CI](../.github/workflows/desktop.yml) also installs the package, loads the launcher outside the checkout, checks packaged guidance and runs native GTK and live-reload smoke tests under a virtual display. Those runs cover platform integration that Chromium alone cannot establish. A live provider exercise is separate from these offline checks. The [trial runner](../tests/discovery_trial.py) can spend real quota if explicitly launched with a connection.

### Five acceptance scenarios for a reviewer

1. **Private exploration.** With analysis off, index two synthetic sessions, locate a literal command and inspect related evidence. Confirm that the analysis sender has zero calls. Inspect the difference between indexed messages and eligible exchanges.
2. **Changed evidence.** Preview an exchange or file, then alter the source. Submission should require fresh evidence. Confirm that the obsolete request was never sent or that a stale result cannot be saved, depending on when the source changed.
3. **Approval and recovery.** Record original bytes and mode. Accept a proposed edit, restart, check unchanged bytes, apply and verify only the intended change. Undo should restore the original. In a separate run make another edit after Apply and check that Undo preserves it by refusing the replacement.
4. **Correct advice, unsuccessful fix.** Rate the scan Goal met, apply the proposed rule and record that it recurred on a fresh task. The finding should return to investigation while the scan rating and working file remain intact.
5. **A misleading improvement.** Supply a candidate that passes reference tests but fails a reserved policy, increases false positives or consumes excessive resources. Check which gate withheld support. Repeat with a passing candidate and no delegated authority. The saved settings and project files should remain unchanged.

### Limits to carry into a design review

- Search depends on recognized session formats, available histories and the selected project roots. It cannot recover evidence that was never written or has disappeared.
- Static analysis describes possible execution. Dynamic routing, unrecognized constructs and project-specific loaders can change actual behaviour.
- A local file check establishes presence. The operator supplies the behavioural test and decides whether it exercised the relevant requirement. A self-reported outcome is evidence with limited scope.
- A structured answer can still be wrong. The after-the-fact audit can share the original model's weaknesses. A change in the underlying subscription model can complicate comparisons.
- Small synthetic sets expose specific mistakes. Live ratings are selective and work changes over time. The system cannot determine an unbiased project-wide miss rate from unlabelled conversations or infer causation from before-and-after counts.
- The [full desktop acceptance exercise](../README.md#full-desktop-check) remains a distinct end-to-end check with a real session and an independently inspected artifact. The historical MVP run, synthetic workflow checks and December discussion trial each answer a narrower question.
