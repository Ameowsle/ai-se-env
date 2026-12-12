"""Requirement tests for the CLI layer (REQ-7, REQ-13, REQ-20) and the command sequences."""

import io
import json

from app.chore_cli import ChoreCli
from app.chore_service import ChoreService
from app.state_store import JsonStateStore
from app.timeutil import current_iso_week


def run_raw(argv):
    """Run the CLI with exactly the given arguments (used for --file handling tests)."""
    out, err = io.StringIO(), io.StringIO()
    cli = ChoreCli(ChoreService(JsonStateStore()), stdout=out, stderr=err)
    code = cli.run(list(argv))
    return code, out.getvalue(), err.getvalue()


def run_cli(path, argv):
    """Run the CLI against ``path`` without ever touching the working directory."""
    return run_raw(list(argv) + ["--file", str(path)])


# --------------------------------------------------------------------- REQ-13
def test_req_13_file_flag_selects_an_alternative_data_file(tmp_path, monkeypatch):
    """REQ-13: --file points the CLI at a JSON file other than ./chores.json."""
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "data" / "my.json"

    code, out, err = run_raw(["housemate", "add", "Alice", "--file", str(target)])

    assert code == 0
    assert err == ""
    assert json.loads(target.read_text())["housemates"][0]["name"] == "Alice"
    assert not (tmp_path / "chores.json").exists()


def test_req_13_file_flag_equals_form(tmp_path):
    """REQ-13: --file=PATH is accepted as well."""
    target = tmp_path / "custom.json"

    code, _out, err = run_raw(["chore", "add", "Kitchen", "--file=%s" % target])

    assert code == 0
    assert err == ""
    assert json.loads(target.read_text())["chores"] == [{"name": "Kitchen"}]


def test_req_13_default_path_is_chores_json_in_the_working_directory(tmp_path, monkeypatch):
    """REQ-13: without --file the default ./chores.json is used."""
    monkeypatch.chdir(tmp_path)
    out, err = io.StringIO(), io.StringIO()
    cli = ChoreCli(ChoreService(JsonStateStore("chores.json")), stdout=out, stderr=err)

    assert cli.run(["chore", "add", "Kitchen"]) == 0
    assert (tmp_path / "chores.json").exists()


# --------------------------------------------------------------------- REQ-20
def test_req_20_unknown_command_prints_error_and_exits_non_zero(tmp_path):
    """REQ-20: an unknown command writes to stderr, exits non-zero and touches no file."""
    path = tmp_path / "chores.json"

    code, out, err = run_cli(path, ["vacuum", "now"])

    assert code != 0
    assert err.startswith("error:")
    assert out == ""
    assert not path.exists()


def test_req_20_no_command_is_an_error(tmp_path):
    """REQ-20: running without a command is an invalid command."""
    code, out, err = run_cli(tmp_path / "chores.json", [])

    assert code != 0
    assert "error:" in err
    assert out == ""


def test_req_20_unknown_housemate_leaves_the_file_untouched(tmp_path):
    """REQ-20: an unknown housemate is an error and the JSON file stays byte-identical."""
    path = tmp_path / "chores.json"
    assert run_cli(path, ["housemate", "add", "Alice"])[0] == 0
    before = path.read_bytes()

    code, _out, err = run_cli(path, ["housemate", "remove", "Bob"])

    assert code != 0
    assert "error:" in err
    assert path.read_bytes() == before


def test_req_20_removing_a_removed_housemate_fails(tmp_path):
    """REQ-20: a command needing an active housemate rejects a removed one."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["housemate", "remove", "Alice"])
    before = path.read_bytes()

    code, _out, err = run_cli(path, ["housemate", "remove", "Alice"])

    assert code != 0
    assert "error:" in err
    assert path.read_bytes() == before


def test_req_20_malformed_iso_week_fails_without_change(tmp_path):
    """REQ-20: malformed input (bad ISO week) is an error and changes nothing."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["assign"])
    before = path.read_bytes()

    code, _out, err = run_cli(path, ["done", "Alice", "Kitchen", "not-a-week"])

    assert code != 0
    assert "error:" in err
    assert path.read_bytes() == before


def test_req_20_file_flag_without_a_path_fails(tmp_path):
    """REQ-20: --file without a value is malformed input."""
    code, out, err = run_raw(["assign", "--file"])

    assert code != 0
    assert "error:" in err
    assert out == ""


def test_req_20_extra_arguments_are_rejected(tmp_path):
    """REQ-20: an unknown extra argument makes the command invalid."""
    code, _out, err = run_cli(tmp_path / "chores.json", ["assign", "now"])

    assert code != 0
    assert "error:" in err


def test_req_20_assign_without_active_housemate_leaves_the_file_untouched(tmp_path):
    """REQ-20/REQ-25: assigning with no active housemate fails without modifying the file."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["housemate", "remove", "Alice"])
    before = path.read_bytes()

    code, _out, err = run_cli(path, ["assign"])

    assert code != 0
    assert "error:" in err
    assert path.read_bytes() == before


def test_req_20_success_exits_zero_and_writes_to_stdout(tmp_path):
    """REQ-20: a valid command exits 0, prints to stdout and nothing to stderr."""
    path = tmp_path / "chores.json"

    code, out, err = run_cli(path, ["housemate", "add", "Alice"])

    assert code == 0
    assert err == ""
    assert "Alice" in out


# ------------------------------------------------------------------ sequences
def test_seq_add_housemate_creates_the_file_and_prints_a_confirmation(tmp_path):
    """seq_add_housemate: path configured, file created, confirmation table printed."""
    target = tmp_path / "data" / "my.json"

    code, out, err = run_raw(["housemate", "add", "Alice", "--file", str(target)])

    assert code == 0
    assert err == ""
    assert json.loads(target.read_text())["housemates"][0]["name"] == "Alice"
    assert "Alice" in out
    assert "status" in out


def test_seq_add_chore_duplicate_reports_an_error(tmp_path):
    """seq_add_chore: the duplicate branch prints an error and keeps the file."""
    target = tmp_path / "my.json"
    assert run_raw(["chore", "add", "Kitchen", "--file", str(target)])[0] == 0
    before = target.read_bytes()

    code, out, err = run_raw(["chore", "add", "kitchen", "--file", str(target)])

    assert code != 0
    assert "error:" in err
    assert out == ""
    assert target.read_bytes() == before


def test_seq_remove_housemate_keeps_the_record(tmp_path):
    """seq_remove_housemate: the confirmation is printed and the record stays soft deleted."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])

    code, out, err = run_cli(path, ["housemate", "remove", "Alice"])

    assert code == 0
    assert err == ""
    assert "removed" in out
    stored = json.loads(path.read_text())["housemates"]
    assert len(stored) == 1
    assert stored[0]["removed_at"]


def test_seq_assign_chores_prints_the_week_table(tmp_path):
    """seq_assign_chores / REQ-7: the assignment is printed as a plain text table."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["chore", "add", "Bins"])

    code, out, err = run_cli(path, ["assign"])

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert len(lines) == 4  # header, separator, two chores
    assert [cell.strip() for cell in lines[0].split(" | ")] == ["iso_week", "chore", "housemate"]
    assert lines[2].split(" | ")[1].strip() == "Bins"
    assert lines[3].split(" | ")[1].strip() == "Kitchen"
    assert all(current_iso_week() in line for line in lines[2:])
    assert all("Alice" in line for line in lines[2:])


def test_seq_assign_reassign_flag_is_accepted(tmp_path):
    """seq_assign_chores: the --reassign flag is parsed and applied."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["assign"])

    code, out, err = run_cli(path, ["assign", "--reassign"])

    assert code == 0
    assert err == ""
    assert "Kitchen" in out
    assignments = json.loads(path.read_text())["assignments"]
    assert len(assignments) == 1
    assert assignments[0]["iso_week"] == current_iso_week()


def test_seq_mark_done_unknown_assignment_reports_an_error(tmp_path):
    """seq_mark_done: the error branch is taken and the file is not modified."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    before = path.read_bytes()

    code, out, err = run_cli(path, ["done", "Alice", "Kitchen", current_iso_week()])

    assert code != 0
    assert "error:" in err
    assert out == ""
    assert path.read_bytes() == before


def test_seq_show_hall_of_shame_prints_the_table(tmp_path):
    """seq_show_hall_of_shame: the table lists the skipper with the skip count."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["assign"])
    run_cli(path, ["skip", "Alice", "Kitchen", current_iso_week()])

    code, out, err = run_cli(path, ["hall-of-shame"])

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert "housemate" in lines[0]
    assert "Alice" in lines[2]
    assert "1" in lines[2].split(" | ")[1]


def test_seq_show_history_prints_every_assignment(tmp_path):
    """seq_show_history: header plus one row per recorded assignment."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["chore", "add", "Bins"])
    run_cli(path, ["assign"])

    code, out, err = run_cli(path, ["history"])

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert len(lines) == 4
    assert "iso_week" in lines[0]
    assert "status" in lines[0]
    assert "Kitchen" in out and "Bins" in out


def test_seq_show_fairness_prints_the_counts(tmp_path):
    """seq_show_fairness: header plus one row per chore/housemate pair."""
    path = tmp_path / "chores.json"
    run_cli(path, ["housemate", "add", "Alice"])
    run_cli(path, ["chore", "add", "Kitchen"])
    run_cli(path, ["assign"])

    code, out, err = run_cli(path, ["fairness"])

    assert code == 0
    assert err == ""
    lines = [line for line in out.splitlines() if line.strip()]
    assert len(lines) == 3
    assert [cell.strip() for cell in lines[0].split(" | ")] == ["chore", "housemate", "assignments"]
    assert lines[2].split(" | ")[2].strip() == "1"
