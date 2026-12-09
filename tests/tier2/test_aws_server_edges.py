"""Tier 2: aws-server's rarer failures: AWS or ssh-keyscan not answering, no osascript, files it cannot read or
write, and the real clock."""
import os
import subprocess

from conftest import KNOWN_KEY, NEW_ADDRESS, OLD_ADDRESS, STUBS

from servertools import awsserver

KEYSCAN = f"{NEW_ADDRESS} {' '.join(KNOWN_KEY)}\n"


def aws_server(clock, *args):
    return awsserver.main(list(args), clock=clock)


def times_out(program, monkeypatch):
    """Make subprocess.run time out for this one program, as if it never answered."""
    real = subprocess.run

    def run(argv, *args, **kwargs):
        if argv[0] == program:
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout"))
        return real(argv, *args, **kwargs)
    monkeypatch.setattr(awsserver.subprocess, "run", run)


def test_says_when_aws_does_not_answer_in_five_minutes(aws_site, clock, capfd, monkeypatch):
    times_out("aws", monkeypatch)
    assert aws_server(clock, "state") == 174
    assert capfd.readouterr().err == (
        "aws-server: AWS did not answer describe-instances in 5 minutes: try again later\n")


def test_ssh_keyscan_that_hangs_counts_as_no_answer(aws_site, clock, capfd, monkeypatch):
    aws_site.describe(("running", NEW_ADDRESS))
    times_out("ssh-keyscan", monkeypatch)
    assert aws_server(clock, "start") == 178
    assert "does not answer on its ssh port after 20 tries" in capfd.readouterr().err


def test_with_no_osascript_the_dialog_cannot_be_shown(aws_site, clock, capfd, monkeypatch, tmp_path):
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    (bin_folder / "aws").symlink_to(STUBS / "aws")
    monkeypatch.setenv("PATH", f"{bin_folder}:/bin")
    aws_site.describe("stopped")
    assert aws_server(clock, "start") == 173
    err = capfd.readouterr().err
    assert err.startswith("aws-server: not approved: the dialog could not be shown (")
    assert err.endswith("): give --code with the code the phone shows; nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


def test_a_code_file_that_is_a_folder_takes_no_code(aws_site, clock, capfd):
    aws_site.describe("stopped")
    (aws_site.log / "aws-server-last-code").mkdir(parents=True)
    assert aws_server(clock, "start", "--code", "123456") == 179
    assert capfd.readouterr().err == (
        f"aws-server: {aws_site.log / 'aws-server-last-code'} cannot be read (Is a directory); nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


def test_says_when_known_hosts_cannot_be_written_and_leaves_no_new_file(aws_site, clock, capfd):
    aws_site.describe(("running", NEW_ADDRESS))
    aws_site.keyscan(KEYSCAN)
    aws_site.log.mkdir()   # the record can still be written
    settings_before = aws_site.settings.read_text()
    os.chmod(aws_site.project, 0o555)
    try:
        assert aws_server(clock, "start") == 179
    finally:
        os.chmod(aws_site.project, 0o755)
    assert capfd.readouterr().err == (
        f"aws-server: known_hosts {aws_site.known_hosts} cannot be written (Permission denied)\n")
    assert aws_site.settings.read_text() == settings_before
    assert sorted(path.name for path in aws_site.project.iterdir()) == [
        "keys", "known_hosts", "server log", "servers.conf"]


def test_a_known_hosts_that_already_has_the_new_line_gets_no_second(aws_site, clock, capfd):
    aws_site.describe(("running", NEW_ADDRESS))
    aws_site.keyscan(KEYSCAN)
    with aws_site.known_hosts.open("a") as known:
        known.write(KEYSCAN)
    before = aws_site.known_hosts.read_text()
    assert aws_server(clock, "start") == 0
    assert aws_site.known_hosts.read_text() == before
    assert "added the host key line" not in capfd.readouterr().out
    assert f"address = {NEW_ADDRESS}\n" in aws_site.settings.read_text()


def test_keeps_the_old_address_line_where_the_port_is_not_22(aws_site, clock):
    aws_site.settings.write_text(aws_site.settings.read_text().replace("user = root\n", "user = root\nport = 2222\n"))
    aws_site.known_hosts.write_text(f"[{OLD_ADDRESS}]:2222 {' '.join(KNOWN_KEY)}\n")
    aws_site.describe(("running", NEW_ADDRESS))
    aws_site.keyscan(KEYSCAN)
    assert aws_server(clock, "start") == 0
    assert aws_site.calls("ssh-keyscan")[0] == ["-T", "8", "-p", "2222", NEW_ADDRESS]
    assert aws_site.known_hosts.read_text().endswith(f"[{NEW_ADDRESS}]:2222 {' '.join(KNOWN_KEY)}\n")


def test_the_real_clock_reads_the_time_and_waits():
    clock = awsserver.Clock()
    before = clock.now()
    clock.sleep(0)
    assert before <= clock.now() < before + 5


def test_a_card_that_does_not_answer_in_a_minute_is_said(aws_site, clock, capfd, monkeypatch):
    from conftest import with_card
    with_card(aws_site, "{}", monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    times_out("ssh", monkeypatch)
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith("card: could not be asked (no answer in 60 s)\n")


def test_a_card_whose_ssh_cannot_be_started_is_said(aws_site, clock, capfd, monkeypatch, tmp_path):
    from conftest import with_card
    with_card(aws_site, "{}", monkeypatch=monkeypatch)
    aws_site.describe(("running", OLD_ADDRESS))
    bin_folder = tmp_path / "no ssh"
    bin_folder.mkdir()
    (bin_folder / "aws").symlink_to(STUBS / "aws")
    monkeypatch.setenv("PATH", f"{bin_folder}:/bin")
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith("card: could not be asked (ssh could not be started: No such file or "
                                           "directory)\n")
