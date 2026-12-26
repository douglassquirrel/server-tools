"""Tier 1: card-try's part on the server (PLAN.md, "card-try"; Request 78): what a look says, which files a --keep fits, and what is gathered to be brought home. In this process, on invented folders."""
import json
import os

import pytest


def there():
    from servertools import cardtrythere
    return cardtrythere


def ask(capsys, what, **words):
    """The answer of one question, as card-try gets it."""
    there().main([json.dumps({"do": what, "marks": [], **words})])
    return json.loads(capsys.readouterr().out)


@pytest.fixture
def folder(tmp_path):
    files = tmp_path / "try" / "files"
    (files / "out" / "deep").mkdir(parents=True)
    (files / "trial.log").write_text("log\n", encoding="utf-8")
    (files / "out" / "a.png").write_text("a\n", encoding="utf-8")
    (files / "out" / "deep" / "b.png").write_text("bb\n", encoding="utf-8")
    (files / "code.py").write_text("code\n", encoding="utf-8")
    return tmp_path / "try"


@pytest.mark.parametrize("path, pattern, fits", [
    ("trial.log", "*.log", True), ("out/deep/x.log", "*.log", True), ("out/a.png", "out", True), ("out/deep/b.png", "out/", True), ("out/a.png", "out/*", True), ("output/a.png", "out", False),
    ("a.PNG", "*.png", False), ("trial.log", "trial", False), ("a[1].png", "a[1].png", True), ("a1.png", "a[1].png", True), ("é $x.txt", "é $x.*", True)])
def test_a_pattern_fits_a_file_at_any_depth_or_all_below_a_folder(path, pattern, fits):
    assert there().fits(path, pattern) is fits


def look(capsys, tmp_path, **more):
    (tmp_path / "work").mkdir(exist_ok=True)
    return ask(capsys, "look", **{"folder": str(tmp_path / "work" / "try"), "open": str(tmp_path / "open"), "card": None, "queue": None, **more})


def test_a_look_at_a_server_with_nothing_in_the_way(capsys, tmp_path):
    seen = look(capsys, tmp_path)
    assert {key: seen[key] for key in ("user", "folder", "project", "card")} == {"user": os.getuid(), "folder": False, "project": True, "card": None}


def test_a_look_sees_a_folder_left_and_a_project_that_is_not_there(capsys, tmp_path):
    seen = look(capsys, tmp_path, folder=str(tmp_path / "nobody" / "try"))
    assert (seen["folder"], seen["project"]) == (False, False)
    os.symlink("/nowhere", tmp_path / "left")
    assert look(capsys, tmp_path, folder=str(tmp_path / "left"))["folder"] is True


@pytest.mark.parametrize("what", ["look", "stop", "gather", "drive"])
def test_beside_a_private_drive_no_question_has_another_answer_and_card_is_not_asked(capsys, folder, tmp_path, what):
    """In a session card's folder is the drive's, with other jobs of the same numbers in it."""
    asked = tmp_path / "asked"
    (tmp_path / "opened").symlink_to("/nowhere")
    (tmp_path / "card").write_text(f'#!/bin/sh\necho asked >> "{asked}"\n', encoding="utf-8")
    (tmp_path / "card").chmod(0o755)
    words = {"folder": str(folder), "card": [str(tmp_path / "card")], "number": 7, "out": "home", "keep": ["*"], **OURS}
    assert ask(capsys, what, marks=[str(tmp_path / "open"), str(tmp_path / "opened")], **words) == {"drive": {"mark": str(tmp_path / "opened"), "why": None}}
    assert not asked.exists() and not (folder / "home").exists()


def test_a_mark_that_cannot_be_looked_at_is_never_told_as_not_there(capsys, tmp_path):
    closed = tmp_path / "closed"
    closed.mkdir(mode=0)
    try:
        seen = look(capsys, tmp_path, marks=[str(closed / "open")])
    finally:
        closed.chmod(0o755)
    assert seen == {"drive": {"mark": str(closed / "open"), "why": "Permission denied"}}


def test_a_look_brings_cards_status_or_how_it_failed(capsys, tmp_path):
    assert look(capsys, tmp_path, card=["echo", "é"])["card"] == {"exit": 0, "said": "é status --json\n", "error": ""}
    assert look(capsys, tmp_path, card=[str(tmp_path / "no card")])["card"]["exit"] == 127


def gather(capsys, folder, *keep, **more):
    return ask(capsys, "gather", **{"folder": str(folder), "out": "home", "keep": list(keep), "card": None, "number": None, **more})


def ended(folder, how="ended", code=0):
    (folder / "end.json").write_text(json.dumps({"how": how, "exit": code}), encoding="utf-8")


def brought(folder):
    return sorted(str(path.relative_to(folder / "home")) for path in (folder / "home").rglob("*") if path.is_file())


def test_what_fits_is_gathered_beside_the_output_and_the_rest_is_not(capsys, folder):
    ended(folder, code=3)
    (folder / "output.log").write_text("said\n", encoding="utf-8")
    assert gather(capsys, folder, "*.log", "out", "*.gif") == {"how": "ended", "exit": 3, "number": None, "files": 3, "links": [], "unseen": [], "nothing_fits": ["*.gif"]}
    assert brought(folder) == ["files/out/a.png", "files/out/deep/b.png", "files/trial.log", "output.log"]


def test_a_link_is_never_followed_nor_brought_and_is_named(capsys, folder, tmp_path):
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "secret.log").write_text("not ours\n", encoding="utf-8")
    os.symlink(tmp_path / "outside" / "secret.log", folder / "files" / "one.log")
    os.symlink(tmp_path / "outside", folder / "files" / "out" / "way")
    ended(folder)
    assert gather(capsys, folder, "*.log", "out")["links"] == ["one.log", "out/way"]
    assert brought(folder) == ["files/out/a.png", "files/out/deep/b.png", "files/trial.log"]


def test_a_folder_that_cannot_be_looked_into_is_named(capsys, folder):
    ended(folder)
    (folder / "files" / "out" / "deep").chmod(0)
    try:
        assert gather(capsys, folder, "out")["unseen"] == ["out/deep"]
    finally:
        (folder / "files" / "out" / "deep").chmod(0o755)


def test_gathering_twice_as_after_a_lost_connection_gives_the_same(capsys, folder):
    ended(folder)
    assert gather(capsys, folder, "out") == gather(capsys, folder, "out")


def test_without_a_job_an_end_not_written_is_going_on_or_gone(capsys, folder):
    (folder / "runner").write_text(f"{os.getpid()}\n", encoding="utf-8")
    assert gather(capsys, folder)["how"] == "goes on"
    (folder / "runner").write_text("999999\n", encoding="utf-8")
    assert gather(capsys, folder)["how"] == "gone"
    assert not (folder / "home").exists()


def card(tmp_path, status, output="card: job 7 starts\nsaid\n", stops=0):
    """A card that answers so; it notes what it is asked to stop."""
    (tmp_path / "status.json").write_text(json.dumps({"running": None, "waiting": [], "ended": [], **status}), encoding="utf-8")
    (tmp_path / "output").write_text(output, encoding="utf-8")
    program = tmp_path / "card"
    program.write_text(f'#!/bin/sh\ncase $1 in status) cat "{tmp_path}/status.json" ;; log) cat "{tmp_path}/output"; echo "of $2" >&2 ;; stop) echo "$*" > "{tmp_path}/stopped"; echo said; exit {stops} ;; esac\n', encoding="utf-8")
    program.chmod(0o755)
    return [str(program)]


JOB = {"id": 7, "who": "film", "name": "a try", "command": ["./t", "é"]}
OURS = {"who": "film", "name": "a try", "command": ["./t", "é"], "since": 1000}


def test_a_jobs_end_and_output_are_cards_own_record(capsys, folder, tmp_path):
    words = card(tmp_path, {"ended": [{**JOB, "id": 6, "how": "ended", "exit": 0}, {**JOB, "how": "stopped at limit", "exit": -15}]})
    seen = gather(capsys, folder, card=words, number=7, **OURS)
    assert (seen["how"], seen["exit"], seen["number"]) == ("stopped at limit", -15, 7)
    assert (folder / "home" / "output.log").read_text(encoding="utf-8") == "card: job 7 starts\nsaid\nof 7\n"


@pytest.mark.parametrize("where", [{"running": JOB}, {"running": {**JOB, "id": 5}, "running_beside": [JOB]}, {"waiting": [JOB]}])
def test_a_job_that_has_not_ended_goes_on_and_nothing_is_gathered(capsys, folder, tmp_path, where):
    assert gather(capsys, folder, card=card(tmp_path, where), number=7, **OURS)["how"] == "goes on"
    assert not (folder / "home").exists()


def stopped(capsys, folder, words, number=None):
    return ask(capsys, "stop", card=words, folder=str(folder), number=number, **OURS)


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_whose_number_was_lost_is_found_by_whose_and_what_it_is_and_stopped(capsys, folder, tmp_path):
    words = card(tmp_path, {"waiting": [{**JOB, "id": 9, "name": "another"}, {**JOB, "id": 8}], "ended": [{**JOB, "how": "ended", "exit": 0, "ended": 1001}]})
    assert stopped(capsys, folder, words) == {"number": 8, "why": None}
    assert (tmp_path / "stopped").read_text(encoding="utf-8") == "stop 8 --who film\n"
    assert stopped(capsys, folder, card(tmp_path, {})) == {"number": None, "why": None}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_job_with_our_number_that_is_not_ours_is_not_stopped(capsys, folder, tmp_path):
    assert stopped(capsys, folder, card(tmp_path, {"running": {**JOB, "command": ["./t", "of another"]}}), number=7) == {"number": 7, "why": None}
    assert not (tmp_path / "stopped").exists()


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("code, why", [(0, None), (125, None), (120, "card stop ended with exit 120")])
def test_a_stop_that_card_did_not_make_is_no_stop(capsys, folder, tmp_path, code, why):
    """125: it had ended just before."""
    assert stopped(capsys, folder, card(tmp_path, {"running": JOB}, stops=code), number=7) == {"number": 7, "why": why}
    assert stopped(capsys, folder, ["false"], number=7) == {"number": 7, "why": "card does not say what runs"}


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_what_goes_on_in_a_folder_that_is_there_is_seen_by_the_look(capsys, folder, tmp_path):
    def busy(status):
        return look(capsys, tmp_path, folder=str(folder), queue=card(tmp_path, status) if status is not None else ["false"])["busy"]
    ours = {**JOB, "who": "lab", "command": ["sh", f"{folder}/begin", "./t"]}
    assert busy({}) is None and busy({"running": JOB, "ended": [ours]}) is None and busy(None) == "not known"
    assert busy({"waiting": [ours]}) == {"job": 7, "who": "lab"} and busy({"running": JOB, "running_beside": [ours]}) == {"job": 7, "who": "lab"}
    (folder / "runner").write_text(f"{os.getpid()}\n", encoding="utf-8")
    assert busy({}) == "runner"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_command_without_the_card_that_never_began_is_no_job(capsys, folder):
    assert gather(capsys, folder)["how"] == "no job"


def test_a_job_that_card_never_took_is_no_job(capsys, folder, tmp_path):
    assert gather(capsys, folder, card=card(tmp_path, {}), number=None, **OURS)["how"] == "no job"


def test_a_card_that_does_not_answer_is_never_told_as_no_job(capsys, folder, tmp_path):
    assert gather(capsys, folder, card=["false"], number=7, **OURS)["how"] == "not known"


def test_an_earlier_try_that_was_the_same_is_never_taken_for_this_one(capsys, folder, tmp_path):
    """Else a job that card did not take would be told as the end of the one before."""
    assert gather(capsys, folder, card=card(tmp_path, {"ended": [{**JOB, "how": "ended", "exit": 0, "ended": 999}]}), number=None, **OURS)["how"] == "no job"
    assert gather(capsys, folder, card=card(tmp_path, {"ended": [{**JOB, "how": "ended", "exit": 4, "ended": 1001}]}), number=None, **OURS)["exit"] == 4


@pytest.mark.parametrize("other", [{"who": "lab"}, {"name": "another"}, {"command": ["./t", "e"]}])
@pytest.mark.parametrize("where", ["running", "ended"])
def test_a_job_with_the_number_that_was_heard_and_not_ours_is_not_taken(capsys, folder, tmp_path, other, where):
    job = {**JOB, **other, "how": "ended", "exit": 0, "started": 1000, "ended": 1001}
    assert gather(capsys, folder, card=card(tmp_path, {where: job if where == "running" else [job]}), number=7, **OURS)["how"] == "not known"
    assert not (folder / "home").exists()


@pytest.mark.parametrize("begun, code, how", [(None, 130, "not begun"), (None, 127, "could not start"), (1990, 130, "not begun"), (2000, 130, "ended"), (1999.5, 127, "ended"), (2030, 0, "ended")])
def test_a_command_ended_only_if_the_jobs_last_start_came_to_it(capsys, folder, tmp_path, begun, code, how):
    """Card writes "ended" also where a service did not start (its exit 130), and of a job that had run before and was put back; the job's shell ends with 127 where there is no such program, as a command of its own may."""
    if begun:
        (folder / "begun").write_text("", encoding="utf-8")
        os.utime(folder / "begun", (begun, begun))
    seen = gather(capsys, folder, card=card(tmp_path, {"ended": [{**JOB, "how": "ended", "exit": code, "started": 2000, "ended": 2040}]}), number=7, **OURS)
    assert (seen["how"], seen["exit"]) == (how, code)


def test_what_the_disk_refuses_is_an_answer_and_no_traceback(capsys, folder):
    ended(folder)
    folder.chmod(0o500)
    try:
        assert gather(capsys, folder)["failed"] == f"{folder}/home: Permission denied"
    finally:
        folder.chmod(0o755)
