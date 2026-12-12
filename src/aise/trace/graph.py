"""Traceability graph: links requirements, design elements, code files and tests.

Node IDs follow the conventions in CLAUDE.md:
REQ-n, UC-n, CLS-Name, file paths like src/todo.py, test names like test_req_1_add_item.
"""
from __future__ import annotations

import re
from collections import deque
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

NodeKind = Literal["requirement", "use_case", "class", "diagram", "file", "test", "ticket"]
KINDS = ["ticket", "requirement", "use_case", "class", "diagram", "file", "test"]     # left to right in a trace
# Dark tints that keep the kinds apart on the dark UI (D51)
COLORS = {"ticket": "#40222a", "requirement": "#3d3417", "use_case": "#183a26", "class": "#1a2f4a",
          "diagram": "#2a2d35", "file": "#2e2346", "test": "#143a37"}


def _natural(node_id: str) -> tuple:
    """REQ-2 before REQ-10."""
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"(\d+)", node_id))


class Node(BaseModel):
    id: str
    kind: NodeKind
    label: str = ""


class Link(BaseModel):
    source: str
    target: str
    relation: str  # e.g. realized_by, implemented_in, verified_by, changes


class TraceGraph(BaseModel):
    nodes: dict[str, Node] = Field(default_factory=dict)
    links: list[Link] = Field(default_factory=list)

    # building ---------------------------------------------------------------
    def add(self, id: str, kind: NodeKind, label: str = "") -> Node:
        node = Node(id=id, kind=kind, label=label)
        self.nodes[id] = node
        return node

    def link(self, source: str, target: str, relation: str) -> None:
        if not any(l.source == source and l.target == target and l.relation == relation for l in self.links):
            self.links.append(Link(source=source, target=target, relation=relation))

    def remove(self, id: str) -> None:
        self.nodes.pop(id, None)
        self.links = [l for l in self.links if l.source != id and l.target != id]

    def remove_kind(self, kind: NodeKind) -> None:
        """Drop all nodes of a kind (and their links), e.g. before regenerating the design."""
        ids = {i for i, n in self.nodes.items() if n.kind == kind}
        self.nodes = {i: n for i, n in self.nodes.items() if i not in ids}
        self.links = [l for l in self.links if l.source not in ids and l.target not in ids]

    # queries ----------------------------------------------------------------
    def _reach(self, id: str, forward: bool) -> set[str]:
        seen: set[str] = set()
        queue = deque([id])
        while queue:
            current = queue.popleft()
            for link in self.links:
                if forward and link.source == current:
                    nxt = link.target
                elif not forward and link.target == current:
                    nxt = link.source
                else:
                    continue
                if nxt != id and nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return seen

    def downstream(self, id: str) -> set[str]:
        """Everything this node leads to: requirement → class → file, requirement → test."""
        return self._reach(id, forward=True)

    def upstream(self, id: str) -> set[str]:
        """Everything this node comes from: file → class → requirement."""
        return self._reach(id, forward=False)

    def trace(self, id: str) -> set[str]:
        """Downstream and upstream of a node. Siblings are not included: two requirements that
        appear in the same diagram or file are not related to each other."""
        return self.downstream(id) | self.upstream(id)

    def impact(self, id: str) -> set[str]:
        """What a change to this node may touch (for maintenance): its trace, plus everything below the
        requirements it comes from. A source file leads to the tests of its requirements this way."""
        reqs = {i for i in self.upstream(id) | {id} if i in self.nodes and self.nodes[i].kind == "requirement"}
        out = self.trace(id) | reqs
        for req in reqs:
            out |= self.downstream(req)
        out.discard(id)
        return out

    def of_kind(self, kind: NodeKind) -> list[Node]:
        return [n for n in self.nodes.values() if n.kind == kind]

    def uncovered(self, kind: NodeKind, *target_kinds: NodeKind) -> list[str]:
        """IDs of `kind` nodes that lead to no node of the target kinds, e.g. requirements without tests."""
        return [
            n.id for n in self.of_kind(kind)
            if not any(t in self.nodes and self.nodes[t].kind in target_kinds for t in self.downstream(n.id))
        ]

    def matrix(self) -> list[dict]:
        """Traceability matrix: one row per requirement with the design elements, files and tests below it."""
        rows = []
        for req in self.of_kind("requirement"):
            down = self.downstream(req.id)

            def of(*kinds: str) -> list[str]:
                return sorted(i for i in down if i in self.nodes and self.nodes[i].kind in kinds)
            rows.append({"id": req.id, "text": req.label, "design": of("use_case", "class"),
                         "files": of("file"), "tests": of("test")})
        return sorted(rows, key=lambda r: _natural(r["id"]))

    def to_mermaid(self, center: str, ids: set[str]) -> str:
        """Mermaid flowchart of a node and the nodes linked to it, coloured by kind (for the Trace view)."""
        keep = sorted((ids | {center}) & self.nodes.keys(), key=lambda i: (KINDS.index(self.nodes[i].kind), _natural(i)))
        names = {i: f"n{k}" for k, i in enumerate(keep)}
        lines = ["flowchart LR"]
        for i in keep:
            label = i.split("::")[-1].replace('"', "#quot;")
            lines.append(f'    {names[i]}["{label}"]:::k_{self.nodes[i].kind}')    # `class` is a Mermaid keyword
        lines += [f"    {names[l.source]} -->|{l.relation}| {names[l.target]}"
                  for l in self.links if l.source in names and l.target in names]
        lines += [f"    classDef k_{kind} fill:{color},stroke:#6b7280" for kind, color in COLORS.items()]
        lines.append(f"    style {names[center]} stroke:#E8834A,stroke-width:3px")
        return "\n".join(lines)

    # persistence ------------------------------------------------------------
    def save(self, path: Path) -> None:
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "TraceGraph":
        return cls.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else cls()
