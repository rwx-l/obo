# Model requests

Send the assembled system prompt separately from the selected evidence.
Apply a shared reply limit to reviews. Discovery sets its own scan limit.
Both providers enforce a 64 KiB request and response limit.

```toml
review_output_tokens = 1800
api_timeout_seconds = 45
codex_timeout_seconds = 120
```

The model service receives separate system and user messages and returns a structured reply.
For every subscription request, Obo checks ChatGPT sign-in and starts a
temporary, read-only Codex session. Its instructions file replaces the usual
base instructions with the assembled workflow prompt.
Only the selected evidence goes into the user message. Codex can still supply permissions,
tool descriptions and environment details. Obo removes the temporary files
when the request ends.
The interactive Codex tab runs separately with the user's own settings.

When a user includes a saved next step, prepend the saved-step instructions
to the skill or file review. Include route guidance only when the file or
workflow review contains possible routes. Section order follows the template.
Only trusted request settings select optional sections. Evidence stays
separate from instructions.

Obo supplies field names and the response format for each task. It checks
that the request includes the information the guidance refers to. A review
must cite the selected evidence. Editing a file requires separate approval.

```mermaid
flowchart TD
    assemble[Assemble request] --> send[Select provider]
    send --> codex[Codex subscription]
    send --> api[Chat Completions]
    api --> response[Return structured reply]
    codex --> response
    %% code assemble model.py#request
    %% code send model.py#send
    %% code codex codex.py#review
    %% note api Send separate system and user messages with the requested token limit.
    %% note response The calling workflow checks its response contract and citations.
```
