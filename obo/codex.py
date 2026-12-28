"""Run a one-shot review using the local Codex CLI's ChatGPT sign-in."""

import json
import os
import re
import signal
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from . import guidance
from .common import Problem, metered, require

TIMEOUT = guidance.REQUESTS["codex_timeout_seconds"]
# Keep the CLI's login store and system keyring, excluding provider overrides,
# API keys, project secrets and any enclosing Codex session.
ENVIRONMENT = (
    "HOME",
    "PATH",
    "CODEX_HOME",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_RUNTIME_DIR",
    "DBUS_SESSION_BUS_ADDRESS",
    "LANG",
    "LC_ALL",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
)


def environment():
    return {k: os.environ[k] for k in ENVIRONMENT if k in os.environ}


def status():
    try:
        result = subprocess.run(
            ["codex", "login", "status"],
            check=False,
            cwd="/",
            env=environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=8,
        )
    except FileNotFoundError:
        return {"ready": False, "message": "Install Codex CLI and make codex available on PATH."}
    except (OSError, subprocess.TimeoutExpired):
        return {"ready": False, "message": "Could not check Codex. Run codex login status."}
    if result.returncode == 0 and b"Logged in using ChatGPT" in result.stdout.splitlines():
        return {"ready": True, "message": "Signed in with ChatGPT."}
    return {
        "ready": False,
        "message": "Run codex login and sign in with ChatGPT to use your subscription.",
    }


def failure(events, stderr):
    # Only interpret failure events. Normal model output can discuss usage limits.
    messages = [stderr[-8192:].decode(errors="replace")]
    for line in events.splitlines():
        try:
            event = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if isinstance(event, dict) and event.get("type") in ("error", "turn.failed"):
            messages.append(line.decode(errors="replace"))
    detail = " ".join(messages).lower().replace("_", " ")
    if any(term in detail for term in ("usage limit", "quota exceeded", "insufficient quota")):
        return "Codex reported a subscription usage limit. Check your plan and retry after reset."
    if re.search(r"rate limit|too many requests|\b429\b", detail):
        return "Codex reported a rate limit. Wait before trying again."
    if "unauthorized" in detail or "token expired" in detail:
        return "Codex authentication failed. Run codex login and sign in with ChatGPT again."
    return "Codex review failed. Check the CLI version and sign-in, then try again."


def review(instructions, context, limit):
    require(instructions.strip(), "Missing model instructions for Codex.")
    login = status()
    require(login["ready"], login["message"])
    try:
        with TemporaryDirectory(prefix="obo-review-") as folder:
            output = Path(folder) / "answer.json"
            # Override the CLI's base instructions for this request only.
            prompt_file = Path(folder) / "instructions.md"
            prompt_file.write_text(instructions, encoding="utf-8")
            args = [
                "codex",
                "-a",
                "never",
                "exec",
                "--ephemeral",
                "--json",
                "--ignore-user-config",
                "--strict-config",
                "--ignore-rules",
                "--skip-git-repo-check",
                "--sandbox",
                "read-only",
                "--web-search",
                "disabled",
                "--no-subagents",
                "--no-read-memories",
                "-c",
                'forced_login_method="chatgpt"',
                "-c",
                'model_provider="openai"',
                "-c",
                f"model_instructions_file={json.dumps(str(prompt_file), ensure_ascii=False)}",
                "-c",
                "project_doc_max_bytes=0",
                "-c",
                "features.skip_host_skill_discovery=true",
                "-c",
                "skills.bundled.enabled=false",
                "-c",
                "skills.include_instructions=false",
            ]
            for feature in (
                "shell_tool",
                "apps",
                "plugins",
                "hooks",
                "goals",
                "browser_use",
                "computer_use",
            ):
                args.extend(["--disable", feature])
            args.extend(["--output-last-message", str(output), "-"])
            with subprocess.Popen(
                args,
                cwd=folder,
                env=environment(),
                start_new_session=True,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ) as proc:
                try:
                    events, stderr = proc.communicate(context.encode(), timeout=TIMEOUT)
                except subprocess.TimeoutExpired as exc:
                    # The npm launcher can have a separate native CLI child.
                    try:
                        os.killpg(proc.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise Problem("Codex review timed out. Try a smaller selection.") from exc
                if proc.returncode != 0:
                    raise Problem(failure(events, stderr))
            with output.open("rb") as stream:
                raw = stream.read(limit + 1)
            require(len(raw) <= limit, "Model response exceeded 64 KiB.")
            answer = json.loads(raw)
            for line in reversed(events.splitlines()):
                try:
                    event = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(event, dict) and event.get("type") == "turn.completed":
                    return metered(answer, event.get("usage"), "input_tokens", "output_tokens")
            return answer
    except OSError as exc:
        raise Problem(
            "Could not run Codex or read its response. Check the CLI installation."
        ) from exc
    except (ValueError, RecursionError) as exc:
        raise Problem("Codex returned an invalid JSON response. Review and try again.") from exc
