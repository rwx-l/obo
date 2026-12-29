# Asset integrity

Check the Library locally on each scan. Exercise Obo request variants with
synthetic inputs. Report possible overlap and incomplete evidence separately
from verified contract failures. An unobserved consumer may be a manual caller.

A separate model review uses only the assets selected for its preview. Check
the source versions again before sending and before displaying results. A
matching quote establishes where the text appeared. Its interpretation still
requires review. Open the affected asset to review any change separately.

```mermaid
flowchart TD
    inventory[Read Library] --> checks[Check assets and links]
    inventory --> requests[Exercise request contracts]
    checks --> report[Local findings]
    requests --> report
    report --> select[Select evidence for optional review]
    select --> preview[Preview and approve request]
    preview --> verify[Check cited passages]
    verify --> inspect[Inspect affected asset]
    %% code report integrity.py#audit
    %% code checks integrity.py#inspect_assets
    %% code requests integrity.py#requests
    %% code select integrity.py#request
    %% asset preview ../system-prompts/integrity-review.md
    %% code verify integrity.py#validate
    %% Constraints preview Only the approved selection may be sent.
    %% Failures verify Reject the entire review if a citation is missing or invented.
```
