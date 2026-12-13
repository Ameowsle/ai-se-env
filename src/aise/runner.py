"""Demo runner: takes a showcase through the phases with a script of developer steps, without the UI.

    PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --fresh
    AISE_MOCK=1 PYTHONPATH=src python -m aise.runner demo/1-putzplan.txt --fresh    # replay, no LLM

Each line of a script is one thing the developer would do in the UI: type a message (`say ...`) or press a
button (`approve`, `review`, `run-tests`, ...). The runner calls the same Orchestrator methods as the UI, so a
run with the real model also records every answer for mock mode. Every step, its reply, its duration and its
LLM calls go to showcases/<name>/run-log.md, which is the raw evidence for C1, C2, C6 and C7.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import sys
import time
from pathlib import Path

from .config import get_settings
from .orchestrator import NOT_APPROVED, PHASES, QUICK, Orchestrator

ERROR = re.compile(r"^⚠️ \w+(Error|Exceeded|Exception)\b")
STOP = (NOT_APPROVED,)        # a refused approval: the rest of the script would build on nothing


def parse_script(text: str) -> list[tuple[str, str]]:
    """(command, argument) per line; empty lines and lines starting with # are comments."""
    steps = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            command, _, arg = line.partition(" ")
            steps.append((command, arg.strip()))
    return steps


def pick_bug(o: Orchestrator) -> int:
    """A typical bug for the demo: a flipped comparison in the program logic, not in main.py."""
    candidates = o.bug_candidates()
    for i, m in enumerate(candidates):
        if not m.path.endswith("main.py") and m.old in ("<", ">", "<=", ">=", "==", "!="):
            return i
    return 0


def hand_edit(o: Orchestrator, method: str, cls: str = "") -> str:
    """A developer adds a public method by hand, outside the environment (the 'code change' of C2).
    Without a class name the first class of the code that is also in the class diagram is used."""
    drift = o._drift()
    for f in o.ws.files("src", "*.py"):
        text = o.ws.read(f)
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef) or (cls and node.name != cls):
                continue
            if not cls and (node.name in drift.only_in_code or node.name.startswith("_")):
                continue
            indent = " " * node.body[0].col_offset
            lines = text.splitlines(keepends=True)
            if lines and not lines[node.end_lineno - 1].endswith("\n"):
                lines[node.end_lineno - 1] += "\n"
            added = (f"\n{indent}def {method}(self):\n"
                     f'{indent}    """Added by hand, outside the environment."""\n'
                     f"{indent}    return None\n")
            lines.insert(node.end_lineno, added)
            o.edit_file(f, "".join(lines))
            return f"✏️ Added `{node.name}.{method}()` by hand in `{f}`."
    return f"No class {cls or ''} found for the hand edit."


def run_step(o: Orchestrator, command: str, arg: str) -> str:
    phase = o.state.phase
    match command:
        case "say":
            return o.send(arg)
        case "go":
            if phase not in QUICK:
                return f"No one-click action in {phase}."
            return o.send(QUICK[phase][1])
        case "approve":
            return o.approve()
        case "goto":
            o.goto(next(p for p in PHASES if p.startswith(arg)))
            return f"Now: {o.state.phase}."
        case "review":
            return o.review_design()
        case "accept":
            return o.accept_finding(int(arg or 1))
        case "dismiss":
            o.dismiss_finding(int(arg or 1))
            return "Finding dismissed."
        case "check":
            return o.run_design_check()
        case "run-tests":
            return o.run_tests()
        case "analyse":
            return o.analyse_failures()
        case "fix":
            return o.apply_fix()
        case "inject-bug":
            return o.inject_bug(int(arg) if arg else pick_bug(o))
        case "undo-bug":
            return o.undo_bug()
        case "mutation":
            return o.mutation_check(int(arg or 10))
        case "deploy-check":
            problems = o.deployment_problems()
            return "✅ Deployment check passed." if not problems else "⚠️ " + "\n".join(problems)
        case "smoke":
            return o.smoke_test()
        case "docker":
            return o.build_image()
        case "drift":
            return o.check_drift()
        case "hand-edit":
            method, _, cls = arg.partition(" ")
            return hand_edit(o, method, cls.strip())
        case "sync-design":
            return o.sync_design_from_code()
        case "sync-code":
            return o.sync_code_from_design()
        case "apply":
            return o.apply_ticket()
        case "apply-step":
            return o.apply_ticket_step()
        case "discard":
            o.discard_ticket()
            return "Ticket discarded."
    raise ValueError(f"Unknown step '{command}'")


def llm_calls(o: Orchestrator) -> int:
    return len([line for line in o.ws.read("llm_calls.jsonl").splitlines() if line.strip()])


def run(script: Path, fresh: bool = False, start: int = 1, keep_going: bool = False, out=print) -> int:
    """Run the steps of `script` from step `start`; returns the number of the first failed step, or 0."""
    if fresh and start > 1:
        raise ValueError("--fresh starts from scratch; it cannot be combined with --from")
    settings = get_settings()
    name = script.stem
    folder = settings.showcases_dir / name
    if fresh and folder.exists():                # kept, not deleted: an earlier run may be the only copy
        backup = settings.cache_dir.parent / "old-showcases" / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}"
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(backup))
        out(f"Moved the old {name} to {backup}")
        if (backup / ".gitkeep").exists():           # the placeholder is tracked by git: it stays
            folder.mkdir(parents=True)
            (folder / ".gitkeep").touch()
    o = Orchestrator(name, settings)
    steps = parse_script(script.read_text(encoding="utf-8"))
    log_path = o.ws.root / "run-log.md"
    mode = "mock replay" if settings.mock else f"model {settings.model}"
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n# Run of {script.name}, {time.strftime('%Y-%m-%d %H:%M')}, {mode}, steps {start}-{len(steps)}\n")
    failed = 0
    began = time.monotonic()
    for n, (command, arg) in enumerate(steps, 1):
        if n < start:
            continue
        phase, calls, t0 = o.state.phase, llm_calls(o), time.monotonic()
        reply = run_step(o, command, arg)
        seconds, used = time.monotonic() - t0, llm_calls(o) - calls
        title = f"## Step {n} · {phase} · `{command}{' ' + arg[:60] if arg else ''}` · {seconds:.1f} s · {used} LLM call(s)"
        typed = f"**Developer:** {arg}\n\n" if command == "say" else ""     # the whole message, as evidence
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n{title}\n\n{typed}{reply}\n")
        out(f"[{n}/{len(steps)}] {phase} · {command} · {seconds:.1f}s · {used} call(s)")
        if ERROR.match(reply) or reply.startswith(STOP):
            out(reply)
            failed = failed or n
            if not keep_going:
                out(f"Stopped at step {n}. Continue later with --from {n}.")
                break
    stats = o.stats()
    with log_path.open("a", encoding="utf-8") as log:
        log.write(f"\n## Summary after {time.monotonic() - began:.0f} s\n\n| | |\n|---|---|\n"
                  + "".join(f"| {k} | {v} |\n" for k, v in stats.items()))
    o.ws.write("stats.json", json.dumps(stats, indent=2) + "\n")
    out(json.dumps(stats))
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("script", type=Path, help="demo script, e.g. demo/1-putzplan.txt")
    parser.add_argument("--fresh", action="store_true", help="start from scratch (the old folder goes to .cache/old-showcases)")
    parser.add_argument("--from", dest="start", type=int, default=1, help="start at this step (resume a run)")
    parser.add_argument("--keep-going", action="store_true", help="do not stop at an error")
    args = parser.parse_args(argv)
    return 1 if run(args.script, args.fresh, args.start, args.keep_going) else 0


if __name__ == "__main__":
    sys.exit(main())
