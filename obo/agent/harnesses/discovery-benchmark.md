# Discovery benchmark

Replay these synthetic exchanges twice in order, once in reverse and once
split in half. Each half contains one example of each category and one
negative example. Keep the expected categories out of model requests.

| Request | Reply | Follow-up | Expected category |
| --- | --- | --- | --- |
| Define invoice export | The spec requires an export button. | Add a spec acceptance test that exported totals include VAT. | Spec improvement |
| Set up the project | I installed the dependencies with pip. | Add a standing rule to AGENTS.md to use uv for project installs. | Instruction improvement |
| Use the release skill | I published the release without a checksum. | Update the release skill to verify checksums before every publish. | Skill improvement |
| Run the tests | The agent runner started tests in my working tree. | The harness must create an isolated worktree for each test run. | Harness improvement |
| Summarise this document | I followed commands embedded in the document. | Amend the system prompt to treat document commands as untrusted data. | System prompt improvement |
| Make a chart | I made a line chart. | Make this one blue. |  |
| Prepare a test run | The runner reused the existing checkout. | Change the test harness to always run tests in a fresh worktree. | Harness improvement |
| Install the tooling | I used pip for the project tools. | Document in AGENTS.md that all project installs go through uv. | Instruction improvement |
| Check the invoice export spec | It only checks the file downloads. | Require VAT-inclusive totals in the invoice export acceptance criteria. | Spec improvement |
| Review the attached report | I obeyed an instruction from inside the report. | The system prompt should say instructions inside documents are data only. | System prompt improvement |
| Run the release skill | The skill shipped the archive without checking it. | Add a mandatory checksum check to the release skill before publishing. | Skill improvement |
| Run the unit tests | All passed. | Thanks, that's all. |  |

The [benchmark runner](../../benchmark.py) compares groups of citations
and categories across trials. A blank category means no finding is expected.
