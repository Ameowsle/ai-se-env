"""Deterministic checks of the deployment artefacts (no LLM), for P6: do they refer to files that exist,
do the scripts parse, and does the app actually start?"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
from pathlib import Path

from pydantic import BaseModel

COPY = re.compile(r"^\s*(?:COPY|ADD)\s+(.+)$", re.M | re.I)
START = re.compile(r"^\s*(?:CMD|ENTRYPOINT)\b", re.M | re.I)
COMPOSE_PATH = re.compile(r"^\s*(build|context|dockerfile)\s*:\s*['\"]?([^'\"\s#{}]+)['\"]?\s*$", re.M)
# `python` run as a command in a shell script (not python3, not a word in an echo or a comment)
BARE_PYTHON = re.compile(r"(?:^|[;&|(`]|\$\()\s*(?:\w+=\S*\s+)*(?:exec\s+)?(?:\w+=\S*\s+)*python(?=\s|$)", re.M)
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")


class RunResult(BaseModel):
    ok: bool
    summary: str
    output: str = ""


def _copy_sources(args: str) -> list[str]:
    """Source paths of one COPY/ADD instruction; empty for `--from=stage`, whose sources are not in the context."""
    args = args.strip()
    if args.startswith("["):
        try:
            parts = json.loads(args)
        except json.JSONDecodeError:
            return []
    else:
        parts = args.split()
    flags = [p for p in parts if p.startswith("--")]
    if any(f.startswith("--from") for f in flags):
        return []
    paths = [p for p in parts if not p.startswith("--")]
    return [p for p in paths[:-1] if "$" not in p and "://" not in p]


def _exists(base: Path, pattern: str) -> bool:
    pattern = pattern.rstrip("/") or "."
    return any(base.glob(pattern)) if any(c in pattern for c in "*?[") else (base / pattern).exists()


def check_deployment(root: Path) -> list[str]:
    """Problems that would stop the deployment from working: missing files, syntax errors, no start command."""
    deploy = root / "deploy"
    files = sorted(p for p in deploy.rglob("*") if p.is_file()) if deploy.exists() else []
    if not files:
        return ["there are no deployment artefacts in deploy/"]
    problems = []
    for p in files:
        rel = p.relative_to(root).as_posix()
        text = p.read_text(encoding="utf-8", errors="replace")
        if p.suffix == ".sh":
            r = subprocess.run(["bash", "-n", str(p)], capture_output=True, text=True)
            if r.returncode:
                problems.append(f"{rel}: shell syntax error: {r.stderr.strip()[:200]}")
            if BARE_PYTHON.search(text):
                problems.append(f"{rel}: calls `python`, which macOS and many Linux systems do not have; "
                                "use `python3` (or `${PYTHON:-python3}`)")
        if p.name.startswith("Dockerfile"):
            if not START.search(text):
                problems.append(f"{rel}: no CMD or ENTRYPOINT, so the container does not start the app")
            for m in COPY.finditer(text):
                for src in _copy_sources(m[1]):
                    if not _exists(root, src):     # the build context is the project root (DeployerAgent rule)
                        problems.append(f"{rel}: COPY source '{src}' does not exist in the project")
        if p.name in COMPOSE_FILES:
            context = p.parent
            for key, value in COMPOSE_PATH.findall(text):
                if key in ("build", "context"):
                    context = (p.parent / value).resolve()
                    if not context.exists():
                        problems.append(f"{rel}: build context '{value}' does not exist")
                elif not (context / value).exists():
                    problems.append(f"{rel}: dockerfile '{value}' does not exist (relative to its build context)")
    return problems


def _stop(proc: subprocess.Popen) -> str:
    """Stop the app and everything it started, and return what it printed."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except ProcessLookupError:
            break
        try:
            return proc.communicate(timeout=3)[0] or ""
        except subprocess.TimeoutExpired:
            continue
    return ""


def smoke_run(root: Path, script: str = "deploy/run.sh", timeout: int = 20) -> RunResult:
    """Start the app the way a user would, with the generated start script. A script that ends with exit
    code 0, or is still running after `timeout` seconds (a server), counts as started."""
    path = root / script
    if not path.exists():
        return RunResult(ok=False, summary=f"{script} does not exist")
    proc = subprocess.Popen(["bash", str(path)], cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        out = proc.communicate(timeout=timeout)[0] or ""
    except subprocess.TimeoutExpired:
        out = _stop(proc)
        return RunResult(ok=True, output=out[-3000:],
                         summary=f"still running after {timeout} s (a server or a long setup), then stopped")
    if proc.returncode == 0:
        return RunResult(ok=True, summary="ran and exited with code 0", output=out[-3000:])
    return RunResult(ok=False, summary=f"failed with exit code {proc.returncode}", output=out[-3000:])


def docker_build(root: Path, tag: str, timeout: int = 600) -> RunResult:
    """Build the image from deploy/Dockerfile with the project root as context, if Docker is installed."""
    if not shutil.which("docker"):
        return RunResult(ok=False, summary="Docker is not installed on this machine; use deploy/run.sh instead")
    if not (root / "deploy/Dockerfile").exists():
        return RunResult(ok=False, summary="deploy/Dockerfile does not exist")
    try:
        proc = subprocess.run(["docker", "build", "-f", "deploy/Dockerfile", "-t", tag, "."], cwd=root,
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return RunResult(ok=False, summary=f"docker build did not finish within {timeout} s")
    out = proc.stdout + proc.stderr
    if proc.returncode == 0:
        return RunResult(ok=True, summary=f"image {tag} built", output=out[-3000:])
    return RunResult(ok=False, summary=f"docker build failed (exit code {proc.returncode})", output=out[-3000:])
