"""Deterministic design checks (no LLM): Mermaid structure, consistency between diagrams, requirement coverage.

The orchestrator runs these after every design change. Problems go back to the DesignAgent once;
whatever remains is shown to the developer as a warning. The developer decides whether to approve anyway.
"""
from __future__ import annotations

import re

from .drift import classes_from_mermaid

# First line each diagram kind must start with.
HEADERS = {
    "use_case": ("flowchart", "graph"),
    "class": ("classDiagram",),
    "sequence": ("sequenceDiagram",),
    "activity": ("flowchart", "graph", "stateDiagram"),
    "component": ("flowchart", "graph"),
    "deployment": ("flowchart", "graph"),
}
REQUIRED = (
    ("use case", {"use_case"}),
    ("class", {"class"}),
    ("sequence or activity", {"sequence", "activity"}),
    ("component or deployment", {"component", "deployment"}),
)
QUOTED = re.compile(r'"[^"\n]*"')
ASYNC_ARROW = re.compile(r"-{1,2}\)")                      # -) and --) are arrows, not brackets
BLOCK_OPEN = re.compile(r"^\s*(alt|opt|loop|par|critical|break|rect|box)\b")
BRACKET_LABEL = re.compile(r"\[([^\[\]\n]*)\]")
PARTICIPANT = re.compile(r"^\s*(participant|actor)\s+(\w+)(?:\s+as\s+(.+?))?\s*$")
MESSAGE = re.compile(r"^\s*(\w+)\s*(?:<<)?(-{1,2})(?:>>|>|x|\))\s*[+-]?\s*(\w+)\s*:\s*(.*)$")
CALL = re.compile(r"^(?:new\s+)?(\w+)\s*\(")
INHERITS = re.compile(r"^\s*(\w+)\s*(<\|--|<\|\.\.|--\|>|\.\.\|>)\s*(\w+)", re.M)   # Parent <|-- Child
ENTITY = re.compile(r"#\w+;")                               # #59; and #quot; are Mermaid character codes
SEMICOLON = re.compile(r";\s*\S")                           # a ';' with text after it
MAX_PROBLEMS = 20


def lint_mermaid(kind: str, source: str) -> list[str]:
    """Structural problems that make Mermaid fail to render. Not a full parser."""
    lines = [line for line in source.splitlines() if line.strip() and not line.strip().startswith("%%")]
    if not lines:
        return ["is empty"]
    problems = []
    if "```" in source:
        problems.append("contains ``` fences; return plain Mermaid")
    head = lines[0].strip()
    allowed = HEADERS.get(kind, ())
    if allowed and not head.startswith(allowed):
        problems.append(f"a {kind} diagram must start with {' or '.join(allowed)}, not '{head[:30]}'")

    # Brackets are counted in the structure only: comment lines are gone already, and in a sequence
    # diagram everything after the colon is free text of a message or a note.
    text = QUOTED.sub('""', "\n".join(lines))
    if head.startswith("sequenceDiagram"):
        text = "\n".join(line.split(":", 1)[0] for line in text.splitlines())
    plain = ASYNC_ARROW.sub("", text)
    for opener, closer in ("()", "[]", "{}"):
        if plain.count(opener) != plain.count(closer):
            problems.append(f"unbalanced {opener}{closer}")

    if head.startswith("sequenceDiagram"):
        opened = sum(1 for line in lines if BLOCK_OPEN.match(line))
        closed = sum(1 for line in lines if line.strip() == "end")
        if opened != closed:
            problems.append(f"{opened} blocks (alt, opt, loop, ...) but {closed} 'end'")
        # Found in the first run against the real model: a ';' ends the statement, so the rest of a
        # message, note or block label is read as a new statement and the diagram does not render.
        problems += [f"';' ends a statement in a sequence diagram; use a comma in '{line.strip()[:50]}'"
                     for line in lines if SEMICOLON.search(ENTITY.sub("", line))]

    if head.startswith(("flowchart", "graph")):
        for label in BRACKET_LABEL.findall(plain):
            inner = label[1:-1] if label.startswith("(") and label.endswith(")") else label  # [(database)]
            if "(" in inner or ")" in inner:
                problems.append(f"label [{label}] contains parentheses; put the text in double quotes")
    return problems


def parse_sequence(source: str) -> tuple[set[str], dict[str, str], list[tuple[str, str, str]]]:
    """Returns the ids declared as actor, every participant id with its label, and
    (source, target, method) for each solid-arrow message that looks like a call."""
    actors: set[str] = set()
    labels: dict[str, str] = {}
    calls: list[tuple[str, str, str]] = []
    for line in source.splitlines():
        if m := PARTICIPANT.match(line):
            role, pid, label = m.groups()
            labels[pid] = (label or pid).strip().strip('"')
            if role == "actor":
                actors.add(pid)
        elif m := MESSAGE.match(line):
            src, dashes, dst, text = m.groups()
            labels.setdefault(src, src)
            labels.setdefault(dst, dst)
            if dashes == "-" and (call := CALL.match(text.strip())):   # dashed arrows are replies
                calls.append((src, dst, call[1]))
    return actors, labels, calls


def with_inherited(classes: dict[str, set[str]], class_source: str) -> dict[str, set[str]]:
    """Methods each class can be called with: its own and those of its parents (`Parent <|-- Child`)."""
    parents: dict[str, set[str]] = {}
    for left, arrow, right in INHERITS.findall(class_source):
        child, parent = (right, left) if arrow.startswith("<|") else (left, right)
        parents.setdefault(child, set()).add(parent)

    def methods(name: str, seen: frozenset[str] = frozenset()) -> set[str]:
        found = set(classes.get(name, ()))
        for parent in parents.get(name, ()):
            if parent not in seen:                      # guards against a cycle in a broken diagram
                found |= methods(parent, seen | {name})
        return found

    return {name: methods(name) for name in classes}


def check_sequence(diagram_id: str, source: str, classes: dict[str, set[str]]) -> list[str]:
    """Every participant is an actor or a class; every call to a class is one of its methods."""
    actors, labels, calls = parse_sequence(source)

    def class_of(pid: str) -> str | None:
        return next((name for name in (pid, labels.get(pid, pid)) if name in classes), None)

    problems = [
        f"{diagram_id}: participant '{labels[p]}' is neither a class of the class diagram nor declared as actor"
        for p in labels if p not in actors and class_of(p) is None
    ]
    for _, dst, method in calls:
        target = class_of(dst)
        if target and method != target and method not in classes[target]:   # Target(...) is the constructor
            problems.append(f"{diagram_id}: {target}.{method}() is called but is not a method in the class diagram")
    return list(dict.fromkeys(problems))


def check_design(diagrams: list[tuple[str, str, str]], elements: list[dict], requirement_ids: list[str]) -> list[str]:
    """diagrams: (id, kind, Mermaid source). elements: dicts with id, kind, name, realizes."""
    problems: list[str] = []
    kinds = {kind for _, kind, _ in diagrams}
    problems += [f"there is no {label} diagram" for label, needed in REQUIRED if not kinds & needed]

    for did, kind, source in diagrams:
        problems += [f"{did}: {p}" for p in lint_mermaid(kind, source)]

    classes: dict[str, set[str]] = {}
    class_source = ""
    for _, kind, source in diagrams:
        if kind == "class":
            classes.update(classes_from_mermaid(source))
            class_source += source + "\n"
    callable_methods = with_inherited(classes, class_source)
    for did, kind, source in diagrams:
        if kind == "sequence":
            problems += check_sequence(did, source, callable_methods)

    class_elements = {e["name"] for e in elements if e["kind"] == "class"}
    for e in elements:
        if e["kind"] == "class" and e["name"] not in classes:
            problems.append(f"{e['id']}: class '{e['name']}' is not in the class diagram")
        problems += [f"{e['id']} realizes unknown requirement {r}" for r in e["realizes"] if r not in requirement_ids]
    problems += [f"class '{c}' has no CLS element, so it is not linked to a requirement"
                 for c in sorted(classes) if c not in class_elements]
    covered = {r for e in elements for r in e["realizes"]}
    problems += [f"{r} is not realized by any design element" for r in requirement_ids if r not in covered]
    return problems


def shorten(problems: list[str], limit: int = MAX_PROBLEMS) -> list[str]:
    """At most `limit` lines for the chat, the prompt and the UI, with a note on how many were left out."""
    if len(problems) <= limit:
        return problems
    return problems[:limit] + [f"and {len(problems) - limit} more (not listed)"]
