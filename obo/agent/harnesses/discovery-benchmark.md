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

The [benchmark runner](../../benchmark.py) compares groups of citations
and categories across trials. A blank category means no finding is expected.
