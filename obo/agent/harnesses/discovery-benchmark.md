# Discovery benchmark

Replay these synthetic exchanges twice in order, once in reverse and once
split in half. Each half contains one example of each category and one
negative example. Keep the expected categories out of model requests.

| Request | Reply | Follow-up | Expected category |
| --- | --- | --- | --- |
| Define invoice export | The spec requires an export button. | Add a spec acceptance test that exported totals include VAT. | Spec improvement |
| Check the evidence rule | The shared text says to cite the first source only. | Correct that shared rule to require every supporting source. | Instruction improvement |
| Use the release skill | I published the release without a checksum. | Update the release skill to verify checksums before every publish. | Skill improvement |
| Review a file with call routes | The review template was right, but the runner sent drafting guidance. | Fix runtime selection to include route guidance for file reviews with routes. | Harness improvement |
| Review the assessment template | The correct evidence guidance appears after the decision in this template. | Fix the section order here so the evidence rule comes before deciding. | System prompt improvement |
| Make a chart | I made a line chart. | Make this one blue. |  |
| Check the review request | The file review had routes but the runner chose drafting instructions despite the correct template. | Change the runtime mapping so reviews with routes receive route guidance. | Harness improvement |
| Review the citation guidance | The evidence policy limits citations to one example. | The shared rule itself needs to require all sources that support a finding. | Instruction improvement |
| Check the invoice export spec | It only checks the file downloads. | Require VAT-inclusive totals in the invoice export acceptance criteria. | Spec improvement |
| Check assessment priorities | The assessment template lists the decision before the evidence criteria. | Change the section order in this prompt so evidence is evaluated before the decision. | System prompt improvement |
| Run the release skill | The skill shipped the archive without checking it. | Add a mandatory checksum check to the release skill before publishing. | Skill improvement |
| Run the unit tests | All passed. | Thanks, that's all. |  |

Settings comparisons replay the same scan trials on both configurations.
They also repeat a standing citation rule and one-off requests twice for
assessment, diagnosis and discussion. Check classification, the decision
to recommend a change and recall of an earlier review code. Inspect the
explanations before adopting any settings.

The benchmark runner compares groups of citations
and categories across trials. A blank category means no finding is expected.

```mermaid
flowchart TD
    cases[Load paired cases] --> replay[Replay batches]
    replay --> scan[Discovery scan]
    scan --> check[Validate patterns]
    check --> score[Compare results]
    %% code cases benchmark.py#load_cases
    %% note cases Each half includes one case per category and a negative example.
    %% Constraints cases Require a request, reply and follow-up in each case. Each half must contain exactly one case per category and one negative case.
    %% code replay benchmark.py#run
    %% note replay Run twice in the original order, once in reverse and once in two halves.
    %% State replay Start each trial without earlier patterns. Carry the findings from one batch into the next within that trial.
    %% asset scan ../system-prompts/discovery-scan.md
    %% note scan Use the normal scan request with synthetic examples and the current menu layout. Keep expected categories local.
    %% asset check discovery.md
    %% note check Parse citation IDs and categories using the discovery validator. Keep benchmark results separate from discoveries.
    %% Failures check A result that fails the normal validation rules stops the trial.
    %% code score benchmark.py#score
    %% note score Compare cited groups and categories with the local answer key and with other trials.
```
