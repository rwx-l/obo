# Interactive Codex

Start the local Codex CLI in the selected project directory. In development,
also allow the trusted Obo checkout. Keep a separate terminal per directory
and reuse it when switching tabs.

Run with the user's normal Codex configuration and approval settings.
Keep terminal input and output inside the native terminal. Ask before
closing the window while sessions are running.

```toml
scrollback_lines = 10000
spawn_timeout_ms = 10000
```

The [native terminal](../../terminal.py) implements these rules. This
session runs independently of [model reviews](model-requests.md).
