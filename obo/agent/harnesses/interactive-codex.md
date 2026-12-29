# Interactive Codex

Start the local Codex CLI in the selected project directory. In development,
also allow the trusted Obo checkout. Reuse one terminal per directory.

Set the working directory, workspace-write sandbox and on-request approvals.
Route approvals to the user. Keep the user's CLI sign-in and model settings.
Run without the shared daemon or alternate screen. Keep terminal input and
output inside the native terminal. Ask before closing the window while
any session is starting or running, including hidden sessions.

```toml
scrollback_lines = 10000
spawn_timeout_ms = 10000
```

This terminal session runs independently of [model reviews](model-requests.md).

```mermaid
flowchart TD
    select[Select project] --> session[Open terminal]
    session --> reuse[Reuse session]
    session --> start[Prepare Codex launch]
    start --> run[Start Codex]
    run --> ended[Session ended]
    ended --> restart[Offer manual restart]
    %% code select terminal.py#select
    %% note select Open the active project or the trusted development checkout.
    %% Failures select Reject other folders, extra launch arguments and missing terminal support.
    %% code session terminal.py#_show
    %% note session Look up the terminal by directory.
    %% State session Switching directories leaves the other terminal running.
    %% note reuse Show the existing terminal, including its history and any restart button.
    %% code start terminal.py#launch_args
    %% note start Check the directory and locate Codex on every launch. Set workspace write access and on-request approvals.
    %% Concurrency run Start asynchronously with the configured startup timeout.
    %% Failures ended On failure or exit, disable input.
    %% note restart Recheck the directory and CLI before opening a fresh session in the same directory.
```
