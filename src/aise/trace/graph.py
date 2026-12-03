"""Traceability graph: links requirements, design elements, code files and tests.

Node IDs follow the conventions in CLAUDE.md:
REQ-n, UC-n, CLS-Name, file paths like src/todo.py, test names like test_req_1_add_item.
"""
from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

NodeKind = Literal["requirement", "use_case", "class", "diagram", "file", "test", "ticket"]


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
    def neighbors(self, id: str) -> set[str]:
        out = {l.target for l in self.links if l.source == id}
        inc = {l.source for l in self.links if l.target == id}
        return out | inc

    def trace(self, id: str) -> set[str]:
        """Everything transitively connected to `id`, in both directions."""
        seen, queue = {id}, deque([id])
        while queue:
            for n in self.neighbors(queue.popleft()):
                if n not in seen:
                    seen.add(n)
                    queue.append(n)
        seen.discard(id)
        return seen

    def of_kind(self, kind: NodeKind) -> list[Node]:
        return [n for n in self.nodes.values() if n.kind == kind]

    def uncovered(self, req_kind: NodeKind, target_kind: NodeKind) -> list[str]:
        """IDs of `req_kind` nodes that reach no node of `target_kind`, e.g. requirements without tests."""
        return [
            n.id for n in self.of_kind(req_kind)
            if not any(self.nodes.get(t) and self.nodes[t].kind == target_kind for t in self.trace(n.id))
        ]

    # persistence ------------------------------------------------------------
    def save(self, path: Path) -> None:
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "TraceGraph":
        return cls.model_validate_json(path.read_text(encoding="utf-8")) if path.exists() else cls()
