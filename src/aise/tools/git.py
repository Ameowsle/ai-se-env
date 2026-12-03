"""Commit approved artefacts with the producing agent as author (who wrote what is visible in git)."""
from __future__ import annotations

import subprocess
from pathlib import Path


def commit_as_agent(path: Path, agent: str, message: str) -> str:
    """Commit everything below `path`. Returns a short status line, never raises."""
    author = f"{agent} <{agent.lower()}@aise.local>"
    try:
        subprocess.run(["git", "add", "--", str(path)], cwd=path, check=True, capture_output=True)
        proc = subprocess.run(
            ["git", "commit", "--author", author, "-m", message, "-m", "Approved-by: developer", "--", str(path)],
            cwd=path, capture_output=True, text=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        return f"git commit skipped: {e}"
    return "committed" if proc.returncode == 0 else f"git commit skipped: {proc.stdout.strip() or proc.stderr.strip()}"
