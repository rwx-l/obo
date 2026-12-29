# Discovery reassessment outcomes

After **Analyse**, an outdated discovery could return to the same screen with
no visible way to confirm the problem. The model could find no improvement
or the request could fail. Neither result replaced the old assessment, and
the interface required a current assessment to display **Still an issue**.

## Reproduce and verify

Build the interface with `npm run build`, then run the browser regression in
[tests/test_discovery.py](../../tests/test_discovery.py).

```sh
.venv/bin/python -m pytest -q tests/test_discovery.py -k reassessment_outcome --tb=short
```

Before the fix, the test timed out waiting for the **No improvement found**
heading. The test now simulates both an empty assessment and a failed request.
It reloads the window and checks that the user can confirm, edit, reopen and
dismiss the discovery. Separate checks cover evidence changes, successful
reassessment, deletion and confirmation without a model request.

## Fix

Commit `2844934` saves the latest empty result or request error separately
from the previous assessment. Obo displays it only for the matching project,
history folder, discovery and evidence version. Saving a new assessment clears
that status. A categorized discovery can accept a user-written next step even
if the previous advice is outdated. Obo still checks the current evidence
version before saving a decision.

The earlier client did not keep a per-discovery record of failed or empty
attempts. The outcome of a particular request made before this fix cannot be
reconstructed from the old assessment.
