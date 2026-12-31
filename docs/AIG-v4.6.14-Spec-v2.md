# Standalone assessment reports and evidence review

**Specification v2.0** · 31 December 2026 · Reference release [AI-Infra-Guard v4.6.14](https://github.com/Tencent/AI-Infra-Guard/releases/tag/v4.6.14) · [9273251](https://github.com/Tencent/AI-Infra-Guard/tree/9273251a197ff45556d94259b5506dfebfb03858)

**Decision.** Keep each assessment capability independently distributable. Standardise the evidence that leaves it. The first deliverable is a local record that another reviewer can inspect, validate and dispute without the original application.

Based on [Tencent Zhuque Lab AI-Infra-Guard](https://github.com/Tencent/AI-Infra-Guard). The AIG version identifies the source reviewed. The contract version `2.0.0` identifies this independent design. Tencent does not publish this schema.

## 1. Product boundary

An operator has a completed assessment report and wants to answer five questions.

1. What did the producer actually observe?
2. Where in the original report can I check that observation?
3. What conclusion did the producer draw, and how confident was it?
4. How much of the declared scope was reviewed?
5. Who subsequently confirmed, disputed or dismissed the conclusion, and why?

A portable bundle and the original report must be sufficient for this workflow. Each capability owns its subject model, assessment logic, dependencies and release cycle. The shared layer owns provenance, report interpretation, evidence integrity and human review. A consumer can read any conforming bundle without installing its producer.

**Scope of v2.** The report workflow runs independently of the AIG console. It has no dashboard, database requirement, central scheduler, worker protocol, chat interface or product-specific OpenClaw component. It covers offline review of completed reports. Live discovery, scanner invocation, credential handling and offensive testing are outside the implementation. The kit includes synthetic examples and a validator. Production importers are separate deliverables.

## 2. What the pinned release actually provides

| Capability | Distribution or source | Portable result boundary |
|---|---|---|
| Infrastructure | [aig-infra-scan](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/infra-scan/README.md) | JSON output is available. Retain native fields in the source artifact. |
| MCP | [aig-mcp-scan](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/mcp-scan/README.md) | Standalone SARIF 2.1.0. Preserve the reported rule and original location. |
| Skill | [aig-skill-scan](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/skill-scan/README.md) | Standalone SARIF and integrated JSON are different profiles. The review policy also varies by mode. |
| Agent | [aig-agent-scan](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/agent-scan/README.md) | A package-specific JSON report describes a run. A progress message is insufficient evidence of completion. |
| Model | [aig-model-scan](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/AIG-PromptSecurity/README.md) | Preserve the evaluation’s unit, dataset revision and available case counts. Never infer the denominator from interesting cases alone. |
| Compliance | [aig-compliance](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/compliance/README.md) | Separate printable report workflow. Retain as an attachment outside the initial five-family schema. |

The [Go registry](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/cmd/agent/main.go#L56) explicitly registers five handlers. Their [internal interface](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/common/agent/tasks.go#L65) defines a common execution lifecycle. The package outputs have different meanings. The [contribution guide](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/README.md#L217) also separates fingerprints, advisories, MCP rules and evaluation datasets. Those are distinct knowledge collections with different change rates.

**Engineering judgement.** Reuse the scope boundaries and independent packaging. Keep the scanner’s raw vocabulary. Introduce a common evidence representation at the reporting boundary. Treat OpenClaw as subject context when a source report identifies it. Do not infer a sixth worker family.

## 3. Architecture and ownership

```mermaid
flowchart TD
    A["Completed JSON report"] --> C["Format adapter"]
    B["Completed SARIF report"] --> C
    A --> D["Unchanged source artifacts"]
    B --> D
    C --> E["Observations and findings"]
    P["Versioned label policy"] --> E
    D --> V["Bundle validation"]
    E --> V
    V --> R["Reviewable evidence"]
    R --> J["Append-only decisions"]
    R --> O["Report summary"]
    J --> O
```

| Component | Owns | Must preserve |
|---|---|---|
| Independent producer | Native result and its own definition of scope | Producer version, mode and original report |
| Report adapter | One supported format profile, field interpretation and diagnostics | Unmapped source data through the original artifact |
| Knowledge publication | Versioned rules, evaluation sets or reporting dictionaries | Revision identity and compatibility tests |
| Evidence bundle | Scope, execution state, coverage, provenance, source references and claims | Stable IDs, original labels and reported uncertainty |
| Review record | Named decision, reason, evidence and preceding decision | Prior decisions and the producer’s original claim |
| Consumer | Summary, drill-down and export | Clear separation of report outcome, review status and coverage |

No network service is required for interchange. A producer and a reviewer can use different languages, release schedules and storage engines. The consumer receives ordinary files.

### Decisions to keep local

- A capability can change its internal implementation without revising the bundle contract if the exported meaning is unchanged.
- A producer’s configuration belongs to that producer. The bundle records an opaque subject ID, snapshot ID, family and provenance. It excludes addresses, credentials, runnable configuration and secret values. Subject labels must be approved for the sharing context.
- A knowledge revision describes what the producer applied. A reporting policy revision describes how a reader interpreted labels. Changing one must not silently change the other.
- A report importer is a bounded data transformation. Its input is a supplied file with a known profile. It never follows embedded links, opens paths supplied by the report, runs plugins or contacts the assessed subject.

## 4. Normative bundle contract

The companion `evidence.schema.json` defines the closed JSON shape. The semantic rules below resolve relationships and cross-field constraints that schema validation alone cannot establish.

| Object | Required meaning |
|---|---|
| `run_id` | Opaque identity for a specific report and its interpretation. Reruns and changed interpretations get a new identity. |
| `scope` | One of `infra`, `mcp`, `skill`, `agent` or `model`, plus opaque subject and snapshot IDs. |
| `provenance` | Producer, adapter and label policy IDs and versions, operating mode, source recording time and known model or knowledge revisions. Null means unavailable or inapplicable. |
| `execution` | What the producer reports about the run. Allowed values are `completed`, `failed`, `cancelled` and `unknown`. |
| `coverage` | One unit, expected count, reviewed count, unavailable count, excluded count and explanation. |
| `artifacts[]` | One or more unchanged reports identified by local ID, declared format and SHA-256 digest of the exact bytes. |
| `evidence[]` | A reference to one artifact and an opaque locator within it. A locator is data. |
| `observations[]` | Factual statements about the supplied records, each supported by at least one evidence reference. |
| `findings[]` | Interpretations, each supported by observations. Keep the claim, category, raw label, normalised severity and independent confidence. |
| `reviews[]` | Chronological decisions tied to a finding, reviewer, supporting evidence and reason. |

**Identity.** IDs are unique within each collection and scoped to a run. Use `run_id` plus collection and record ID for external references. A reader encountering an existing run ID must compare the immutable fields before accepting additional reviews. An exact repeat has no effect. A collision with changed source content requires a new ID or explicit rejection. A matching file digest only establishes identical bytes. It does not establish that two runs have the same scope or judgement.

**Evidence retention.** Keep original bytes beside the bundle. A case-sensitive locator resolves within the supplied artifact. For the kit’s JSON examples, a slash-separated path such as `/records/0` selects a nested value. The verifier implements a limited pointer syntax without escapes. Source files are explicit local arguments. A matching digest and resolvable pointer establish integrity and location. A human must still determine whether the evidence supports the claim.

**Versioning.** The validator accepts contract `2.0.0` exactly. Reject unknown versions and fields with a diagnostic. Future readers can add an explicit migration preserving original files and recording the adapter revision. A change in the semantic meaning of coverage or confidence requires a separately versioned contract. New aliases can ship in a new label-policy revision with regression fixtures.

## 5. Coverage and result semantics

Count units of work declared in the report, such as records, sections or evaluation cases. Findings are an output count. They cannot supply a coverage denominator. Comparisons require compatible scopes, the same unit and a documented denominator. Exclusions must remain visible.

For a known total, enforce `expected = reviewed + unavailable + excluded`. The in-scope denominator is `expected − excluded`. All counts are non-negative integers. A finding with zero reviewed units is invalid in this profile. If the source cannot substantiate even a reviewed unit, retain it for manual review without manufacturing a conforming bundle.

| Condition, evaluated in order | Coverage |
|---|---|
| Expected total is missing | `unknown` |
| All expected units are excluded or the total is zero | `not_applicable` |
| In-scope work exists and zero units were reviewed | `unassessed` |
| At least one unit was reviewed and at least one was unavailable | `partial` |
| Every in-scope unit was reviewed | `complete` |

**Summary rule.** Preserve any supplied findings as `reported_findings`, including those from a failed or incomplete assessment. Always display execution, coverage and current dispositions alongside that label. With no findings, only a completed run with complete coverage can say `no_findings_in_reviewed_scope`. A completed run with no applicable units says `not_applicable`. All other empty reports are `inconclusive`.

These choices address two details in the tag. Skill Scan can [give empty content a score of 100](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/skill-scan/skill_scan/agent/agent.py#L593). Agent Scan can [skip unsuccessful specialist outcomes during aggregation](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/agent-scan/agent_scan/core/agent.py#L132). An empty results array cannot establish assurance by itself.

### Example decisions

| Original report | Correct summary |
|---|---|
| Completed, 4 of 4 reviewed, no findings | No findings in the reviewed scope |
| Completed, 3 of 4 reviewed, one finding | One reported finding, partial coverage, one unavailable |
| Completed, 2 reviewed, expected count absent, no findings | Inconclusive, coverage unknown |
| Completed, 0 applicable, no findings | Not applicable |
| Failed, 0 of 4 reviewed, no findings | Inconclusive, unassessed |
| Completed, 4 of 4 reviewed, sole finding disputed | One reported finding, one disputed, complete coverage |

## 6. Knowledge and label policy

The [release’s level tests](https://github.com/Tencent/AI-Infra-Guard/blob/9273251a197ff45556d94259b5506dfebfb03858/skill-scan/pytests/test_vuln_levels.py#L32) check different ways to express severity across formats. The reusable principle is to interpret a label once and then render that interpretation consistently.

The kit’s deliberately conservative `labels.json` dictionary accepts listed English and Chinese severity words. Trim surrounding whitespace and case-fold before exact alias comparison. A raw label such as `高` maps to `high`. A missing or unmapped label becomes `unknown`. Conflicting aliases fail validation. Preserve the raw value even when it cannot be mapped.

SARIF `error` may represent multiple original severity levels. Preserve it as `raw_label` and assign `unknown` in this profile. A numeric score without a declared scale also remains unknown. Confidence is supplied separately. The reporting policy keeps confidence independent of severity. Each assessment retains its own scoring semantics.

**Policy release process**

1. Propose one versioned change with the example that exposed the ambiguity.
2. Test accepted aliases, unmapped labels, conflicts and required preservation of original data.
3. Compare the same sample reports under both policies. List changed interpretations for review.
4. Publish the new policy independently. Keep prior revisions available for historical reports. Never rewrite a prior finding to reflect a new mapping.

## 7. Human review and reporting

Every finding starts `unreviewed`. A decision is `needs_review`, `confirmed`, `disputed` or `dismissed`. The first decision has a null `supersedes` value. Every subsequent decision references that finding’s current decision. Reject forks, backdated decisions, missing evidence or edits to an earlier record. Distinct reviewers may disagree. Retain both accounts.

**Worked example.** The supplied handbook record has no review date in section 4. The source labels the issue `高`. An adapter records high severity and low confidence in the claim that review is overdue. The first reviewer asks for clarification. A second reviewer disputes the claim because the missing date does not establish a missed deadline. The record now contains a fact, a tentative interpretation and two review decisions. The report still shows the original finding.

A report export must include the run and snapshot IDs, producer and mode, revision information, execution status, coverage counts with exclusions and reasons, and findings with current dispositions. Show links back to observations and source locations. A reader can filter dispositions without deleting them. A raw report may contain sensitive material. Keep it in restricted storage and use separately attributed, redacted copies for wider distribution.

## 8. Build plan and acceptance

| Increment | Acceptance condition | Current status |
|---|---|---|
| Contract | Reject invalid types, duplicate IDs, orphan references and inconsistent counts | Included |
| Policy | Preserve original labels, reject ambiguous aliases and keep confidence separate | Included |
| Report integrity | Validate a supplied file’s digest and resolve supported example locations | Included for single-file JSON and SARIF examples |
| Review | Validate chronological decisions, current dispositions and append-only extensions | Included as local functions |
| Native report compatibility | Validate each supported producer, release, mode and output profile against approved sample reports. Document any information loss. | Future work |
| Persistent review | Store revisions with access controls, authenticated reviewer identities, conflict detection and retention policy | Future work |
| Export | Verify presentation against original evidence and confirm that excluded and unavailable counts stay visible | Summary included, full report renderer deferred |

### Using the companion kit

Requires Python 3.10+ and `jsonschema` with format validation. From the extracted directory, install the supplied requirements in a Python environment if needed. The validator and tests run locally.

```sh
python -m unittest -v
python review.py examples/reviewed.bundle.json examples/reviewed.source.json
python review.py examples/sarif.bundle.json examples/sarif.source.json
```

The first example returns `reported_findings`, `complete` and `disputed` for finding `f1`. The second preserves the SARIF label with unknown severity and unknown coverage. Omitting the source argument validates the bundle alone and sets `source_checked` to `false`. Exit status 0 means the requested checks passed. Exit status 2 indicates an input error. Neither exit status describes the safety of the subject.

| File | Purpose |
|---|---|
| `evidence.schema.json` | JSON Schema 2020-12 with closed record definitions |
| `labels.json` | Independent example of versioned knowledge |
| `review.py` | Structural, semantic, source integrity and review-history checks |
| `test_review.py` | Twelve tests including negative and conflicting cases |
| `examples/` | Seven synthetic pairs of an original report and an expected evidence bundle |
| `requirements.txt` | Python runtime dependency |

**Limits of verification.** The sample reports are synthetic. The tool checks supplied bundles and does not convert arbitrary native AIG output. It checks neither a complete SARIF schema nor the truth of a finding. It does not authenticate the original producer or reviewer. The reference implementation accepts files up to 8 MiB each. Compatibility with real producer outputs requires a separately tested profile for each supported release and mode.

