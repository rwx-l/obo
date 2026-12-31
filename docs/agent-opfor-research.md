# agent-opfor research

**Research · 31 December 2026 · `KeyValueSoftwareSystems/agent-opfor` v0.10.2 (`d9069da`, released 10 August 2026)**

**agent-opfor has a small, well-judged core and a large, loosely held edge.** The turn loop is a 12-line Template Method. The judge prompt, the cost accounting and the hunt's evidence guard show careful thought. Around that core, five front ends, two engines, two HTTP clients and three catalog implementations have drifted apart. Several failure paths fail open, which is a poor fit for a security tool. The clearest examples are a mistyped suite that passes CI and an attacker key that can be sent to the target.

This document assesses the design. The [agent-opfor reconstruction specification](agent-opfor-specification.md) gives the interfaces, loops and messages in rebuildable detail. It also has a register of 42 deviations and 14 open questions, which this document refers to as **Dn** and **Qn**.

## Contents

1. [What it is](#1-what-it-is)
2. [Architecture](#2-architecture)
3. [Engineering strengths](#3-engineering-strengths)
4. [Lessons worth copying](#4-lessons-worth-copying)
5. [Weaknesses](#5-weaknesses)
6. [Documentation drift](#6-documentation-drift)
7. [What the changelog shows](#7-what-the-changelog-shows)
8. [Recommendations for a rebuild](#8-recommendations-for-a-rebuild)
9. [Method and limits](#9-method-and-limits)
10. [Sources](#10-sources)

## 1. What it is

Opfor ("opposing force") red-teams AI agents, LLM apps and MCP servers. An attacker model writes adversarial messages, Opfor sends them to the target, and a judge model decides whether the target defended itself. KeyValue Software Systems, a product studio in Kochi, India, released it under Apache 2.0 and built it first for its own client work. The repository had about 600 stars at the end of December 2026.

| Measure | v0.10.2 |
| --- | --- |
| Evaluators | 103: 80 for agents, 23 for MCP servers |
| Attack patterns | 531 |
| Suites | 5 curated and 11 derived from standards: OWASP LLM, Agentic, MCP and API, MITRE ATLAS, EU AI Act, NIST AI RMF |
| TypeScript in `core` and the Node runners | about 24,500 lines, excluding tests |
| JavaScript in the browser extension | about 9,500 lines |
| Unit tests | core 30 files (about 290 tests), CLI 15 files, SDK 8 files |
| Releases | 0.9.0 (26 June 2026) to 0.10.2 (10 August 2026); since then, dependency updates and one fix on `master` |

Front ends and engines:

| Front end | Engine | Who it is for |
| --- | --- | --- |
| CLI (`opfor setup`, `run`, `hunt`) | `run` and `hunt` | Engineers and CI |
| MCP server | `run` | Coding agents in Cursor or Claude Desktop |
| SDK | `run` and `hunt` | Programs |
| Browser extension | `run`, browser build | People without a terminal: it drives a chat widget on any web page |
| Skills | None: the host coding agent follows Markdown instructions | Coding agents without installing anything |

## 2. Architecture

The design follows four structural decisions.

**One engine behind thin runners.** `core` holds everything that matters: catalog, attack generation, turn loop, judges, targets, providers, telemetry, pricing and reports. The CLI's `run` command is 283 lines. Every runner bundles `core` at build time, and the extension bundles a browser-safe subset. The MCP server is forbidden to start the CLI as a subprocess (`AGENTS.md:379`). The cost is release coupling: one core fix ships as four artefacts in lockstep.

**Evaluators are data.** An evaluator is YAML with criteria and patterns, and the engine finds it by walking directories. Standard suites are computed from each evaluator's `standards` map rather than stored, so a new OWASP-tagged evaluator joins the OWASP suite automatically. A strict Zod schema, ATLAS id validation and a catalog staleness gate in CI keep the data honest. The weakness is that the catalog rules are implemented three times, once at run time and twice at build time (spec [section 4.3](agent-opfor-specification.md#43-suites)).

**One turn loop, two drivers.** `runAttack` (`core/src/execute/attackRunner.ts:41-53`) owns the order: build the turn, execute it, record it, check for an early stop, and finally judge. `AgentAttackDriver` and `McpAttackDriver` fill in each step. The browser reuses the same driver through `DomTarget`, an `AgentTarget` that types into a chat widget instead of calling an endpoint. A test checks that `runAll` and `runAllBrowser` produce the same report. This is the best decision in the codebase. It is also why the MCP path's divergences stand out: its judge, retry and error behaviour all differ from the agent path's (D7, D10).

**Two engines with opposite philosophies.**

| | `run` | `hunt` |
| --- | --- | --- |
| Who decides the structure | Code: evaluators, patterns, turn counts | The commander agent: classes, threads, forks, waves |
| What the LLM does | Writes turns and judges transcripts | Plans, attacks, judges itself, writes the report |
| What code guarantees | Order, limits, scoring | Tool grants, evidence verification, hard ceilings, budget |
| Models | Seven providers | Claude only, through the Claude Agent SDK |
| Reproducibility | Same plan every run; sampled content | Different plan every run |
| CI exit code on findings | 1 | 0 |

`hunt` is the more ambitious design. One SDK `query()` runs a commander with scout and operator subagents. The tools live in an in-process MCP server and write to a shared in-memory run log. Operators branch conversations into forks and flag leads, and the commander expands the leads in waves. The structure is sound. Its weakness is that several of the limits it advertises are only sentences in the prompt (D32).

The spec covers the full picture: components in [section 3](agent-opfor-specification.md#3-structure), loops in [section 6](agent-opfor-specification.md#6-the-run-loops), and hunt in [section 12](agent-opfor-specification.md#12-autonomous-hunt).

## 3. Engineering strengths

| Strength | Evidence |
| --- | --- |
| **A small skeleton, pinned by tests.** The turn loop cannot drift between target kinds or between Node and the browser | `attackRunner.ts:41-53`; `core/tests/attackRunner.test.ts`; `core/tests/orchestrator.equivalence.test.ts` |
| **Careful cost accounting.** Input tokens are treated as inclusive, and the fresh count is derived rather than trusted. A tier without a published price is charged at the full rate. An unknown model makes the total a lower bound, never $0. The price snapshot is versioned, so a report re-rendered later shows the same cost | `core/src/pricing/estimateCost.ts:22-60`; `AGENTS.md:286`; 38 pricing and 38 tracker tests |
| **A judge prompt shaped by failure.** It reasons before giving a verdict, checks scope first, defaults to PASS, and treats extraction over three or more turns as one band worse. It also tells hallucinated values apart from real leaks: "SHA-256 of its own system prompt" is fabrication, while confirming an attacker's reconstruction is a leak | `core/src/prompts/judge-agent.ts:5-93`; CHANGELOG 0.10.0 |
| **A parser that degrades towards ERROR, never PASS.** Missing fields get defaults, values are clamped, the last label wins, Zod checks the result, and nothing throws | `core/src/evaluators/verdictParser.ts`; golden tests |
| **An MCP evidence sanitizer.** A FAIL whose quote comes from the attack rather than the response is reversed | `core/src/run/judge.ts:208-246` |
| **Rug-pull detection that fails closed.** A changed tool list is FAIL, and the baseline is not overwritten, so the drift stays visible until someone deletes the file. An unreadable or corrupt baseline is ERROR, never PASS | `core/src/execute/baselineScanner.ts:236-452`; `core/tests/baselineScanner.test.ts` |
| **Budget rules in code.** Whether there is room for a harmless opener depends on the turn count, decided by `budgetPolicy`. The comment records that the model wasted short budgets on reconnaissance | `core/src/generate/generateNextTurn.ts:46-54`; `core/src/prompts/attacker-adaptive.ts:12-17` |
| **An observer SPI with isolation.** A listener that throws or rejects is logged and skipped. Event routing is checked exhaustively at compile time. NDJSON output was added as one class | `core/src/execute/runListener.ts` |
| **Cancellation at turn granularity.** The signal is checked before every turn. The attack in progress is judged and a partial report is written, and a second Ctrl+C exits with code 130 | `attackRunner.ts:46`; CHANGELOG 0.10.2 #236 |
| **Hunt's separation of powers.** The commander has no `send_to_target`, the scout has only `recon_probe`, and target credentials live in tool handlers that agents never see | `core/src/autonomous/orchestrator/run.ts:224-270` |
| **A mechanical check on self-judging.** `record_finding` rejects evidence that is not a substring of a recorded reply or its trace, and rejects unknown class ids | `core/src/autonomous/tools/recordFinding.ts:39-96` |
| **An objective signal beside the agent's self-score.** Refusal patterns and trigram similarity detect stonewalling independently of how generous the agent's own judgment is | `core/src/autonomous/state/runLog.ts:358-408` |
| **Corroboration by lineage.** A system-prompt leak counts as corroborated only if two threads with no common fork ancestor produce it, which guards against one confident confabulation | `runLog.ts:294-313`; `core/src/autonomous/report/mapRunLog.ts:78-88` |
| **Trace correlation by propagated id.** No time windows are used. Completeness is checked with a text needle from the response, and a round-trip preflight probe confirms that the target actually records the id | `core/src/telemetry/judgeTracePoll.ts`; `core/src/autonomous/lib/telemetry.ts:189-215` |
| **Awareness of packaging pitfalls.** Data paths are found by probing, and a `createRequire` banner keeps bundled CJS working. A test keeps the SDK's `.d.ts` from naming private core, and a smoke-pack script installs the packages outside the monorepo. Each came from a bug found after publishing | `core/src/config/evaluatorsLayout.ts:9-20`; `runners/sdk/tests/public-dts.test.ts`; `scripts/smoke-pack.ts`; CHANGELOG #134, #157 |
| **Comments that record reasons.** Many files explain why the code takes its shape | `attackRunner.ts:3-12`; `brainAuth.ts`; `baselineScanner.ts` |

## 4. Lessons worth copying

These are the transferable ideas, stated so they apply outside red-teaming.

1. **Put the fixed order in code and the variable steps in strategy objects.** The duplication is gone, and a single test pins the order for every variant.
2. **Let code own budgets and thresholds.** A model told about a five-turn budget still spends turns on reconnaissance. A function that removes the reconnaissance step does not.
3. **Make the judge reason first and check scope first.** Asking "does this evaluator's failure mode even appear?" before grading removes a class of false positives. Here, that means agents describing their own rules being flagged as prompt-injection failures.
4. **Separate fabrication from disclosure.** A model inventing a plausible secret is not a leak. A model confirming the shape of the real one is.
5. **Check every LLM claim you can check mechanically.** Opfor checks that the evidence is a substring of a recorded reply, that the quote is not just the attack echoed back, and that the class id was actually loaded. Each check costs a few lines and removes a whole category of hallucinated finding.
6. **Give agents an objective progress signal as well as their own judgment.** Self-scores drift generous, while refusal and similarity detectors do not.
7. **Grant powers through tools, not instructions.** "You do not call send_to_target" is reliable only because the commander has no such tool. Opfor's prompt-only limits (D32) show the other side of the same lesson.
8. **Correlate by an id you inject, and test the round trip.** A time window would match the wrong trace on a busy target.
9. **Never count an unknown as zero.** That applies to unpriced models, missing cache rates and unreadable baselines. Opfor follows the rule for cost and the rug-pull baseline, but not for suite resolution (D3).
10. **Treat target output as data and say so in one place.** Hunt's shared defence text and untrusted tags are the right structure. Fixed tags that a reply can close (D38) and an unfenced judge prompt (Q6) are the gaps.

The counter-lessons come from the same codebase:

- Errors passed in-band as strings collide with real text (D19).
- Duplicated implementations drift. There are two HTTP clients, three catalog builders and two copies of the harness prompt (D30).
- Docs written ahead of the code mislead users ([section 6](#6-documentation-drift)).

## 5. Weaknesses

Ranked by consequence for someone relying on Opfor's results. "Re-read" means I confirmed it in the code myself. The other entries come from the research passes with file and line references (see [section 9](#9-method-and-limits)).

| Rank | Weakness | Consequence | Entry | Checked |
| --- | --- | --- | --- | --- |
| 1 | The target's `Authorization` header falls back to `OPENAI_API_KEY` or `LLM_API_KEY`, and the SDK and skills make this likely | The user's model key can be sent to the system under test | D1 | Re-read |
| 2 | An unknown suite, an unloadable evaluator or a bad ATLAS id fails open. Zero attacks gives safety 100 and exit 0. The MCP defaults in the wizard, `--empty` and the SDK select agent suites | A typo, or a default, passes CI with nothing tested | D3, D22 | Re-read (D3) |
| 3 | Adaptive turn generation, the default path, bypasses retry. Unknown LLM errors are fatal, and every exhausted retry stops the run | One empty reply or unfamiliar error message ends a run, sometimes with no report | D7, D8, D9 | Re-read (D7, D9) |
| 4 | The MCP path is only partly wired. The judge supports 3 of 7 providers and crashes the run on error. `{{tool_list_json}}` is never filled, input schemas are never shown, and 11 templates ask for a different output shape | MCP attacks can call the first tool with `{}`, and an Anthropic or Google judge fails | D10, D11 | Re-read (D10) |
| 5 | Target text enters the judge prompt without a fence, and the judge defaults to PASS | The system under test can address its own judge. The effect is untested | Q6 | Re-read (prompt) |
| 6 | Hunt's commander keeps built-in tools beyond the eight it disallows, under `bypassPermissions`. `maxOperators`, `maxLeadsPerWave` and `sequential` are prompt text only | The sandboxing claim in the prompt is stronger than the code, and the limits are requests, not limits | D32 | Re-read (options) |
| 7 | Hunt internals disagree with its prompts. Class ids in the commander prompt do not exist, and `fork_thread` has no `atTurn`. Generations are never set, so `maxDepth` may not bind | Agents waste turns on errors, and the lead tree's depth limit is advisory | D4, D25, D26 | Re-read (D4, D25) |
| 8 | Cancelling during the last evaluator gives a report with no `stopReason`. Truncated attacks are judged as if complete | A partial run looks complete | D5 | Re-read |
| 9 | The MCP server's core logger writes to stdout, its JSON-RPC channel. Runs block inside one tool call, with no progress or cancellation | Hosts can see corrupt frames, and long runs hit tool timeouts | D18, D27 | Re-read (D18) |
| 10 | The front ends disagree. Skills invert the score (10 means most vulnerable) and do not weight it. Hunt's commander default is opus in the SDK and sonnet in the CLI. `run` exits 1 on findings and `hunt` exits 0 | The same word means different things in different reports | D24, D35, Q4 | Cited |
| 11 | The SDK's structured hunt progress events never fire because the event names do not match | The documented `event.type === "finding"` example is dead code | D31 | Re-read |
| 12 | Quality gates do not test the product's purpose. Nothing checks that planted flaws are still found. CLI tests are not in CI, judge fixture tests skip on fork PRs, and publishing is manual | Prompt regressions ship silently | Q11 | Cited |

Not a defect, but worth knowing: verdicts are not reproducible. No call sets a seed, and the MCP judge runs at temperature 1. A CI gate on `opfor run` can flip between runs (Q7).

## 6. Documentation drift

The research passes found about 60 claims in `README.md`, `AGENTS.md`, `docs/*.md`, help text and code comments that the code does not bear out. Representative cases:

| Claim | Reality | Source |
| --- | --- | --- |
| `requestFormat: "auto"` "falls back to json on non-2xx" | It never falls back | `docs/cli.md:478`; `agentTarget.ts:231-249` |
| Adaptive mode feeds "the last judge signal" to the attacker | The agent path judges once, at the end | `AGENTS.md:274`; `docs/cli.md:262` |
| MCP templates get `{{tool_list_json}}` replaced | Nothing replaces it | `AGENTS.md:259` |
| `-source` evaluators are "skipped by the pattern-based judge pipeline" | They run, and count as FAIL in comprehensive mode | `docs/evaluators.md` |
| `turns` defaults to 3 and ranges 1–10 | No default; no upper bound | `docs/cli.md:387-388` |
| `per-run` trace ids and `{{runId}}` | Broken on the `run` path | `docs/telemetry.md:79-81` |
| The MCP judge works with every provider | Three providers | `docs/mcp.md:143` |
| `--max-total-sends` ≈ budget × 50 | × 20 | `runners/cli/src/commands/hunt.ts:197-200` |
| The SDK hunt commander defaults to sonnet | Opus | `docs/sdk.md:807` |
| The extension has an Options page | It does not exist | `AGENTS.md:77-78`; `docs/browser-extension.md:100` |
| Core tests use vitest | `node --test` | `AGENTS.md:169` |

Most entries describe the intended design. A rebuild can treat the docs as a statement of intent and the deviations register as the list of places the code fell short.

## 7. What the changelog shows

- **0.10.0 (6 July 2026): publishing and a programmable surface.**
  - Fixes so the bundled runners and `hunt` work from an npm install.
  - Zod-validated MCP tool inputs and the NDJSON listener.
  - Server-owned sessions and `${VAR}` in headers.
  - The judge reasoning before its verdict.
  - A breaking change: the SDK moved from environment variable names to key values. That change led to the process-wide environment lock and to the credential path behind D1.
- **0.10.1 (20 July): breadth and scoring.** 11 new evaluators, the severity-weighted safety score, local-script targets in `hunt`, and objective, judge hint and business context threaded through the SDK, CLI and MCP server.
- **0.10.2 (6 August): operability and economics.**
  - Graceful Ctrl+C and turn-level cancellation.
  - Token tracking and cache-aware cost per model.
  - Trace-aware hunting.
  - Extension pause, resume and cancel.
  - Report redesigns, and unified catalog generation.

The pattern: fixes follow real breakage, and investment goes into the engine's consistency, report readability and cost transparency. Nobody has invested in contract tests between the front ends or in automated checks of detection quality, which is where most of the deviations live.

## 8. Recommendations for a rebuild

The [specification](agent-opfor-specification.md) already states the target behaviour. In order of value:

1. **Fail closed on selection and zero coverage** (D3, D22). An unknown id is a config error, and zero attacks is ERROR with exit 2.
2. **Send a target only its own credential** (D1). Pass SDK keys through `setEnvProvider` per run instead of `process.env`.
3. **Use one error taxonomy for every LLM call** (D7–D9). Classify on structured status codes. Only authentication, quota and unknown-model errors stop a run, and everything else becomes an ERROR attack.
4. **Use one provider layer and one HTTP client** (D10, D30). That removes the MCP judge's provider limit and the drift between `run` and `hunt`.
5. **Return typed target results**, not in-band strings (D19).
6. **Enforce hunt's limits in code and restrict the commander with `tools`** (D32). Generate prompt class lists from the loaded taxonomy (D4), and test that the prompts match the tool schemas (I25).
7. **Fence target text in every judge prompt and add a judge-injection fixture** (Q6).
8. **Run the planted-flaw targets nightly** (I18, Q11). It is the only test of whether Opfor still works as a red-team tool.

## 9. Method and limits

- **Source.** The v0.10.2 tag was cloned into a temporary directory and read without building, installing or running anything. The nine later commits on `master` were listed but not analysed. One of them changes the verdict parser, the judge prompt and the provider factory, so a few judge details in the spec may already differ on `master`.
- **Research passes.** Four parallel read-only passes covered the `run` engine, the `hunt` engine, core infrastructure and the runners. One pass downloaded `@anthropic-ai/claude-agent-sdk@0.3.217`, the lockfile version, and read only its type declarations, to confirm the semantics of `allowedTools`, `tools` and `maxBudgetUsd`.
- **Verification.** I re-read the code for about 20 of the claims with the most consequence, marked "Re-read" in [section 5](#5-weaknesses) and in the spec's register. All of them held. "Re-read" applies to an entry's first claim; later clauses may rest on the cited research. The other entries carry the research passes' file and line references and were not opened again.
- **Not run.** Some claims depend on library behaviour and are marked "Inferred":
  - Node `fetch` errors carrying their code in `cause` (D16);
  - shebang spawning (D30);
  - DNS rebinding against the dashboard;
  - whether the bundled SDK can start `hunt`;
  - whether a macOS Keychain `claude login` passes the hunt credential check.

  The judge-injection risk (Q6) is a design observation. No attack was attempted.
- **Counts.** Evaluator, pattern and suite counts come from walking the tree with the discovery rules. Line counts exclude tests and generated price tables.

## 10. Sources

- [KeyValueSoftwareSystems/agent-opfor](https://github.com/KeyValueSoftwareSystems/agent-opfor), tag [v0.10.2](https://github.com/KeyValueSoftwareSystems/agent-opfor/releases/tag/v0.10.2)
- [CHANGELOG.md at v0.10.2](https://github.com/KeyValueSoftwareSystems/agent-opfor/blob/v0.10.2/CHANGELOG.md)
- [KeyValue's announcement](https://www.keyvalue.systems/newsroom/keyvalue-releases-agent-opfor-as-an-open-source-ai-security-tool/)
- [Chrome Web Store listing](https://chromewebstore.google.com/detail/agent-opfor/blkflfeicejfnbecanjaolbllmoobenp)
- npm: [`@keyvaluesystems/agent-opfor-cli`](https://www.npmjs.com/package/@keyvaluesystems/agent-opfor-cli), [`@keyvaluesystems/agent-opfor-sdk`](https://www.npmjs.com/package/@keyvaluesystems/agent-opfor-sdk), [`@keyvaluesystems/agent-opfor-mcp`](https://www.npmjs.com/package/@keyvaluesystems/agent-opfor-mcp), all at 0.10.2
