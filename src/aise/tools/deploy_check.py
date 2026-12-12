"""Deterministic checks of the deployment artefacts (no LLM), for P6: do they refer to files that exist,
do the scripts parse, and does the app actually start?"""
from __future__ import annotations

import atexit
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from .testing import clean_env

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
    pattern = pattern.strip("/") or "."           # Docker reads a leading / as the root of the build context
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
            r = subprocess.run(["bash", "-n", rel], cwd=root, capture_output=True, text=True)   # no absolute path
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
    proc = subprocess.Popen(["bash", str(path)], cwd=root, env=clean_env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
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


# ---------------------------------------------------------------- run the app for the developer (D42)
URL = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::\]|\[::1\])(?::(\d{2,5}))?[^\s'\"<>)]*")
# A port the run script sets with a default, e.g. `export FLATSHARE_PORT="${FLATSHARE_PORT:-8000}"`
PORT_VAR = re.compile(r"\b(\w*PORT)=\"?\$\{\1:-(\d{2,5})\}")
PORT_HINTS = (re.compile(r"--port[ =](\d{2,5})\b"),                       # run.sh: --port 8000
              re.compile(r"[\"']?(\d{2,5}):\d{2,5}[\"']?\s*$", re.M),     # compose: "8000:8000"
              re.compile(r"^\s*EXPOSE\s+(\d{2,5})", re.M | re.I))            # Dockerfile: EXPOSE 8000


def port_open(port: int, host: str = "127.0.0.1") -> bool:
    """Something accepts connections on this port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex((host, port)) == 0


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def port_setting(root: Path, script: str = "deploy/run.sh") -> tuple[str, int | None]:
    """The port the app will listen on, from the run script, the compose file or the Dockerfile, and the variable
    of the run script that sets it ("" if there is none)."""
    run = (root / script).read_text(encoding="utf-8", errors="replace") if (root / script).exists() else ""
    if m := PORT_VAR.search(run):
        return m[1], int(m[2])
    texts = [run] + [(root / "deploy" / n).read_text(encoding="utf-8", errors="replace")
                     for n in (*COMPOSE_FILES, "Dockerfile") if (root / "deploy" / n).exists()]
    for pattern in PORT_HINTS:
        for text in texts:
            if m := pattern.search(text):
                return "", int(m[1])
    return "", None


@dataclass
class LiveApp:
    """The generated app, started with its run script and kept running until the developer stops it."""
    root: Path
    proc: subprocess.Popen
    log: Path
    port: int | None
    tag: str = ""                         # where it was started (the UI stops it when the developer moves on)
    note: str = ""                        # e.g. that another port was used because the usual one was taken
    started: float = field(default_factory=time.monotonic)

    @property
    def running(self) -> bool:
        return self.proc.poll() is None

    @property
    def exit_code(self) -> int | None:
        return self.proc.poll()

    def output(self, limit: int = 3000) -> str:
        try:
            return self.log.read_text(encoding="utf-8", errors="replace")[-limit:]
        except FileNotFoundError:
            return ""

    def url(self) -> str:
        """Where the app can be opened: a URL it printed, or its port once something listens there."""
        if not self.running:
            return ""
        for m in URL.finditer(self.output(20000)):
            port = int(m[1]) if m[1] else 80
            if port_open(port):
                return f"http://localhost:{port}/"
        if self.port and port_open(self.port):
            return f"http://localhost:{self.port}/"
        return ""

    def stop(self) -> None:
        """Stop the app and everything it started, so that its port is free again."""
        if self.running:
            _stop(self.proc)
        self.log.unlink(missing_ok=True)


_LIVE: dict[str, LiveApp] = {}            # one running app per project, for the lifetime of the UI process


def live_app(root: Path) -> LiveApp | None:
    return _LIVE.get(str(root.resolve()))


def stop_live(root: Path | None = None) -> None:
    """Stop the running app of one project, or of every project (when the UI process ends)."""
    for key in [str(root.resolve())] if root else list(_LIVE):
        if app := _LIVE.pop(key, None):
            app.stop()


def stop_live_except(root: Path, tag: str) -> None:
    """Stop every app except the one of this project started at `tag`: the developer moved to another project or
    phase, and a forgotten server would keep its port."""
    for key, app in list(_LIVE.items()):
        if key != str(root.resolve()) or app.tag != tag:
            stop_live(app.root)


atexit.register(stop_live)


def start_live(root: Path, tag: str = "", script: str = "deploy/run.sh", wait: float = 15.0) -> LiveApp:
    """Start the app with its run script in the background and wait until it answers on its port, has ended (a
    command-line app), or `wait` seconds have passed. Its output goes to a temporary file, never to a pipe that
    could fill up and stop the app."""
    root = root.resolve()
    stop_live(root)
    if not (root / script).exists():
        raise FileNotFoundError(f"{script} does not exist")
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}     # so that a printed URL shows up at once
    var, port = port_setting(root, script)
    note = ""
    if port and port_open(port):
        if var:
            env[var] = str(new := free_port())
            note = f"Port {port} was taken by another program, so the app got port {new} ({var}={new})."
            port = new
        else:
            note = f"Port {port} is taken by another program; the app may fail to start."
    fd, log = tempfile.mkstemp(prefix="aise-app-", suffix=".log")
    with os.fdopen(fd, "w") as out:
        proc = subprocess.Popen(["bash", str(root / script)], cwd=root, env=env, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
    app = _LIVE[str(root)] = LiveApp(root=root, proc=proc, log=Path(log), port=port, tag=tag, note=note)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and app.running and not app.url():
        time.sleep(0.2)
    return app
