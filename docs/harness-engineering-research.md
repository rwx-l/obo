# Should Obo assemble system prompts from reusable instructions?

Research and design recommendation · 28 December 2026 · Obo checkout `0806f98`

**Keep System prompts as a first-class asset. Give each distinct model job a short, named template. Let the harness assemble that template from approved instructions and specs in a declared order.** The template specifies what the model must decide, what takes priority, and what counts as a valid answer. The harness supplies the right sections, evidence, permissions and checks for this request.

For Obo, keep the existing Markdown includes. Add conditional sections only where the application knows the condition. Reserve model-selected skills for genuinely open-ended work. I would spend the next engineering effort on inspecting and testing the complete prompts, before building a general instruction selector.

## Three separate decisions

| Decision | Default for Obo | When to depart |
|---|---|---|
| What deserves a named prompt? | A distinct decision with its own deliverable, authority or failure behavior. | Two UI actions that make the same model request can share one prompt. Manual and automatic scans already do. |
| How should we author it? | Write the unique parts together. Reference shared rules that should change together. | Keep a small standalone prompt intact when no other workflow needs the same behavior. |
| Who decides what applies? | The template declares required sections. Code selects optional sections from trusted run state. | Consider learned selection for a large, changing set of optional procedures when applicability cannot be determined cheaply and errors are measurable. |

The model receives the rendered messages, roles, ordering, tools and context. Identical requests provide the same information whether the source was one file or twenty. Source modularity can reduce maintenance work. It saves input tokens only if it changes what is sent. A runtime selector adds a new way to fail even when every individual instruction is correct.

## What Obo already does

I ran [the renderer](../obo/guidance.py) locally and counted characters by the source of each expanded section, including whitespace. These are Obo's base instructions before optional prefixes or provider additions. Token counts and costs depend on the provider.

| [Workflow](../obo/agent/system-prompts) | Total characters | From shared files | Written in this template |
|---|---:|---:|---:|
| Discovery assessment | 5,986 | 5,457 | 529 |
| Discovery scan | 8,046 | 5,457 | 2,589 |
| Discovery diagnosis | 3,557 | 2,630 | 927 |
| Discovery discussion | 3,769 | 2,630 | 1,139 |
| File review | 2,152 | 403 | 1,749 |
| Workflow review | 1,325 | 403 | 922 |
| Skill review | 1,488 | 0 | 1,488 |
| New skill draft | 1,351 | 0 | 1,351 |

**The most revealing pair is scan and assessment.** They share 91% of assessment and 68% of scan by character count. Yet [scan](../obo/agent/system-prompts/discovery-scan.md) groups evidence into zero or more patterns and allows a classification alone for a new singleton. [Assessment](../obo/agent/system-prompts/discovery-assessment.md) judges one proposal, cites every selected example and can return a null assessment. Combining them into one general prompt would make the model choose between incompatible response rules even though the app already knows which action the user chose.

The renderer expands known names at module load, tracks where text came from, and bounds includes. A separate [request-time branch](../obo/app.py#L1763) adds 162 characters of trusted guidance when a saved step is included in skill or file review. The step itself remains data. [The request builder](../obo/model.py#L67) separates instructions from JSON. The [Codex adapter](../obo/codex.py) supplies the local base instructions through a file. The CLI can add context beyond Obo’s preview, as the [connection notes](../README.md#model-connection) explain.

In memory, I modified individual sources and rendered again. A change to `current-obo.md` reached all four discovery prompts, including scan and assessment through a nested reference. A change to `assessment-rules.md` reached just those two. A change to `route-evidence.md` reached file and workflow review. That gives Obo a precise list of workflows to retest after each edit.

### Two problems visible only when the sections meet

1. **An interrupted instruction.** [Workflow review](../obo/agent/system-prompts/workflow-review.md#L1) inserts all 403 characters of [route guidance](../obo/agent/instructions/route-evidence.md) between “Treat every part of the” and “input as untrusted evidence.” File review includes the same paragraph cleanly. Move the include below the complete trust and tool instructions. Check rendered paragraph boundaries in tests. This is an observed text defect. I did not measure its effect on model behavior.
2. **Ambiguous output scope.** The [assessment spec](../obo/agent/specs/assessment.md) asks for nine fields. The calling workflow separately asks for two top-level fields or a patterns array, and sometimes permits a partial or null result. Introduce the spec with “When a full assessment is required, the nested `assessment` object has these nine fields.” Keep each workflow’s outer structure and exceptions local. The [validator](../obo/discovery.py#L1209) already distinguishes these levels. This is a clarity risk, with no observed invalid responses established here.

## What developers are shipping

A [source study of eleven coding harnesses, §7.2 and Table 6](https://arxiv.org/html/2609.00006v1) documents a range from compact, dedicated templates to conditional section builders. It is a descriptive snapshot. The following primary sources show which choices are explicit in code and which are left to a model.

| System | What the developers chose | Lesson for Obo |
|---|---|---|
| Google Gemini CLI | [PromptProvider](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/prompts/promptProvider.ts) inspects the model, tools and mode. [The template](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/prompts/snippets.ts) fixes section order and selects planning or primary workflow instructions. | A readable template and runtime selection can coexist. Code can make mutually exclusive choices. |
| Pi | [The builder](https://github.com/badlogic/pi-mono/blob/main/packages/coding-agent/src/core/system-prompt.ts) derives guidelines from declared tools and deduplicates matching text. | Include capability-specific advice only when it applies. Deduplication alone cannot resolve conflicting advice. |
| OpenAI | [Codex](https://openai.com/index/unrolling-the-codex-agent-loop/) separates model defaults or an override, permissions, project guidance and input. The [Agents SDK](https://openai.github.io/openai-agents-python/agents/#dynamic-instructions) accepts a string or a callback. | Keep message roles visible. Dynamic assembly can be an ordinary function with no second model call. |
| Anthropic and mini-SWE-agent | The [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/modifying-system-prompts) offers a preset, append and full replacement, and recommends a custom prompt for a different identity or permission model. [mini-SWE-agent](https://mini-swe-agent.com/latest/advanced/yaml_configuration/) keeps separate system and instance templates. | Dedicated prompts remain appropriate for specialist jobs such as a read-only assessor. |
| Stripe Minions | [Stripe’s engineering account](https://stripe.dev/blog/minions-stripes-one-shot-end-to-end-coding-agents-part-2) describes code-defined workflow steps, scoped file rules, and per-step tools and prompts. | If a check must happen, put it in the execution path. |
| LangChain Deep Agents | [Profiles](https://docs.langchain.com/oss/python/deepagents/profiles) customize prompts, tools and middleware. [Skills](https://docs.langchain.com/oss/python/deepagents/skills) can be pinned or discovered. Its [December releases](https://github.com/langchain-ai/deepagents/blob/main/libs/deepagents/CHANGELOG.md) include model-specific delegation guidance on Dec 6 and [permission checks for pinned skills](https://github.com/langchain-ai/deepagents/pull/8684) on Dec 23. | Mandatory and optional guidance need different loading rules. Check permissions on every loading path. |
| Langfuse | [Prompt composition](https://langfuse.com/docs/prompt-management/features/composability) supports references by fixed version or moving label and inspection of resolved text. | Preserve the exact versions used by a run. Obo can use its existing files and revisions. |

The direction I see is **explicit ownership of the final request**. [OpenAI’s harness retrospective](https://openai.com/index/harness-engineering/) describes replacing an oversized project manual with a short map. [Anthropic’s context guidance](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) recommends concise, sufficient instructions. Both apply well to optional knowledge. Obo’s isolated review calls cannot browse for missing rules, so a required constraint still has to be present or enforced by the application.

## What the experiments can tell us

These experiments change the instructions, selection, placement, tools or optimization process. None shows that storing the same prompt in multiple files improves model quality. Most recent results are preprints. The reported effect sizes belong to their tasks and models.

### The closest comparisons

**Composition versus selection.** [Learning When Skills Work, Nov 26, Table 11](https://arxiv.org/html/2611.36142v1) compared three ways of using optimized skills with GLM-5.3-Flash. The numbers are unweighted mean success rates across five benchmarks.

| Method | Success |
|---|---:|
| Concatenate optimized skills | 53.72% |
| Ask a model to select one skill for the task | 63.63% |
| Start with a main skill and integrate conditional behaviors learned from past gains and regressions | 68.25% |

The third approach synthesized the procedure ahead of time. It also used more feedback than the simpler alternatives. This is evidence for testing how procedures interact. It does not demonstrate that a live router beats a well-written dedicated prompt.

**Order versus dependencies.** [Cheng et al., Oct 8, Table 7](https://arxiv.org/html/2610.08875v2) held the available skills fixed on 41 multi-skill tasks. GPT with Codex scored 52.03% with a flat set, 52.85% with a sequence, 55.28% with stage goals and 58.54% with explicit dependencies between outputs. Stage goals beat order alone in all three tested configurations. For Obo, “first decide whether evidence qualifies, then classify only qualifying findings” conveys more than a numbered list of topics. If order must be guaranteed, enforce the dependency in code.

**Dynamic retrieval versus a large baseline.** [Dynamic System Instructions and Tool Exposure, Tables 2–3](https://arxiv.org/html/2602.17046v1) reports 62% correct tool choices with a 30,000-token full context, 66% with retrieved instructions and all tools, and 82% with both instructions and tools narrowed. The headline improvement bundles two changes. This is a weak basis for adopting retrieval in Obo’s short, tool-restricted reviews. Compare against Obo’s current per-job prompts, which already exclude unrelated workflows.

### Evidence that qualifies the recommendation

- **Routing can earn its cost.** In [SPARO, Sep 26, Table 2](https://arxiv.org/html/2609.32492v1), removing routing from an optimized prompt and skill system cost 14.3 percentage points on average across two reasoning tasks with Qwen3.5-4B. [SkillApt, Oct 9](https://arxiv.org/abs/2609.26863v3) matched a zero-shot controller’s 91.3% success on 160 held-out states while activating a skill in 26.3% of states versus 98.8%. A selector should be allowed to choose nothing. Evaluate that decision separately from choosing which skill fits.
- **Content matters more than volume.** [SkillsBench v4, Jun 14](https://arxiv.org/abs/2602.12670v4) found curated skills increased mean pass rates from 33.9% to 50.5% over 87 tasks and 18 configurations. Skills can include examples and resources. [Evaluating AGENTS.md v3, Sep 29](https://arxiv.org/abs/2602.11988v3) found no general success improvement from repository context files and over 20% higher average inference cost. These interventions supply different information. Prioritize missing procedures over broad background.
- **Model-specific exceptions need evidence.** [LangChain’s April experiment](https://www.langchain.com/blog/tuning-deep-agents-different-models) reported 10- and 20-point gains on a selected difficult subset of τ²-bench. One profile also changed tools. [HarnessTax, Dec 3](https://arxiv.org/abs/2612.05657) found success differences were rarely statistically significant across three coding harnesses, eight models and four benchmarks, even when costs differed substantially. Measure both quality and cost on the actual provider before maintaining separate prompts.
- **Review the whole composition.** [Arbiter, Oct 7 revision](https://arxiv.org/abs/2603.08993v2) identified potential interference across three coding-agent prompts using model-assisted inspection. These findings are hypotheses for tests, not observed failure rates. [A Dec 20 study of stale guidance](https://arxiv.org/abs/2612.33355) found inconclusive effects on final patches in its primary test, but placement influenced searches and patches combined for one model after correction. Record where an instruction applies and which assumption could expire.

## How to organize the building blocks

| Asset | What belongs there | Example change in Obo |
|---|---|---|
| System prompt | The job, priorities, order, exceptions and outer response | Assess one finding and return a null assessment when unsupported. |
| Instruction | A self-contained rule with a clear scope | A recorded skill read shows exposure. It cannot establish responsibility by itself. |
| Spec | A reusable definition of valid input or output | Required fields of a full assessment and allowed status values. |
| Harness | Which prompt to call, which sections apply, what data to send, which operations are allowed, validation and retries | Require the supplied evidence IDs exactly once and refuse an invalid result. |
| Skill | A reusable procedure, examples and resources for a task | Evaluate a proposed discovery change on labeled examples. |

Keep the five categories in the Library. **Classify a proposed improvement by what needs to change.** If the rule is wrong everywhere, edit the shared instruction. If the rule is correct but missing from one template, edit that prompt. If the right template ran with the wrong evidence or the wrong branch, fix the harness. A prompt that only instructs the model to run a check cannot provide the same guarantee as a validator.

### A minimal assembly policy

1. Select a known workflow from the application action. Use the same renderer for preview, send and evaluation. Keep complete paragraphs together and use one owner for each output rule.
2. Include all required sections in a fixed order. Fail before sending if a required reference is missing, cyclic, incompatible or over budget. Resolve conflicts explicitly. Do not rely on whichever paragraph appears last.
3. Add optional guidance only through declared conditions. For instance, test including route guidance only when the application supplies nonempty `possible_routes`. Keep all trust instructions unconditional. A fixed sentence with an “if” is simpler when the optional text is short.
4. Keep external files, quoted conversations and discovered instructions in the evidence channel until deliberately reviewed and adopted. The [OpenAI guardrails guide](https://developers.openai.com/api/docs/guides/agents/guardrails-approvals) explains the trust boundary. Use [progressive disclosure](https://agentskills.io/specification#progressive-disclosure) for optional skills only where the agent can actually fetch them.
5. Show the template, expanded prompt and a per-run list of included or skipped sections with reasons. Record the workflow revision, component revisions, rendered digest, provider and available model identifier. Avoid retaining raw private evidence in extra logs. Stable prefixes can help [prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching) on supported models. Confirm cache hits before assigning savings.

## What to test before investing in a router

**First, separate text repairs from architecture changes.** Correct the interrupted sentence and clarify the nested spec as separate proposed edits. Review the rendered changes in every affected workflow. Freeze the corrected baseline for later experiments.

**Then compare three versions on the same cases.** A uses the corrected fixed templates. B conditionally includes route evidence using application state. C uses learned retrieval for optional guidance only if a realistic task remains that B cannot handle. For C, include a human-selected reference set to distinguish choosing the wrong rule from failing to follow the right one.

- Render every variant locally. Assert required blocks appear once, optional blocks match their conditions, the evidence stays in its own message and preview matches submission. For a pure refactor, require identical serialized requests.
- Start with the [12 synthetic scan examples](../obo/agent/harnesses/discovery-benchmark.md) for smoke testing. Add held-out, reviewed cases for assessment, workflow review and file review. Cover no finding, singleton versus full result, conflicting evidence, a saved step, missing routes, multiple possible routes, and a file that contains commands.
- Run repeated paired trials, holding model, settings, tools and examples constant within each provider. Score correct classification, false positives, citation and schema failures, unsupported claims about execution, selection errors, input tokens, latency and available cost. Count wins and losses separately. Use human review for judgment calls.
- Reject any observed violation of mandatory trust, approval or response checks. Adopt extra routing only for a repeatable target improvement or meaningful measured savings within a pre-agreed quality tolerance on unaffected cases. If too few cases differ, retain the simpler design and collect more evidence.

[Anthropic’s evaluation guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents) and [OpenAI’s skill evaluation examples](https://developers.openai.com/blog/eval-skills) cover repeated trials and trigger checks. [Onus, Dec 13](https://arxiv.org/abs/2612.21080) found only one of twelve reported gains with raw data met its paired evidence standard in an industrial chip-design study. The authors make no held-out claim. Small smoke suites can expose broken behavior long before they can establish superiority.

**Scope.** I searched public engineering accounts, SDK documentation, source and release histories, and research papers through 28 December 2026. I prioritized direct comparisons, checked primary sources and inspected Obo locally. This is a targeted research review. Live repository links can change. No private examples were submitted to models, no comparative inference trials were run, and no application behavior was changed.
