"""Tier 2: card release --free and the card's memory in status, by commands named in card.conf."""
import json
import shlex

from conftest import START, STUBS, card_main, read_state, write_state

from servertools import card


def conf(folder, *lines):
    (folder / "card.conf").write_text("OWNER=ana\nGRACE=5s\n" + "".join(f"{line}\n" for line in lines),
                                      encoding="utf-8")


def test_reads_free_and_memory_as_commands_split_as_a_shell_would():
    assert card.parse_conf("OWNER=ana\nFREE=curl -d '{\"a\": 1}' x\nMEMORY=nvidia-smi -q\n") == {
        "OWNER": "ana", "SHORT": 1800, "GRACE": 60, "FREE": ["curl", "-d", '{"a": 1}', "x"],
        "MEMORY": ["nvidia-smi", "-q"]}


def test_refuses_a_command_it_cannot_split(clock, folder, capsys):
    conf(folder, "FREE=curl 'unclosed")
    assert card_main(clock, "--dir", str(folder), "status") == 120
    assert capsys.readouterr().err == (
        "card: card.conf line 3: FREE: \"curl 'unclosed\" cannot be split into words: No closing "
        "quotation\n")


def test_release_free_ends_the_reservation_then_runs_free(clock, folder, record, capsys):
    conf(folder, f"FREE={shlex.quote(str(STUBS / 'record-args'))} unload \"all models\"")
    write_state(folder, reservation={"who": "film", "until": START + 600})
    assert card_main(clock, "--dir", str(folder), "release", "--free") == 0
    assert read_state(folder)["reservation"] is None
    assert record.read_bytes() == b"unload\0all models\0"
    assert capsys.readouterr().out == (
        "card: the reservation for film is ended.\ncard: the card is emptied (FREE ran).\n")


def test_release_free_prints_what_free_says(clock, folder, capsys):
    conf(folder, "FREE=echo unloaded 3 models")
    assert card_main(clock, "--dir", str(folder), "release", "--free") == 0
    assert capsys.readouterr().out.splitlines() == [
        "card: the card is not reserved.", "card: free: unloaded 3 models",
        "card: the card is emptied (FREE ran)."]


def test_release_free_without_a_free_command_is_refused_before_anything(clock, folder, capsys):
    write_state(folder, reservation={"who": "film", "until": START + 600})
    assert card_main(clock, "--dir", str(folder), "release", "--free") == 120
    assert capsys.readouterr().err == (
        "card: card.conf has no FREE: add a line FREE=THE COMMAND THAT EMPTIES THE CARD\n")
    assert read_state(folder)["reservation"] is not None


def test_a_free_command_that_fails_is_exit_126(clock, folder, capsys):
    conf(folder, "FREE=sh -c 'exit 7'")
    assert card_main(clock, "--dir", str(folder), "release", "--free") == 126
    assert capsys.readouterr().err == "card: the FREE command failed (exit 7).\n"


def test_a_free_command_that_cannot_start_is_exit_126(clock, folder, capsys, tmp_path):
    conf(folder, f"FREE={tmp_path / 'nothing'}")
    assert card_main(clock, "--dir", str(folder), "release", "--free") == 126
    assert capsys.readouterr().err.startswith("card: the FREE command could not start (")


def test_release_who_refuses_to_end_another_names_reservation(clock, folder, capsys):
    write_state(folder, reservation={"who": "film", "until": START + 600})
    assert card_main(clock, "--dir", str(folder), "release", "--who", "voices") == 121
    assert capsys.readouterr().err == (
        "card: the card is reserved for film, not voices: nothing released.\n")
    assert read_state(folder)["reservation"] is not None
    assert card_main(clock, "--dir", str(folder), "release", "--who", "film") == 0


def test_status_shows_the_memory_in_use(clock, folder, capsys):
    conf(folder, "MEMORY=echo 73001 MiB, 97887 MiB")
    card_main(clock, "--dir", str(folder), "status")
    assert capsys.readouterr().out.splitlines()[0] == "Memory in use: 73001 MiB, 97887 MiB"
    card_main(clock, "--dir", str(folder), "status", "--json")
    assert json.loads(capsys.readouterr().out)["memory"] == "73001 MiB, 97887 MiB"


def test_status_says_when_the_memory_cannot_be_read(clock, folder, capsys):
    conf(folder, "MEMORY=sh -c 'exit 9'")
    card_main(clock, "--dir", str(folder), "status")
    assert capsys.readouterr().out.splitlines()[0] == "Memory in use: cannot be read (exit 9)."


def test_a_dry_run_release_free_says_what_it_would_run(clock, folder, capsys):
    conf(folder, "FREE=curl -X POST 'http://127.0.0.1:8188/free'")
    assert card_main(clock, "--dir", str(folder), "release", "--free", "--dry-run") == 0
    assert capsys.readouterr().out.splitlines() == [
        "card: the card is not reserved.",
        "card: would empty the card: curl -X POST http://127.0.0.1:8188/free"]


def test_status_says_when_the_memory_command_cannot_start_or_says_nothing(clock, folder, capsys,
                                                                         tmp_path):
    conf(folder, f"MEMORY={tmp_path / 'nothing'}")
    card_main(clock, "--dir", str(folder), "status")
    assert capsys.readouterr().out.splitlines()[0] == (
        "Memory in use: cannot be read (it could not start).")
    conf(folder, "MEMORY=true")
    card_main(clock, "--dir", str(folder), "status")
    assert capsys.readouterr().out.splitlines()[0] == "Memory in use: cannot be read (it said nothing)."
