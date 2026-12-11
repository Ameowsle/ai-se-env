"""End-to-end CLI tests for requirements and main command flows."""

import json
import socket

from app.cli import FlatShareCLI
from app.models import Assignment, Chore, Housemate, SkipRecord
from app.state import FlatShareState
from app.store import StateStore
from app.week_label import WeekLabel


def run_cli(capsys, argv):
    code = FlatShareCLI().run(argv)
    out, err = capsys.readouterr()
    return code, out, err


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_state(path, state):
    StateStore().save(path, state)


def assignment_rows(data, week_label):
    return sorted(
        (item["housemate_name"], item["chore_name"])
        for item in data["assignments"]
        if item["week_label"] == week_label
    )


def test_req_1_cli_is_plain_text_and_needs_no_gui(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code, out, err = run_cli(capsys, ["help"])
    assert code == 0
    assert "usage: flatshare" in out
    assert err == ""

    code, out, err = run_cli(capsys, ["add-housemate", "Alice"])
    assert code == 0
    assert "Housemate added: Alice" in out
    assert err == ""
    assert (tmp_path / "flatshare.json").exists()


def test_req_2_add_housemate_cli(tmp_path, capsys):
    path = tmp_path / "data.json"

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-housemate", "  Alice  "]
    )
    assert code == 0
    assert "Alice" in out
    assert read_json(path)["housemates"] == [{"name": "Alice", "active": True}]

    before = path.read_text(encoding="utf-8")
    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-housemate", "alice"]
    )
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-housemate", "   "]
    )
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_3_remove_housemate_cli_preserves_history_and_excludes_future_weeks(
    tmp_path, capsys
):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-housemate", "Bob")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0

    assert run("remove-housemate", "Alice")[0] == 0

    data = read_json(path)
    alice = next(h for h in data["housemates"] if h["name"] == "Alice")
    assert alice["active"] is False
    assert assignment_rows(data, "2024-W01") == [("Alice", "Dishes")]
    assert any(s["housemate_name"] == "Alice" for s in data["skips"])

    assert run("generate", "2024-W02")[0] == 0
    data = read_json(path)
    assert assignment_rows(data, "2024-W02") == [("Bob", "Dishes")]


def test_req_4_add_chore_cli(tmp_path, capsys):
    path = tmp_path / "data.json"

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-chore", "  Dishes "]
    )
    assert code == 0
    assert "Dishes" in out
    assert read_json(path)["chores"] == [{"name": "Dishes", "active": True}]

    before = path.read_text(encoding="utf-8")
    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-chore", "dishes"]
    )
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "add-chore", "   "]
    )
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_5_remove_chore_cli_preserves_history_and_excludes_future_weeks(
    tmp_path, capsys
):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("add-chore", "Trash")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0

    assert run("remove-chore", "Dishes")[0] == 0

    data = read_json(path)
    dishes = next(c for c in data["chores"] if c["name"] == "Dishes")
    assert dishes["active"] is False
    assert {chore for _, chore in assignment_rows(data, "2024-W01")} == {
        "Dishes",
        "Trash",
    }
    assert len(data["skips"]) == 1

    assert run("generate", "2024-W02")[0] == 0
    data = read_json(path)
    assert assignment_rows(data, "2024-W02") == [("Alice", "Trash")]


def test_req_6_reactivating_housemate_via_add_preserves_history(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0
    assert run("remove-housemate", "Alice")[0] == 0
    assert run("add-housemate", "alice")[0] == 0

    data = read_json(path)
    assert len(data["housemates"]) == 1
    assert data["housemates"][0] == {"name": "Alice", "active": True}
    assert len(data["assignments"]) == 1
    assert len(data["skips"]) == 1


def test_req_6_reactivating_chore_via_add_preserves_history(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0
    assert run("remove-chore", "Dishes")[0] == 0
    assert run("add-chore", "dishes")[0] == 0

    data = read_json(path)
    assert len(data["chores"]) == 1
    assert data["chores"][0] == {"name": "Dishes", "active": True}
    assert len(data["assignments"]) == 1
    assert len(data["skips"]) == 1


def test_req_8_cli_creates_data_file_on_startup_when_missing(tmp_path, capsys):
    path = tmp_path / "new.json"
    assert not path.exists()

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code == 0
    assert path.exists()
    assert read_json(path) == {
        "active_set_version": 0,
        "housemates": [],
        "chores": [],
        "assignments": [],
        "skips": [],
        "swaps": [],
    }


def test_req_15_generate_explicit_and_current_iso_week(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)

    assert run_cli(capsys, ["add-housemate", "Alice"])[0] == 0
    assert run_cli(capsys, ["add-chore", "Dishes"])[0] == 0

    code, out, err = run_cli(capsys, ["generate", "2024-W01"])
    assert code == 0
    assert "Housemate" in out and "Chore" in out
    data = read_json(tmp_path / "flatshare.json")
    assert any(a["week_label"] == "2024-W01" for a in data["assignments"])

    code, out, err = run_cli(capsys, ["generate"])
    assert code == 0
    current = WeekLabel.current().as_string()
    data = read_json(tmp_path / "flatshare.json")
    assert any(a["week_label"] == current for a in data["assignments"])


def test_req_17_existing_week_is_returned_unchanged(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0

    code1, out1, err1 = run("generate", "2024-W01")
    assert code1 == 0
    before = path.read_text(encoding="utf-8")

    code2, out2, err2 = run("generate", "2024-W01")
    assert code2 == 0
    assert out2 == out1
    assert path.read_text(encoding="utf-8") == before


def test_req_18_active_set_change_does_not_change_existing_week(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-housemate", "Bob")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0

    before = assignment_rows(read_json(path), "2024-W01")
    assert before == [("Alice", "Dishes")]

    assert run("add-housemate", "Carol")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert assignment_rows(read_json(path), "2024-W01") == before

    assert run("generate", "2024-W02")[0] == 0
    data = read_json(path)
    assert assignment_rows(data, "2024-W01") == before
    assert assignment_rows(data, "2024-W02") != []


def test_req_19_skip_cli_explicit_and_default_current_week(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0

    assert run("generate", "1999-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "1999-W01")[0] == 0
    data = read_json(path)
    assert data["skips"] == [
        {"week_label": "1999-W01", "housemate_name": "Alice", "chore_name": "Dishes"}
    ]

    assert run("generate")[0] == 0
    current = WeekLabel.current().as_string()
    assert run("skip", "Alice", "Dishes")[0] == 0
    data = read_json(path)
    assert any(
        skip["week_label"] == current
        and skip["housemate_name"] == "Alice"
        and skip["chore_name"] == "Dishes"
        for skip in data["skips"]
    )


def test_req_20_skip_without_matching_assignment_is_rejected(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-housemate", "Bob")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0

    before = path.read_text(encoding="utf-8")

    code, out, err = run("skip", "Bob", "Dishes", "2024-W01")
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before

    code, out, err = run("skip", "Alice", "Dishes", "2024-W02")
    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_21_duplicate_skip_is_rejected(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0

    before = path.read_text(encoding="utf-8")
    code, out, err = run("skip", "Alice", "Dishes", "2024-W01")

    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before
    assert len(read_json(path)["skips"]) == 1


def test_req_22_multiple_chore_skips_for_same_housemate_and_week(tmp_path, capsys):
    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("add-chore", "Trash")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Dishes", "2024-W01")[0] == 0
    assert run("skip", "Alice", "Trash", "2024-W01")[0] == 0

    skips = read_json(path)["skips"]
    assert len(skips) == 2
    assert {skip["chore_name"] for skip in skips} == {"Dishes", "Trash"}


def test_req_23_hall_of_shame_cli_plain_text_sorted_table(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(
        skips=[
            SkipRecord("2024-W01", "Alice", "Dishes"),
            SkipRecord("2024-W02", "Alice", "Trash"),
            SkipRecord("2024-W01", "Bob", "Dishes"),
            SkipRecord("2024-W01", "Carol", "Dishes"),
        ]
    )
    write_state(path, state)

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code == 0
    lines = [line for line in out.splitlines() if line.strip()]
    assert lines[0].split() == ["Housemate", "Skips"]
    assert lines[1].startswith("---------")
    assert lines[2].split() == ["Alice", "2"]
    assert lines[3].split() == ["Bob", "1"]
    assert lines[4].split() == ["Carol", "1"]


def test_req_24_hall_of_shame_includes_inactive_housemates(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(
        housemates=[Housemate("Alice", active=False)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
    )
    write_state(path, state)

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code == 0
    assert "Alice" in out
    assert "1" in out


def test_req_25_hall_of_shame_is_display_only_and_does_not_save(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(
        assignments=[Assignment("2024-W01", "Alice", "Dishes", 0)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
    )
    write_state(path, state)
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code == 0
    assert path.read_text(encoding="utf-8") == before


def test_req_27_assignments_table_is_sorted_with_required_columns(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(
        assignments=[
            Assignment("2024-W01", "Bob", "Dishes", 0),
            Assignment("2024-W01", "Alice", "Trash", 0),
            Assignment("2024-W01", "Alice", "Dishes", 0),
        ]
    )
    write_state(path, state)

    code, out, err = run_cli(capsys, ["--data-file", str(path), "generate", "2024-W01"])

    assert code == 0
    lines = [line for line in out.splitlines() if line.strip()]
    assert lines[0].split() == ["Housemate", "Chore"]
    assert lines[1].startswith("---------")
    assert [line.split() for line in lines[2:]] == [
        ["Alice", "Dishes"],
        ["Alice", "Trash"],
        ["Bob", "Dishes"],
    ]


def test_req_28_default_data_file_is_flatshare_json_in_cwd(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)

    code, out, err = run_cli(capsys, ["add-housemate", "Alice"])

    assert code == 0
    assert (tmp_path / "flatshare.json").exists()


def test_req_28_alternate_data_file_path_is_used(tmp_path, capsys):
    path = tmp_path / "custom.json"

    code, out, err = run_cli(capsys, ["--data-file", str(path), "add-housemate", "Bob"])

    assert code == 0
    assert path.exists()
    assert not (tmp_path / "flatshare.json").exists()


def test_req_30_cli_reports_invalid_json_and_does_not_overwrite(tmp_path, capsys):
    path = tmp_path / "data.json"
    path.write_text("{bad json", encoding="utf-8")

    code, out, err = run_cli(capsys, ["--data-file", str(path), "hall-of-shame"])

    assert code != 0
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == "{bad json"


def test_req_30_cli_reports_unreadable_data_file(tmp_path, capsys):
    directory = tmp_path / "data_dir"
    directory.mkdir()

    code, out, err = run_cli(capsys, ["--data-file", str(directory), "hall-of-shame"])

    assert code != 0
    assert "Error:" in err
    assert directory.is_dir()


def test_req_31_unknown_entity_exits_nonzero_and_preserves_state(tmp_path, capsys):
    path = tmp_path / "data.json"
    write_state(path, FlatShareState(housemates=[Housemate("Alice")]))
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(capsys, ["--data-file", str(path), "remove-housemate", "Bob"])

    assert code == 1
    assert err.startswith("Error:")
    assert path.read_text(encoding="utf-8") == before


def test_req_31_invalid_week_exits_nonzero_and_preserves_state(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(housemates=[Housemate("Alice")], chores=[Chore("Dishes")])
    write_state(path, state)
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(capsys, ["--data-file", str(path), "generate", "2024-W54"])

    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_31_duplicate_active_name_exits_nonzero_and_preserves_state(tmp_path, capsys):
    path = tmp_path / "data.json"
    write_state(path, FlatShareState(housemates=[Housemate("Alice")]))
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(capsys, ["--data-file", str(path), "add-housemate", "alice"])

    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_31_missing_assignment_exits_nonzero_and_preserves_state(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(housemates=[Housemate("Alice")], chores=[Chore("Dishes")])
    write_state(path, state)
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "skip", "Alice", "Dishes", "2024-W01"]
    )

    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_31_duplicate_skip_exits_nonzero_and_preserves_state(tmp_path, capsys):
    path = tmp_path / "data.json"
    state = FlatShareState(
        housemates=[Housemate("Alice")],
        chores=[Chore("Dishes")],
        assignments=[Assignment("2024-W01", "Alice", "Dishes", 0)],
        skips=[SkipRecord("2024-W01", "Alice", "Dishes")],
    )
    write_state(path, state)
    before = path.read_text(encoding="utf-8")

    code, out, err = run_cli(
        capsys, ["--data-file", str(path), "skip", "Alice", "Dishes", "2024-W01"]
    )

    assert code == 1
    assert "Error:" in err
    assert path.read_text(encoding="utf-8") == before


def test_req_32_no_network_connections(tmp_path, capsys, monkeypatch):
    def fail_socket(*args, **kwargs):
        raise AssertionError("network connection attempted")

    monkeypatch.setattr(socket, "socket", fail_socket)
    monkeypatch.setattr(socket, "create_connection", fail_socket)

    path = tmp_path / "data.json"

    def run(*parts):
        return run_cli(capsys, ["--data-file", str(path), *parts])

    assert run("add-housemate", "Alice")[0] == 0
    assert run("add-chore", "Dishes")[0] == 0
    assert run("generate", "2024-W01")[0] == 0
    assert run("hall-of-shame")[0] == 0
