"""Docker check of the deployment for P6 (D43, no LLM): build the images, start the stack, ask the app over HTTP
whether it answers, then remove everything again.

The check runs an isolated copy of the stack: its own Compose project, free host ports and no fixed names, so it
cannot collide with a running app and cannot touch the developer's own containers, images or volumes."""
from __future__ import annotations

import http.client
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from .deploy_check import COMPOSE_FILES, PORT_HINTS, RunResult, port_setting
from .testing import clean_env

EXPOSE = PORT_HINTS[-1]
# The path of a health check that the stack defines itself, e.g. http://127.0.0.1:8000/api/topics
HEALTH_PATH = re.compile(r"https?://[^/\s'\"]+(/[\w./-]+)")
DOWN = ("down", "--volumes", "--rmi", "local", "--remove-orphans", "--timeout", "5")


class DockerResult(RunResult):
    available: bool = True        # False: Docker is missing or not running, which says nothing about the deployment


def _docker(*args: str, stdin: str | None = None, timeout: int = 60) -> subprocess.CompletedProcess:
    """Every call of the docker command goes through here (the tests replace this function). Without our API key in
    the environment: Compose fills `${OPENROUTER_API_KEY}` and a bare `- OPENROUTER_API_KEY` from it (D44)."""
    try:
        return subprocess.run(["docker", *args], input=stdin, capture_output=True, text=True, errors="replace",
                              timeout=timeout, env=clean_env())
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 124, "", f"no answer within {timeout} s")


def docker_problem() -> str:
    """Why Docker cannot be used on this machine, or "" if it can."""
    if not shutil.which("docker"):
        return "Docker is not installed on this machine, so the check did not run; \"Start the app\" works without it"
    if _docker("compose", "version").returncode:
        return "the Docker Compose plugin is missing, so the check did not run"
    if _docker("info", timeout=20).returncode:
        return "Docker is installed but not running; start Docker Desktop and try again"
    return ""


HOST_ACCESS = ("privileged", "cap_add", "devices", "security_opt")


def isolated(stack: dict, root: Path | None = None) -> dict:
    """The stack without anything it could share with another one on this machine: fixed names, image tags and host
    ports (Docker picks free ones). Without a restart policy, so that a crash is seen as a crash. Without access to
    the host: no host network, PID or IPC namespace, no privileges, and no bind mount outside `root`, the copy of
    the project."""
    for service in stack["services"].values():
        for key in ("container_name", "restart") + (("image",) if service.get("build") else ()) + HOST_ACCESS:
            service.pop(key, None)
        for key in ("network_mode", "pid", "ipc"):
            if str(service.get(key, "")).startswith("host"):
                service.pop(key)
        if root is not None:
            inside = (str(root), str(root.resolve()))
            service["volumes"] = [v for v in service.get("volumes") or [] if not isinstance(v, dict)
                                  or v.get("type") != "bind" or str(v.get("source", "")).startswith(inside)]
        (service.get("deploy") or {}).pop("restart_policy", None)
        for port in service.get("ports") or []:
            port.pop("published", None)
            port["host_ip"] = "127.0.0.1"
    for kind in ("volumes", "networks"):
        for item in (stack.get(kind) or {}).values():
            if item and not item.get("external"):
                item.pop("name", None)
    return stack


def load_stack(root: Path, project: str) -> tuple[dict, str]:
    """The stack as Docker Compose reads it, or one service built from the Dockerfile if there is no compose file.
    The second value is the error if the compose file is not valid."""
    for name in COMPOSE_FILES:
        if (path := root / "deploy" / name).exists():
            r = _docker("compose", "-p", project, "-f", str(path), "config", "--format", "json")
            return (isolated(json.loads(r.stdout), root), "") if r.returncode == 0 else ({}, r.stderr.strip())
    dockerfile = (root / "deploy/Dockerfile").read_text(encoding="utf-8", errors="replace")
    m = EXPOSE.search(dockerfile)
    port = int(m[1]) if m else port_setting(root)[1]
    return isolated({"services": {"app": {"build": {"context": str(root), "dockerfile": "deploy/Dockerfile"},
                                          "ports": [{"target": port}] if port else []}}}, root), ""


def health_path(service: dict) -> str:
    """The path of the service's own health check (compose file or Dockerfile), else "/"."""
    text = " ".join(map(str, (service.get("healthcheck") or {}).get("test") or []))
    build = service.get("build") or {}
    dockerfile = Path(build.get("context", "")) / build.get("dockerfile", "Dockerfile")
    if dockerfile.is_file():
        text += dockerfile.read_text(encoding="utf-8", errors="replace").partition("HEALTHCHECK")[2]
    m = HEALTH_PATH.search(text)
    return m[1] if m else "/"


def http_status(port: int, path: str) -> int:
    """The HTTP status of the app, 0 without an answer. An open port is not enough: Docker opens the host port
    before the app in the container listens."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", path)
        return conn.getresponse().status
    except (OSError, http.client.HTTPException):
        return 0
    finally:
        conn.close()


def _containers(compose) -> dict[str, dict]:
    """State of every container of the stack by service name. Compose prints one JSON object per line, or a list."""
    out = compose("ps", "--all", "--format", "json").stdout.strip()
    rows = json.loads(out) if out.startswith("[") else [json.loads(line) for line in out.splitlines()]
    return {row["Service"]: row for row in rows}


def _wait(compose, stack: dict, timeout: float) -> tuple[bool, str]:
    """Ask the app until every port of every service built from the project answers. A stack without ports is a
    command-line app: it has to end with exit code 0 (or still run after `timeout` seconds, as in D23)."""
    expected = {(name, int(port["target"])) for name, service in stack["services"].items() if service.get("build")
                for port in service.get("ports") or []}
    paths = {name: health_path(service) for name, service in stack["services"].items()}
    answers: dict[tuple[str, int], str] = {}
    last = {}                                                # the last answer that was not good enough
    deadline = time.monotonic() + timeout
    while True:
        containers = _containers(compose)
        for name, c in containers.items():
            if c["State"] == "exited" and c["ExitCode"]:
                return False, f"the container of `{name}` stopped with exit code {c['ExitCode']}"
            if c["State"] == "exited" and any(service == name for service, _ in expected):
                return False, f"the container of `{name}` ended before it answered on its port"
            for pub in c.get("Publishers") or []:
                key = (name, pub["TargetPort"])
                if key in expected - answers.keys() and pub["PublishedPort"]:
                    path = paths[name] if sum(s == name for s, _ in expected) == 1 else "/"
                    status = http_status(pub["PublishedPort"], path)
                    # Without a health check, any answer of the app counts: an API may have nothing at "/".
                    if 0 < status < (500 if path == "/" else 400):
                        answers[key] = f"`{name}` answered GET {path} on container port {key[1]} with HTTP {status}"
                    elif status:
                        last[key] = f" (last answer to GET {path}: HTTP {status})"
        if expected and len(answers) == len(expected):
            return True, "; ".join(answers[k] for k in sorted(answers))
        if not expected and containers and all(c["State"] == "exited" for c in containers.values()):
            return True, "the container ran and exited with code 0 (a command-line app)"
        if time.monotonic() > deadline:
            if not expected and containers:
                return True, f"the container is still running after {timeout:.0f} s; it has no port to ask"
            missing = [f"`{n}` did not answer on container port {p} within {timeout:.0f} s{last.get((n, p), '')}"
                       for n, p in sorted(expected - answers.keys())]
            return False, "; ".join(missing) or "no container was started"
        time.sleep(0.5)


def docker_check(root: Path, name: str, timeout: float = 45) -> DockerResult:
    """Build, start, ask, collect the logs, remove. `root` should be a copy of the project, because a stack may
    mount and write to project folders."""
    if not any((root / "deploy" / f).exists() for f in ("Dockerfile", *COMPOSE_FILES)):
        return DockerResult(ok=False, summary="there is no Dockerfile or compose file in deploy/")
    if problem := docker_problem():
        return DockerResult(ok=False, available=False, summary=problem)
    project = "aise-check-" + re.sub(r"[^a-z0-9_-]", "-", name.lower())
    stack, error = load_stack(root, project)
    if error:
        return DockerResult(ok=False, summary="Docker Compose cannot read the compose file", output=error[-3000:])
    spec = json.dumps(stack)

    def compose(*args: str, timeout: int = 60) -> subprocess.CompletedProcess:
        return _docker("compose", "-p", project, "--project-directory", str(root / "deploy"), "-f", "-", *args,
                       stdin=spec, timeout=timeout)

    compose(*DOWN)                                           # leftovers of a check that was interrupted
    try:
        result = _build_start_ask(compose, stack, timeout)
    finally:
        removed = compose(*DOWN)
    if removed.returncode:
        result.summary += f"; cleaning up failed, run `docker compose -p {project} down --volumes`"
    return result


def _build_start_ask(compose, stack: dict, timeout: float) -> DockerResult:
    start = time.monotonic()
    build = compose("build", timeout=600)
    if build.returncode:
        return DockerResult(ok=False, summary="the image could not be built",
                            output=(build.stdout + build.stderr)[-3000:])
    built = time.monotonic() - start
    up = compose("up", "--detach", "--no-build", timeout=300)          # may have to pull a database image
    if up.returncode:
        ok, summary = False, "the stack did not start"
    else:
        ok, summary = _wait(compose, stack, timeout)
    logs = compose("logs", "--no-color", "--tail", "60").stdout
    return DockerResult(ok=ok, summary=f"image built in {built:.0f} s; {summary}",
                        output=((up.stderr if up.returncode else "") + logs)[-3000:])
