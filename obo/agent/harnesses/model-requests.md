# Model requests

Obo sends a system prompt and the selected JSON context. When the user
includes a saved next step, prepend the saved-step instructions to the
skill or file review. Include route guidance only when the file or workflow review
contains possible routes. Section order follows the template. Only trusted request
fields select optional sections, and their contents stay in the JSON. Discovery scans need more output space because a
single request can return several assessments.

```toml
scan_batch = 12
scan_output_tokens = 6000
review_output_tokens = 1800
discussion_turns = 8
api_timeout_seconds = 45
codex_timeout_seconds = 120
```

The API receives separate system and user messages and returns a JSON object.
For every subscription request, Obo checks ChatGPT sign-in and starts a
temporary, read-only Codex session. A per-request `model_instructions_file`
replaces the CLI’s base instructions with the assembled workflow prompt.
Only the JSON context goes to stdin. Codex can still supply permissions,
tool descriptions and environment details. Obo removes the temporary files
when the request ends.
The interactive Codex tab runs separately with the user's own settings.

Both providers enforce the 64 KiB request and response limits. A review
must cite the selected evidence. Editing a file requires separate approval.

The [app](../../app.py) selects the workflow and checks approval.
[Discovery](../../discovery.py) and [discussion](../../discussion.py) build
the context. The [model client](../../model.py) and [Codex runner](../../codex.py)
enforce the provider limits and tool restrictions.
