"""Offline tests for the deterministic design check."""
from aise.tools.design_check import check_design, check_sequence, lint_mermaid, parse_sequence, shorten
from aise.tools.drift import classes_from_mermaid

USE_CASES = 'flowchart LR\n    U((Flatmate)) --> UC1(["UC-1: Assign chores"])\n'
CLASSES = """classDiagram
    class ChoreRoulette {
        +assign(week) Assignment
    }
    class Flatmate {
        +str name
    }
"""
SEQUENCE = """sequenceDiagram
    actor User
    participant R as ChoreRoulette
    User->>R: assign(week)
    R-->>User: Assignment
"""
COMPONENTS = 'flowchart TB\n    CLI["Command line (argparse)"] --> Core[Chore logic]\n    Core --> DB[(chores.json)]\n'
DIAGRAMS = [("use_cases", "use_case", USE_CASES), ("classes", "class", CLASSES),
            ("seq_assign", "sequence", SEQUENCE), ("components", "component", COMPONENTS)]
ELEMENTS = [
    {"id": "UC-1", "kind": "use_case", "name": "Assign chores", "realizes": ["REQ-1"]},
    {"id": "CLS-ChoreRoulette", "kind": "class", "name": "ChoreRoulette", "realizes": ["REQ-1"]},
    {"id": "CLS-Flatmate", "kind": "class", "name": "Flatmate", "realizes": ["REQ-2"]},
]
CLASS_MAP = classes_from_mermaid(CLASSES)


def test_consistent_design_has_no_problems():
    assert check_design(DIAGRAMS, ELEMENTS, ["REQ-1", "REQ-2"]) == []


# ---------------------------------------------------------------- Mermaid structure
def test_lint_rejects_fences_and_wrong_header():
    problems = lint_mermaid("class", "```mermaid\nflowchart LR\n    A --> B\n```")
    assert any("fences" in p for p in problems)
    assert any("must start with classDiagram" in p for p in problems)
    assert lint_mermaid("sequence", "   ") == ["is empty"]


def test_lint_finds_unbalanced_brackets_and_open_blocks():
    assert "unbalanced {}" in lint_mermaid("class", "classDiagram\n    class A {\n        +run()\n")
    seq = "sequenceDiagram\n    A->>B: go()\n    alt ok\n    B-->>A: done\n"
    assert any("'end'" in p for p in lint_mermaid("sequence", seq))


def test_lint_flowchart_labels_with_parentheses_need_quotes():
    bad = lint_mermaid("component", "flowchart LR\n    A[Save (JSON)] --> B\n")
    assert any("double quotes" in p for p in bad)
    # quoted text, database shape and rounded shapes are fine
    assert lint_mermaid("component", COMPONENTS) == []
    assert lint_mermaid("use_case", USE_CASES) == []


def test_lint_does_not_count_async_arrows_as_brackets():
    assert lint_mermaid("sequence", "sequenceDiagram\n    A-)B: notify()\n    B--)A: later\n") == []


# ---------------------------------------------------------------- sequence vs. class diagram
def test_parse_sequence_reads_actors_aliases_and_calls():
    actors, labels, calls = parse_sequence(SEQUENCE)
    assert actors == {"User"}
    assert labels == {"User": "User", "R": "ChoreRoulette"}
    assert calls == [("User", "R", "assign")]        # the dashed reply is not a call


def test_sequence_call_must_exist_in_class_diagram():
    seq = SEQUENCE.replace("assign(week)", "shuffle(week)")
    assert check_sequence("seq_assign", seq, CLASS_MAP) == [
        "seq_assign: ChoreRoulette.shuffle() is called but is not a method in the class diagram"]


def test_sequence_participant_must_be_class_or_actor():
    seq = "sequenceDiagram\n    actor User\n    participant Storage\n    User->>Storage: save(data)\n"
    assert check_sequence("seq_save", seq, CLASS_MAP) == [
        "seq_save: participant 'Storage' is neither a class of the class diagram nor declared as actor"]


def test_sequence_constructor_call_is_allowed():
    seq = "sequenceDiagram\n    participant ChoreRoulette\n    participant Flatmate\n    ChoreRoulette->>Flatmate: Flatmate(name)\n"
    assert check_sequence("seq_new", seq, CLASS_MAP) == []


# ---------------------------------------------------------------- coverage
def test_missing_diagram_kinds_are_reported():
    problems = check_design([("classes", "class", CLASSES)], ELEMENTS, ["REQ-1", "REQ-2"])
    assert "there is no use case diagram" in problems
    assert "there is no sequence or activity diagram" in problems
    assert "there is no component or deployment diagram" in problems


def test_requirement_coverage_and_unknown_ids():
    elements = [{**ELEMENTS[0], "realizes": ["REQ-1", "REQ-9"]}, ELEMENTS[1], {**ELEMENTS[2], "realizes": []}]
    problems = check_design(DIAGRAMS, elements, ["REQ-1", "REQ-2"])
    assert "UC-1 realizes unknown requirement REQ-9" in problems
    assert "REQ-2 is not realized by any design element" in problems


def test_classes_and_elements_must_match():
    ghost = {"id": "CLS-Ghost", "kind": "class", "name": "Ghost", "realizes": ["REQ-2"]}
    problems = check_design(DIAGRAMS, ELEMENTS[:2] + [ghost], ["REQ-1", "REQ-2"])
    assert "CLS-Ghost: class 'Ghost' is not in the class diagram" in problems
    assert "class 'Flatmate' has no CLS element, so it is not linked to a requirement" in problems


def test_attribute_inside_class_block_is_not_a_class():
    classes = classes_from_mermaid("classDiagram\n    class Task {\n        created: now()\n        +done()\n    }\n")
    assert classes == {"Task": {"done"}}                    # neither a class `created` nor a method `now`


def test_inherited_methods_can_be_called():
    classes = CLASSES + "    class WeeklyRoulette\n    ChoreRoulette <|-- WeeklyRoulette\n"
    seq = "sequenceDiagram\n    actor User\n    participant WeeklyRoulette\n    User->>WeeklyRoulette: assign(week)\n"
    elements = ELEMENTS + [{"id": "CLS-WeeklyRoulette", "kind": "class", "name": "WeeklyRoulette", "realizes": ["REQ-1"]}]

    def check(sequence):
        return check_design([DIAGRAMS[0], ("classes", "class", classes), ("seq_assign", "sequence", sequence),
                             DIAGRAMS[3]], elements, ["REQ-1", "REQ-2"])

    assert check(seq) == []                                 # assign() comes from the parent ChoreRoulette
    assert check(seq.replace("assign(week)", "shuffle()")) == [
        "seq_assign: WeeklyRoulette.shuffle() is called but is not a method in the class diagram"]


def test_class_body_on_one_line_does_not_swallow_the_next_class():
    classes = classes_from_mermaid("classDiagram\n    class A { }\n    class B {\n        +run()\n    }\n")
    assert classes == {"A": set(), "B": {"run"}}


def test_brackets_in_notes_messages_and_comments_are_not_counted():
    seq = ("sequenceDiagram\n    actor U\n    participant A\n    %% TODO (later\n    U->>A: run()\n"
           "    Note over A: option 1) or 2)\n")
    assert lint_mermaid("sequence", seq) == []
    assert lint_mermaid("class", "classDiagram\n    %% open question (see D16\n    class A\n") == []
    # the structure itself is still checked
    assert "unbalanced ()" in lint_mermaid("sequence", "sequenceDiagram\n    rect rgb(0, 255, 0\n    A->>B: go()\n    end\n")


def test_semicolon_in_sequence_text_is_reported():
    # Each verdict below was compared with the real Mermaid 11.4.1 parser.
    def lint(line):
        return lint_mermaid("sequence", f"sequenceDiagram\n    participant A\n    participant B\n    A->>B: go()\n{line}\n")

    for broken in ("    Note over A,B: first; second", "    B-->>A: ok; done", "    A->>B: run(); then wait"):
        assert any("';' ends a statement" in p for p in lint(broken)), broken
    for fine in ("    Note over A,B: first, second", "    A->>B: go();", "    B-->>A: first#59; second",
                 "    %% first; second"):
        assert lint(fine) == [], fine
    # only sequence diagrams: Mermaid accepts the same text in a flowchart label
    assert lint_mermaid("component", "flowchart LR\n    A[x; y] --> B\n") == []


def test_long_problem_lists_are_shortened_with_a_count():
    problems = check_design([], [], [f"REQ-{n}" for n in range(1, 31)])
    assert len(problems) == 34                              # 4 missing diagram kinds, 30 uncovered requirements
    short = shorten(problems)
    assert len(short) == 21 and short[-1] == "and 14 more (not listed)"
    assert shorten(problems[:5]) == problems[:5]
