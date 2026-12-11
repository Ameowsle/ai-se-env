"""Smoke tests for the main sequence diagrams."""

import json

from app.cli import FlatShareCLI
from app.models import SkipRecord
from app.state import FlatShareState
from app.store import StateStore


def run_cli(capsys, argv):
    code = FlatShareCLI().run(argv)
    out, err = capsys.readouterr()
    return code, out, err


def test_seq_start_application_creates_or_loads_data_file(tmp_path, capsys):
    path = tmp_path / "flatshare.json"

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])
    assert code == 0
    assert path.exists()

    code, out, err = run_cli(capsys, ["--data-file", str(path), "add-housemate", "Alice"])
    assert code == 0
    assert json.loads(path.read_text(encoding="utf-8"))["housemates"][0]["name"] == "Alice"


def test_seq_add_housemate_reactivates_existing(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("remove-housemate", "Alice")[0] == 0
    assert run("add-housemate", "alice")[0] == 0

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["housemates"] == [{"name": "Alice", "active": True}]


def test_seq_add_chore_reactivates_existing(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-chore", "Dishes")[0] == 0
    assert run("remove-chore", "Dishes")[0] == 0
    assert run("add-chore", "dishes")[0] == 0

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["chores"] == [{"name": "Dishes", "active": True}]


def test_seq_remove_housemate_deactivates_and_keeps_history(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0
    assert run("remove-housemate", "Alice")[0] == 0

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["housemates"] == [{"name": "Alice", "active": False}]
    assert len(data["assignments"]) == 1
    assert len(data["skips"]) == 1


def test_seq_remove_chore_deactivates_and_keeps_history(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0
    assert run("remove-chore", "Dishes")[0] == 0

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["chores"] == [{"name": "Dishes", "active": False}]
    assert len(data["assignments"]) == 1
    assert len(data["skips"]) == 1


def test_seq_generate_assignments_flow(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0

    code, out, err = run("generate", "2024-W01")
    assert code == 0
    assert "Housemate" in out and "Chore" in out

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["assignments"][0]["week_label"] == "2024-W01"

    before = path.read_text(encoding="utf-8")
    assert run("generate", "2024-W01")[0] == 0
    assert path.read_text(encoding="utf-8") == before


def test_seq_record_skip_flow(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["skips"] == [
        {"week_label": "2024-W01", "housemate_name": "Alice", "chore_name": "Dishes"}
    ]

    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 1


def test_seq_show_hall_of_shame_flow(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(skips=[SkipRecord("2024-W01", "Alice", "Dishes")])
    StateStore().save(path, state)

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code == 0
    assert "Housemate" in out
    assert "Skips" in out
    assert "Alice" in out
