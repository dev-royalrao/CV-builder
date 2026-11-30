"""Run Claude Code unattended (``claude -p``) for Job Finder searches and applications.

The app does no AI work itself. A button in the app starts the user's own signed-in
Claude Code CLI in the repository with a short prompt that points it at a skill
(``.claude/skills/job-finder`` or ``job-creator``). Each run is recorded in
``data/agent_runs.json`` with its status and a log file in ``data/agent_logs/``.
"""

import asyncio
import glob
import json
import logging
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from app.config import settings
from app.tenancy import current_owner

logger = logging.getLogger(__name__)

RunKind = Literal["search", "scan", "apply"]
RUN_TIMEOUT_SECONDS = 40 * 60
MAX_RUNS_KEPT = 50

# What the unattended agent may do: read/write files, the resume-matcher command,
# and the web. Nothing else (no git, no rm, no arbitrary shell).
ALLOWED_TOOLS = [
    "Read",
    "Write",
    "Edit",
    "Glob",
    "Grep",
    "WebSearch",
    "WebFetch",
    "Bash(uv run --directory:*)",
    "Bash(uv run resume-matcher:*)",
    "Bash(mkdir -p:*)",
    "Bash(curl -s:*)",
]

_LOCK = threading.Lock()
_TASKS: set[asyncio.Task[None]] = set()


class ClaudeNotFoundError(Exception):
    """No Claude Code CLI on this machine."""


def repo_root() -> Path:
    """The backend folder (parent of ``data/``): agent runs start here, next to ``.claude/skills``."""
    return settings.data_dir.resolve().parent


def _runs_path() -> Path:
    return settings.data_dir / "agent_runs.json"


def _logs_dir() -> Path:
    path = settings.data_dir / "agent_logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def find_claude() -> str:
    """Path of the Claude Code CLI.

    ``CLAUDE_BIN`` wins, then ``claude`` on PATH, then the newest copy bundled with
    the Claude desktop app on macOS (its folder name changes with every update).
    """
    override = os.environ.get("CLAUDE_BIN")
    if override and Path(override).exists():
        return override
    on_path = shutil.which("claude")
    if on_path:
        return on_path
    pattern = str(
        Path.home()
        / "Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude"
    )
    bundled = sorted(glob.glob(pattern), key=os.path.getmtime, reverse=True)
    if bundled:
        return bundled[0]
    raise ClaudeNotFoundError("Claude Code is not installed.")


def claude_available() -> bool:
    """Whether a Claude Code CLI can be found."""
    try:
        find_claude()
    except ClaudeNotFoundError:
        return False
    return True


def _read_runs() -> list[dict[str, Any]]:
    try:
        data = json.loads(_runs_path().read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return data if isinstance(data, list) else []


def _write_runs(runs: list[dict[str, Any]]) -> None:
    path = _runs_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(runs[-MAX_RUNS_KEPT:], indent=2), encoding="utf-8")
    tmp.replace(path)


def _update_run(run_id: str, **fields: Any) -> dict[str, Any] | None:
    with _LOCK:
        runs = _read_runs()
        for run in runs:
            if run["id"] == run_id:
                run.update(fields)
                _write_runs(runs)
                return run
    return None


def _pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def list_runs(kind: RunKind | None = None) -> list[dict[str, Any]]:
    """Runs, newest first. A run whose process vanished (app restarted) is failed."""
    with _LOCK:
        runs = _read_runs()
        changed = False
        for run in runs:
            if run.get("status") == "running" and not _pid_alive(run.get("pid")):
                tracked = any(
                    t.get_name() == run["id"] and not t.done() for t in _TASKS
                )
                if not tracked:
                    run["status"] = "failed"
                    run["message"] = "Stopped (the app was restarted)."
                    run["finished_at"] = _now()
                    changed = True
        if changed:
            _write_runs(runs)
    if kind:
        runs = [r for r in runs if r.get("kind") == kind]
    return list(reversed(runs))


def get_run(run_id: str) -> dict[str, Any] | None:
    """One run by id."""
    return next((r for r in list_runs() if r["id"] == run_id), None)


def active_run(kind: RunKind, target: str | None = None) -> dict[str, Any] | None:
    """A run of this kind (and target) that is still going."""
    for run in list_runs(kind):
        if run.get("status") == "running" and (
            target is None or run.get("target") == target
        ):
            return run
    return None


def _tail(path: Path, limit: int = 600) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text.strip()[-limit:]


async def _supervise(
    run_id: str, proc: asyncio.subprocess.Process, log_path: Path
) -> None:
    try:
        code = await asyncio.wait_for(proc.wait(), timeout=RUN_TIMEOUT_SECONDS)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        _update_run(
            run_id,
            status="failed",
            finished_at=_now(),
            message="Took too long and was stopped.",
        )
        return
    except asyncio.CancelledError:
        proc.kill()
        raise
    if code == 0:
        _update_run(run_id, status="done", finished_at=_now(), message=_tail(log_path))
    else:
        logger.error("Claude run %s exited with %s: %s", run_id, code, _tail(log_path))
        _update_run(
            run_id,
            status="failed",
            finished_at=_now(),
            message="Claude Code stopped with an error. See the run log.",
        )


async def start_run(
    kind: RunKind, prompt: str, target: str | None = None, label: str = ""
) -> dict[str, Any]:
    """Start Claude Code in the background on ``prompt`` and record the run."""
    claude = find_claude()
    run_id = uuid4().hex[:12]
    log_path = _logs_dir() / f"{run_id}.log"
    env = {
        **os.environ,
        "PATH": os.pathsep.join(
            [
                str(Path.home() / ".local/bin"),
                str(Path.home() / ".local/node/current/bin"),
                "/opt/homebrew/bin",
                "/usr/local/bin",
                os.environ.get("PATH", "/usr/bin:/bin"),
            ]
        ),
        "JOB_RESUME_CREATOR_RUN_ID": run_id,
        "JOB_RESUME_CREATOR_OWNER": current_owner.get() or "",
    }
    full_prompt = prompt.replace("{run_id}", run_id)
    with log_path.open("wb") as log:
        proc = await asyncio.create_subprocess_exec(
            claude,
            "-p",
            full_prompt,
            "--permission-mode",
            "acceptEdits",
            "--allowedTools",
            *ALLOWED_TOOLS,
            cwd=str(repo_root()),
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,
        )
    run = {
        "id": run_id,
        "kind": kind,
        "target": target,
        "label": label,
        "status": "running",
        "pid": proc.pid,
        "started_at": _now(),
        "finished_at": None,
        "message": "",
        "log": str(log_path),
    }
    with _LOCK:
        runs = _read_runs()
        runs.append(run)
        _write_runs(runs)
    task = asyncio.create_task(_supervise(run_id, proc, log_path), name=run_id)
    _TASKS.add(task)
    task.add_done_callback(_TASKS.discard)
    return run


def read_log(run_id: str) -> str:
    """The run's output so far (last 20,000 characters)."""
    run = get_run(run_id)
    if not run:
        return ""
    return _tail(Path(run["log"]), 20_000)


def stop_run(run_id: str) -> bool:
    """Stop a running run."""
    run = get_run(run_id)
    if not run or run.get("status") != "running":
        return False
    try:
        os.killpg(run["pid"], 15)
    except OSError as e:
        logger.warning("Could not stop run %s: %s", run_id, e)
    _update_run(run_id, status="failed", finished_at=_now(), message="Stopped.")
    return True
