"""The Docker check (D43) with a stand-in for the docker command: no Docker needed, nothing is started."""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from aise.config import get_settings
from aise.orchestrator import Orchestrator, Phase
from aise.tools import docker_check as dc
from aise.tools.docker_check import DockerResult

COMPOSE = {"name": "x", "services": {
    "web": {"build": {"context": "", "dockerfile": "deploy/Dockerfile"}, "image": "shop:latest", "container_name": "shop",
            "restart": "always", "ports": [{"mode": "ingress", "target": 8000, "published": "8000", "protocol": "tcp"}]},
    "db": {"image": "postgres:18", "ports": [{"target": 5432, "published": "5432"}]}},
    "volumes": {"data": {"name": "shop-data"}, "shared": {"name": "theirs", "external": True}}}


class FakeDocker:
    """Answers the docker calls of one check and remembers them."""

    def __init__(self, containers=(), fail=(), config=None):
        self.containers, self.fail, self.config = list(containers), fail, config
        self.calls: list[str] = []
        self.stack: dict = {}

    def __call__(self, *args, stdin=None, timeout=60):
        step = next((s for s in ("version", "info", "config", "build", "up", "ps", "logs", "down") if s in args), "?")
        self.calls.append(step)
        if stdin:
            self.stack = json.loads(stdin)
        out = {"ps": "\n".join(json.dumps(c) for c in self.containers), "logs": "web-1 | hello",
               "config": json.dumps(self.config)}.get(step, "")
        failed = step in self.fail
        return subprocess.CompletedProcess(args, int(failed), "" if failed else out, f"{step} broke" if failed else "")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "deploy").mkdir()
    (tmp_path / "deploy/Dockerfile").write_text("FROM python:3.12-slim\nEXPOSE 8000\nCMD [\"python3\", \"x.py\"]\n")
    return tmp_path


@pytest.fixture
def use(monkeypatch):
    def install(fake):
        monkeypatch.setattr(dc.shutil, "which", lambda _: "/usr/bin/docker")
        monkeypatch.setattr(dc, "_docker", fake)
        return fake
    return install


@pytest.fixture
def web():
    """A real HTTP server in place of the container's published port: 200 on /health, 404 on /, 500 on /broken."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response({"/health": 200, "/broken": 500}.get(self.path, 404))
            self.end_headers()

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_port
    server.shutdown()
    server.server_close()


def container(service="app", state="running", code=0, port=0, target=8000):
    pubs = [{"URL": "127.0.0.1", "TargetPort": target, "PublishedPort": port, "Protocol": "tcp"}] if port else []
    return {"Service": service, "State": state, "ExitCode": code, "Publishers": pubs}


def test_a_web_app_passes_when_it_answers_and_is_removed_afterwards(root, use, web):
    docker = use(FakeDocker([container(port=web)]))
    r = dc.docker_check(root, "2-WG Kasse")
    assert r.ok and "`app` answered GET / on container port 8000 with HTTP 404" in r.summary
    assert r.output == "web-1 | hello"
    assert docker.calls == ["version", "info", "down", "build", "up", "ps", "logs", "down"]
    assert docker.stack["services"]["app"]["ports"] == [{"target": 8000, "host_ip": "127.0.0.1"}]   # a free host port


def test_the_health_check_of_the_dockerfile_decides_what_is_asked(root, use, web):
    dockerfile = root / "deploy/Dockerfile"
    start = dockerfile.read_text()
    use(FakeDocker([container(port=web)]))
    dockerfile.write_text(start + "HEALTHCHECK CMD curl -f http://localhost:8000/health\n")
    assert "GET /health on container port 8000 with HTTP 200" in dc.docker_check(root, "x").summary
    dockerfile.write_text(start + "HEALTHCHECK CMD curl -f http://localhost:8000/broken\n")
    r = dc.docker_check(root, "x", timeout=0)
    assert not r.ok and "did not answer on container port 8000" in r.summary and "HTTP 500" in r.summary


def test_an_open_port_without_an_http_answer_fails(root, use):
    with __import__("socket").socket() as silent:            # like Docker's port of an app that does not listen
        silent.bind(("127.0.0.1", 0))
        port = silent.getsockname()[1]
        docker = use(FakeDocker([container(port=port)]))
        r = dc.docker_check(root, "x", timeout=0)
    assert not r.ok and "did not answer" in r.summary and docker.calls[-1] == "down"


def test_a_command_line_app_passes_with_exit_code_0_only(root, use):
    (root / "deploy/Dockerfile").write_text("FROM python:3.12-slim\nCMD [\"python3\", \"x.py\"]\n")
    use(FakeDocker([container(state="exited")]))
    r = dc.docker_check(root, "1-putzplan")
    assert r.ok and "exited with code 0" in r.summary
    use(FakeDocker([container(state="exited", code=2)]))
    r = dc.docker_check(root, "1-putzplan")
    assert not r.ok and "stopped with exit code 2" in r.summary and r.output


def test_a_server_that_ends_at_once_fails_even_with_exit_code_0(root, use):
    use(FakeDocker([container(state="exited")]))
    r = dc.docker_check(root, "x")
    assert not r.ok and "ended before it answered" in r.summary


@pytest.mark.parametrize("step, summary", [("build", "the image could not be built"), ("up", "the stack did not start")])
def test_a_failed_step_is_reported_with_its_output_and_cleaned_up(root, use, step, summary):
    docker = use(FakeDocker(fail=(step,)))
    r = dc.docker_check(root, "x")
    assert not r.ok and r.available and summary in r.summary and f"{step} broke" in r.output
    assert docker.calls[-1] == "down" and "ps" not in docker.calls


def test_a_failed_clean_up_tells_the_developer_what_to_run(root, use, web):
    use(FakeDocker([container(port=web)], fail=("down",)))
    r = dc.docker_check(root, "x")
    assert r.ok and "docker compose -p aise-check-x down --volumes" in r.summary


def test_the_compose_stack_is_isolated_from_the_developers_own_containers(root, use, web):
    (root / "deploy/docker-compose.yml").write_text("services: {}\n")
    docker = use(FakeDocker([container("web", port=web), container("db", port=1, target=5432)], config=COMPOSE))
    r = dc.docker_check(root, "x")
    assert r.ok and "`web` answered" in r.summary and "db" not in r.summary       # a database does not speak HTTP
    web_service, volumes = docker.stack["services"]["web"], docker.stack["volumes"]
    assert not {"container_name", "restart", "image"} & web_service.keys()
    assert docker.stack["services"]["db"]["image"] == "postgres:18"
    assert all("published" not in p for s in docker.stack["services"].values() for p in s["ports"])
    assert volumes == {"data": {}, "shared": {"name": "theirs", "external": True}}

    use(FakeDocker(fail=("config",)))
    r = dc.docker_check(root, "x")
    assert not r.ok and "cannot read the compose file" in r.summary and "config broke" in r.output


def test_without_docker_the_check_says_why_and_is_not_a_failed_deployment(root, use, monkeypatch, tmp_path):
    docker = use(FakeDocker(fail=("info",)))
    r = dc.docker_check(root, "x")
    assert not r.ok and not r.available and "start Docker Desktop" in r.summary and "build" not in docker.calls
    monkeypatch.setattr(dc.shutil, "which", lambda _: None)
    r = dc.docker_check(root, "x")
    assert not r.available and "not installed" in r.summary
    r = dc.docker_check(tmp_path / "empty", "x")
    assert not r.ok and r.available and "no Dockerfile" in r.summary


def test_the_orchestrator_checks_a_copy_and_keeps_the_result(tmp_path, monkeypatch):
    monkeypatch.setenv("AISE_SHOWCASES_DIR", str(tmp_path))
    o = Orchestrator("demo", get_settings())
    o.goto(Phase.DEPLOY)
    o.ws.write("deploy/Dockerfile", "FROM python:3.12\n")
    seen = []

    def check(root, name):
        seen.append((root, (root / "deploy/Dockerfile").exists(), name))
        return DockerResult(ok=True, summary="fine", output="log")
    monkeypatch.setattr(dc, "docker_check", check)
    assert o.check_docker().startswith("✅ Docker check: fine.")
    assert seen[0][0] != o.ws.root and seen[0][1:] == (True, "demo")
    assert Orchestrator("demo", get_settings()).state.docker["summary"] == "fine"


def test_the_docker_command_gets_no_api_key_and_the_stack_no_host_access(root, monkeypatch):
    """D44 for Docker: Compose fills `${OPENROUTER_API_KEY}` and a bare `- OPENROUTER_API_KEY` from its own
    environment, so a compose file the model wrote could hand our key to the container."""
    seen = {}
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-secret")
    monkeypatch.setattr(dc.subprocess, "run", lambda *a, **kw: seen.update(kw) or subprocess.CompletedProcess(a, 0, "", ""))
    dc._docker("compose", "version")
    assert "OPENROUTER_API_KEY" not in seen["env"] and "PATH" in seen["env"]

    stack = {"services": {"web": {
        "network_mode": "host", "pid": "host", "privileged": True, "cap_add": ["SYS_ADMIN"],
        "volumes": [{"type": "bind", "source": "/etc", "target": "/host-etc"},
                    {"type": "bind", "source": str(root / "deploy/data"), "target": "/data"},
                    {"type": "volume", "source": "data", "target": "/db"}]}}}
    web = dc.isolated(stack, root)["services"]["web"]
    assert not {"network_mode", "pid", "privileged", "cap_add"} & set(web)
    assert [v["target"] for v in web["volumes"]] == ["/data", "/db"]
