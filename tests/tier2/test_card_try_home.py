"""Tier 2: what `card-try` says of what came home and what did not (gardener's reading of 5138ef8, 26 December 2026, mends 6 and 10, points 1, 3 and 4, small 1 to 3; PLAN.md, Settled 305): nothing that is missing is told as home, and then the
folder on the server stays."""
import shlex
from collections import namedtuple

import pytest
from test_card_try import ID, lose, quick, trying  # noqa: F401
from test_card_try_stops import typed


def last(capfd):
    return capfd.readouterr().err.splitlines()


def test_a_gathering_that_fails_is_told_with_the_commands_own_end(trying, capfd):  # noqa: F811
    assert trying.shell("chmod 500 ..; exit 3") == 226
    trying.folder.chmod(0o755)
    *before, said = last(capfd)
    assert said.startswith(f"card-try: the command ended with exit 3, but what it left could not be brought home (above): it stays in {trying.folder} on gex. Bring it home: ")
    assert before[-1].startswith(f"card-try: nothing could be gathered on gex: {trying.folder}/{ID}-") and before[-1].endswith(": Permission denied") and (trying.folder / "files").exists()


def test_an_output_that_card_does_not_give_keeps_the_folder(trying, monkeypatch, capfd):  # noqa: F811
    """The job's own output is taken away under card's hands."""
    assert trying.shell(f"echo x > a.log; chmod 0 {shlex.quote(str(trying.site.queue))}/output/* ; exit 3", "--keep", "*.log") == 226
    for path in (trying.site.queue / "output").iterdir():
        path.chmod(0o600)
    said = last(capfd)
    assert any(line.startswith("card-try: output.log is not whole: card did not give the output of job 100: exit ") for line in said) and said[-1].startswith("card-try: the command ended with exit 3, but ")
    assert trying.brought() == ["files/a.log", "output.log"] and trying.folder.exists()


Usage = namedtuple("Usage", "total used free")


def test_what_does_not_fit_on_this_mac_is_not_brought(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry.shutil, "disk_usage", lambda _path: Usage(10, 9, 1200), raising=False)
    assert trying.shell("head -c 5000 /dev/zero > a.log; exit 3", "--keep", "*.log") == 226
    said = last(capfd)
    assert said[-2].startswith("card-try: what is to come home is 5.") and said[-2].endswith(f" KB, and the disk of {trying.out} has 1.2 KB free: nothing was brought")
    assert list(trying.out.iterdir()) == [] and trying.folder.exists()


def test_much_is_said_before_it_comes(trying, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry, "MUCH", 4000, raising=False)
    assert trying.shell("head -c 5000 /dev/zero > a.log", "--keep", "*.log") == 0
    said = [line for line in last(capfd) if "come home" in line]
    assert len(said) == 1 and said[0].startswith("card-try: 5.") and said[0].endswith(" KB come home (output.log and 1 file)")


def test_what_is_no_file_is_said(trying, capfd):  # noqa: F811
    assert trying.shell("mkfifo a.log", "--keep", "*.log") == 0
    assert "card-try: not brought home, as they are no plain files: a.log" in last(capfd)


@pytest.mark.parametrize("status, words", [(" M servertools/card.py\n?? notes\n", "2 files here have changes that are in no commit: they are not sent"), (" M card\n", "1 file here has changes that are in no commit: they are not sent")])
def test_changes_that_are_in_no_commit_are_said_before_the_sending(trying, monkeypatch, tmp_path, capfd, status, words):  # noqa: F811
    (tmp_path / "status").write_text(status, encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_STATUS", str(tmp_path / "status"))
    assert trying.shell("true", "--only", "card", "--only", "servertools") == 0
    assert last(capfd)[0] == f"card-try: {words}"
    calls = [call.split("\0")[:-1] for call in trying.git_calls.read_text(encoding="utf-8").split("\036")[:-1]]
    assert ["-C", ".", "status", "--porcelain", "--", "card", "servertools"] in calls


def test_two_files_of_ones_own_with_one_name_are_refused_as_what_they_are(trying, tmp_path, capfd):  # noqa: F811
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "my.json").write_text("{}\n", encoding="utf-8")
    assert trying.shell("true", "--with", str(tmp_path / "a" / "my.json"), "--with", str(tmp_path / "b" / "my.json")) == 220
    assert capfd.readouterr().err == f"card-try: --with {tmp_path}/b/my.json: another --with has that name. Nothing was sent\n"


def test_a_job_left_to_go_on_is_named_with_a_whole_line(trying, quick, monkeypatch, capfd):  # noqa: F811
    from servertools import cardtry
    send = cardtry.Trial.send

    def then_away(self, *words):
        send(self, *words)
        trying.site.ssh_fails.write_text("999\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9999")
    lose(trying, monkeypatch, "", 0)
    monkeypatch.setattr(cardtry.Trial, "send", then_away)
    assert trying.shell("exit 3", clock=quick) == 227
    assert f"server-card: job 100 goes on at gex all the same: {trying.line('server-card', 'wait', '100', '--output')} gives its exit code and output.\n" in capfd.readouterr().err


def test_server_card_run_stopped_before_the_number_was_heard_says_that_the_job_may_be_queued(site, monkeypatch, capfd):
    from servertools import servercard, servercardlink

    def pressed(*_args, **_more):
        raise KeyboardInterrupt
    monkeypatch.setattr(servercardlink, "ask", pressed)
    assert servercard.main(["run", "--who", "film", "--name", "x", "--limit", "1m", "--", "true"]) == 130
    assert capfd.readouterr().err == "server-card: stopped before card had said the job's number: the job may be queued all the same: look at server-card status before you run it again.\n"


# One way on for each cause (gardener's reading of 0eef736, 26 December 2026, mend 4; Settled 307): each line is typed as it stands

def way_on(capfd, trying):  # noqa: F811
    """What the last line says after where it stays."""
    said = last(capfd)[-1]
    assert said.startswith(f"card-try: the command ended with exit 3, but what it left could not be brought home (above): it stays in {trying.folder} on gex. ")
    return said.partition(f"it stays in {trying.folder} on gex. ")[2]


def get(trying, *path, to=None):  # noqa: F811
    return trying.line("server-copy", "get", "/".join([str(trying.folder), *path]), str(to or trying.out))


def test_what_does_not_fit_on_this_disk_is_for_one_with_room_and_no_more_than_was_asked_for(trying, monkeypatch, capfd, tmp_path):  # noqa: F811
    from servertools import cardtry
    monkeypatch.setattr(cardtry.shutil, "disk_usage", lambda _path: Usage(10, 9, 1200))
    assert trying.shell("head -c 5000 /dev/zero > a.log; exit 3", "--keep", "*.log") == 226
    home, = (path.name for path in trying.folder.iterdir() if path.name.startswith(ID + "-"))
    way = way_on(capfd, trying)
    assert way == f"Bring what was asked for to a disk with room, its folder in place of FOLDER_WITH_ROOM: {get(trying, home, to='FOLDER_WITH_ROOM')}, then take it away: {trying.take_away()}"
    room = tmp_path / "room"
    line, away = way.partition("FOLDER_WITH_ROOM: ")[2].replace("FOLDER_WITH_ROOM", str(room)).split(", then take it away: ")
    assert (typed(line, tmp_path), typed(away, tmp_path)) == (0, 0) and (room / home / "files" / "a.log").exists() and not trying.folder.exists()


@pytest.mark.parametrize("script, keep", [("echo x > a.log; chmod 0 a.log", "a.log"), ("mkdir out; echo x > out/a.log; chmod 0 out", "out")])
def test_what_cannot_be_read_is_made_readable_first(trying, capfd, tmp_path, script, keep):  # noqa: F811
    assert trying.shell(f"{script}; exit 3", "--keep", keep) == 226
    way = way_on(capfd, trying)
    readable = trying.line("server-run", "--args", "chmod", "-R", "u+rwX", str(trying.folder))
    assert way == f"Make all of it readable: {readable}, then bring it home: {get(trying)}, then take it away: {trying.take_away()}"
    assert [typed(line, tmp_path) for line in (readable, get(trying), trying.take_away())] == [0, 0, 0]
    assert (trying.out / trying.folder.name / "files" / ("a.log" if keep == "a.log" else "out/a.log")).read_text(encoding="utf-8") == "x\n" and not trying.folder.exists()


def test_a_folder_in_which_nothing_can_be_made_is_mended_before_it_is_taken_away(trying, capfd, tmp_path):  # noqa: F811
    assert trying.shell("chmod 500 ..; exit 3") == 226
    writable = trying.line("server-run", "--args", "chmod", "-R", "u+rwX", str(trying.folder))
    assert way_on(capfd, trying) == f"Bring it home: {get(trying)}, then make its folders writable: {writable}, then take it away: {trying.take_away()}"
    assert [typed(line, tmp_path) for line in (get(trying), writable, trying.take_away())] == [0, 0, 0] and not trying.folder.exists()


@pytest.mark.parametrize("too_big", [False, True])
def test_where_something_still_writes_what_has_the_folder_open_is_looked_at_before_all_else(trying, monkeypatch, capfd, tmp_path, too_big):  # noqa: F811
    from servertools import cardtry
    there = cardtry.Trial.there

    def still(self, what, **words):
        answer = there(self, what, **words)
        return {**answer, "not_whole": "something that the command started apart from itself goes on, and may still write"} if what == "gather" else answer
    monkeypatch.setattr(cardtry.Trial, "there", still)
    if too_big:
        monkeypatch.setattr(cardtry.shutil, "disk_usage", lambda _path: Usage(10, 9, 0))
    assert trying.shell("echo x; exit 3", "--no-card") == 226
    first, _, rest = way_on(capfd, trying).partition(" Once that names nothing: ")
    line = first.partition("What still has it open: ")[2]
    assert line.startswith(trying.line("server-run", "--args", "python3", "-I", str(trying.folder / "there.py")) + " ") and typed(line, tmp_path) in (0, 1)
    assert rest.startswith("Bring what was asked for to a disk with room" if too_big else "Bring it home: ") and rest.endswith(f", then take it away: {trying.take_away()}")


def test_an_output_that_card_did_not_give_is_asked_of_card_again(trying, capfd):  # noqa: F811
    assert trying.shell(f"echo x > a.log; chmod 0 {shlex.quote(str(trying.site.queue))}/output/* ; exit 3", "--keep", "*.log") == 226
    for path in (trying.site.queue / "output").iterdir():
        path.chmod(0o600)
    assert way_on(capfd, trying) == f"All else is home. Its job's output, once card gives it: {trying.line('server-card', 'wait', '100', '--output')}, then take it away: {trying.take_away()}"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_a_part_that_came_before_the_copy_was_cut_off_is_never_taken_for_the_whole(trying, quick, monkeypatch, capfd):  # noqa: F811
    """tar gives a file its full size at once: seen on a real server, 26 December 2026."""
    lose(trying, monkeypatch, "tar -C", 99)
    monkeypatch.setenv("AFTER_TEST_SSH_CUT_BYTES", "9000")
    assert trying.shell("head -c 500000 /dev/urandom > a.log; exit 3", "--keep", "*.log", clock=quick) == 226
    said = last(capfd)
    assert said[-2] == f"card-try: what lies in {trying.home()} is a part of it only: some of its files are not whole" and "brought home" not in said[-1]


def test_where_nothing_came_no_part_is_named(trying, quick, monkeypatch, capfd):  # noqa: F811
    lose(trying, monkeypatch, "tar -C", 99)
    assert trying.shell("exit 3", clock=quick) == 226
    assert "a part of it only" not in capfd.readouterr().err
