# Discovery

Scan exchanges for recurring feedback. Reassess a finding, diagnose it or discuss
it on request. These are independent actions. A scan can return an assessment
without a second model call.

## Defaults

Project settings override these defaults. Limit the number of earlier titles
to zero to omit matching hints. The scan reply limit applies to API requests.
Discussion history includes only consecutive turns with matching evidence and
provider settings. Assessment and diagnosis use the selected examples.

```toml
scan_batch = 12
scan_output_tokens = 6000
previous_pattern_limit = 64
discussion_turns = 8
assessment_min_examples = 2
assessment_max_examples = 8
diagnosis_max_examples = 8

[prompts]
scan = "system-prompts/discovery-scan.md"
assessment = "system-prompts/discovery-assessment.md"
diagnosis = "system-prompts/discovery-diagnosis.md"
discussion = "system-prompts/discovery-discussion.md"
```

Each template includes shared rules for handling evidence and interpreting
the supplied setup. These requests require a menu entry even when the layout
is unknown. Check for an unmet need regardless of the evidence source.

Manual scans, assessments, diagnoses and discussions can include selected
current assets as evidence. Share only the names, text or lines selected
for the request. Omit harness diagrams and unrelated code around embedded
prompts. Recheck the selection against the local inventory before each send.
If the evidence changed, require a fresh preview. Scheduled scans never
include these selections.

## Scan

```mermaid
flowchart TD
    %% title Scan
    batch[Select exchanges] --> prompt[Discovery scan]
    batch --> context[Request context]
    prompt --> request[Assemble request]
    context --> request
    request --> codex[Codex subscription]
    request --> api[Chat Completions]
    codex --> check[Validate patterns]
    api --> check
    check --> save[Save results]
    save --> cards[Group discoveries]
    %% note batch Manual and scheduled scans group exchanges into batches. Each exchange includes the user request, assistant reply and user follow-up.
    %% code batch discovery.py#preview
    %% Execution batch Take the next group of exchanges. If it still exceeds the limit after trimming history, halve the group and try again. Continue with the remaining exchanges.
    %% Failures batch If a single exchange is still too large, stop and ask for a narrower selection.
    %% asset prompt ../system-prompts/discovery-scan.md
    %% code prompt discovery.py#request
    %% note prompt Expand the template and resolve its references against the request inputs.
    %% Data prompt Keep every exchange in the current group. When the request is too large, halve the number of earlier titles until it fits or no titles remain.
    %% note context Each exchange contains a request, reply and follow-up. Earlier titles help match patterns. Menu data describe Obo. Manual scans can also include selected asset names, text or lines to check existing coverage.
    %% sample context scan
    %% code context discovery.py#current_obo
    %% note request Check the request size. Shrink optional history first, then split oversized batches.
    %% code request model.py#request
    %% Constraints request Check the size of the complete request, including instructions and evidence, before sending. The limit is 64 KiB.
    %% code codex codex.py#review
    %% code api model.py#send
    %% note codex Start a temporary read-only session. Supply the instructions in a file and send the evidence separately.
    %% note api Send instructions and evidence separately to the chosen service. Require a complete structured reply.
    %% note check Validate the finding and its citations. Check the category in any accompanying assessment. Reopening a protected decision requires a fresh correction.
    %% asset check ../specs/finding.md
    %% code check discovery.py#parse_scan
    %% Constraints check Accept at most 32 patterns. Each needs at least one citation. Every citation must identify a supplied exchange and occur only once in that pattern.
    %% Failures check If a check fails, reject the batch before saving its results.
    %% note save Store completed exchanges locally, including negative results. Earlier findings can help match later batches.
    %% code save discovery.py#save_scan
    %% State save Save findings and negative results together. A recheck replaces only the approved negative results.
    %% note cards Group recurring patterns across conversations. A new skill can qualify from two distinct substantive follow-ups within one conversation.
    %% code cards discovery.py#groups
```

## Assessment

```mermaid
flowchart TD
    %% title Assessment
    examples[Select examples] --> assess[Discovery assessment]
    assess --> submit[Check preview and send]
    submit --> validate[Validate assessment]
    validate --> persist[Save supported assessment]
    %% code examples discovery.py#context
    %% code assess app.py#discovery_request
    %% asset assess ../system-prompts/discovery-assessment.md
    %% code submit app.py#analyse_discovery
    %% Constraints submit Recheck the approved evidence before sending the assessment request.
    %% asset validate ../specs/assessment.md
    %% code validate discovery.py#validate_assessment
    %% note validate Verify all citations and preserve the target category and creation proposal.
    %% code persist discovery.py#save_assessment
```

## Diagnosis

```mermaid
flowchart TD
    %% title Diagnosis
    evidence[Select evidence] --> diagnose[Discovery diagnosis]
    diagnose --> send[Check preview and send]
    send --> verify[Check citations and finding]
    verify --> feedback[Save supported diagnosis]
    %% code evidence discovery.py#context
    %% code diagnose app.py#discovery_request
    %% asset diagnose ../system-prompts/discovery-diagnosis.md
    %% code send model.py#send
    %% code verify discovery.py#validate
    %% code feedback app.py#analyse_discovery
    %% note feedback Keep the existing assessment intact. A null finding creates no diagnosis.
```

## Discussion

```mermaid
flowchart TD
    %% title Discussion
    select[Select current evidence] --> discuss[Discovery discussion]
    discuss --> history[Limit previous turns]
    history --> ask[Check context and send]
    ask --> saveReply[Validate and store reply]
    %% code select discussion.py#evidence
    %% asset discuss ../system-prompts/discovery-discussion.md
    %% code discuss discussion.py#prepare
    %% code history discussion.py#recent
    %% Data history Keep only consecutive turns with matching evidence and provider settings, up to the configured limit or the approved trial limit.
    %% Constraints history Check trial authority before preview and send. Require a fresh preview if the outgoing history or trial changed.
    %% code ask app.py#send_discussion
    %% code saveReply discussion.py#save
    %% note saveReply Store the conversation locally. Replies cannot apply changes.
```
