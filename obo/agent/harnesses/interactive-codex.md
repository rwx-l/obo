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

This terminal session runs independently of [model reviews](model-requests.md).

```mermaid
flowchart TD
    select[Select project] --> session[Open terminal]
    session --> reuse[Reuse session]
    session --> start[Start Codex]
    %% code select terminal.py#select
    %% note select Check the chosen directory and locate the local Codex CLI.
    %% code session terminal.py#_show
    %% note session Look up the terminal for this directory.
    %% note reuse Bring the existing terminal back into view.
    %% note start Launch Codex with the user’s own configuration. Interactive input stays in the native terminal.
```
