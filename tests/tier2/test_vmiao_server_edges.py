"""Tier 2: vmiao-server's rarer failures: AWS or ssh-keyscan not answering, no osascript, files it cannot read or
write, and the real clock."""
import pytest  # noqa: I001  (commit-green: for the marks)
import os
import shutil
import subprocess

from conftest import KNOWN_KEY, NEW_ADDRESS, OLD_ADDRESS, STUBS

from servertools import awsserver


def only_these(bin_folder):
    """A PATH of this folder alone, with cat beside the stand-ins put there (they need it): never /bin, which on
    Linux holds the real ssh and curl."""
    (bin_folder / "cat").symlink_to(shutil.which("cat"))
    return str(bin_folder)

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
        "vmiao-server: AWS did not answer describe-instances in 5 minutes: try again later\n")


def test_ssh_keyscan_that_hangs_counts_as_no_answer(aws_site, clock, capfd, monkeypatch):
    aws_site.describe(("running", NEW_ADDRESS))
    times_out("ssh-keyscan", monkeypatch)
    assert aws_server(clock, "start") == 178
    assert "does not answer on its ssh port after 20 tries" in capfd.readouterr().err


def test_with_no_osascript_the_dialog_cannot_be_shown(aws_site, clock, capfd, monkeypatch, tmp_path):
    bin_folder = tmp_path / "bin"
    bin_folder.mkdir()
    (bin_folder / "aws").symlink_to(STUBS / "aws")
    monkeypatch.setenv("PATH", only_these(bin_folder))
    aws_site.describe("stopped")
    assert aws_server(clock, "start") == 173
    err = capfd.readouterr().err
    assert err.startswith("vmiao-server: not approved: the dialog could not be shown (")
    assert err.endswith("): give --code with the code the phone shows; nothing was done\n")
    assert aws_site.aws_verbs() == ["describe-instances"]


def test_a_code_file_that_is_a_folder_takes_no_code(aws_site, clock, capfd):
    aws_site.describe("stopped")
    (aws_site.log / "aws-server-last-code").mkdir(parents=True)
    assert aws_server(clock, "start", "--code", "123456") == 179
    assert capfd.readouterr().err == (
        f"vmiao-server: {aws_site.log / 'aws-server-last-code'} cannot be read (Is a directory); nothing was done\n")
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
        f"vmiao-server: the state file {aws_site.project / 'aws-server-state-aws.json'} cannot be written (Permission "
        "denied): going on without it\n"
        f"vmiao-server: known_hosts {aws_site.known_hosts} cannot be written (Permission denied)\n")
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
    monkeypatch.setenv("PATH", only_these(bin_folder))
    assert aws_server(clock, "state") == 0
    assert capfd.readouterr().out.endswith("card: could not be asked (ssh could not be started: No such file or "
                                           "directory)\n")


# The OK given ahead, stop-after and the firewall check: their rarer failures.

def allow(site, clock):
    site.dialog(out="button returned:Allow, gave up:false\n")
    assert aws_server(clock, "allow-stop") == 0


def test_allow_stop_replaces_an_ok_that_could_not_be_used_and_records_it(aws_site, clock):
    aws_site.log.mkdir()
    (aws_site.log / "aws-server-stop-allowed.json").write_text("not an OK\n")
    allow(aws_site, clock)
    assert "aws allow-stop: replaced an OK given ahead that could not be used\n" in aws_site.log_text()


def test_an_ok_file_that_cannot_be_read_stops_nothing(aws_site, clock, capfd):
    (aws_site.log / "aws-server-stop-allowed.json").mkdir(parents=True)
    aws_site.describe(("running", OLD_ADDRESS))
    assert aws_server(clock, "stop", "--unattended") == 179
    assert "aws-server-stop-allowed.json cannot be read (" in capfd.readouterr().err
    assert "stop-instances" not in aws_site.aws_verbs()


def test_an_ok_used_meanwhile_by_another_stop_stops_nothing(aws_site, clock, capfd, monkeypatch):
    allow(aws_site, clock)
    aws_site.describe(("running", OLD_ADDRESS))

    def gone(source, target):
        raise FileNotFoundError(source)
    monkeypatch.setattr(awsserver.os, "replace", gone)
    assert aws_server(clock, "stop", "--unattended") == 173
    assert capfd.readouterr().err.endswith(
        "vmiao-server: not approved: the OK given ahead for aws was used meanwhile; nothing was done\n")
    assert "stop-instances" not in aws_site.aws_verbs()


def test_an_ok_that_cannot_be_used_up_stops_nothing(aws_site, clock, capfd, monkeypatch):
    allow(aws_site, clock)
    aws_site.describe(("running", OLD_ADDRESS))

    def refused(source, target):
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(awsserver.os, "replace", refused)
    assert aws_server(clock, "stop", "--unattended") == 179
    assert "cannot be used up (Permission denied); nothing was done" in capfd.readouterr().err
    assert "stop-instances" not in aws_site.aws_verbs()


def stop_after_ready(site, monkeypatch):
    from conftest import with_card
    with_card(site, "card: planned\n", monkeypatch=monkeypatch)
    site.describe(("running", OLD_ADDRESS))
    site.dialog(out="button returned:Allow, gave up:false\n")


NOT_KNOWN = "it is not known whether the stop is planned: look with server-card status; server-card cancel-stop calls it off\n"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_after_whose_card_does_not_answer_says_that_it_is_not_known(aws_site, clock, capfd, monkeypatch):
    """card may have written the plan before the answer was lost: the server would stop with nobody expecting it."""
    stop_after_ready(aws_site, monkeypatch)
    times_out("ssh", monkeypatch)
    assert aws_server(clock, "stop-after", "257") == 180
    assert capfd.readouterr().err.endswith(f"vmiao-server: card on the server did not answer (no answer in 2 minutes): {NOT_KNOWN}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
def test_stop_after_whose_ssh_a_signal_ended_says_that_it_is_not_known(aws_site, clock, capfd, monkeypatch):
    stop_after_ready(aws_site, monkeypatch)
    real = awsserver.subprocess.run

    def killed(argv, *args, **more):
        return subprocess.CompletedProcess(argv, -9, "", "") if argv[0] == "ssh" else real(argv, *args, **more)
    monkeypatch.setattr(awsserver.subprocess, "run", killed)
    assert aws_server(clock, "stop-after", "257") == 180
    assert capfd.readouterr().err.endswith(f"vmiao-server: card on the server did not answer (ssh was ended by signal 9): {NOT_KNOWN}")


def test_a_dry_run_of_stop_after_that_is_not_answered_plans_nothing(aws_site, clock, capfd, monkeypatch):
    stop_after_ready(aws_site, monkeypatch)
    times_out("ssh", monkeypatch)
    assert aws_server(clock, "stop-after", "257", "--dry-run") == 180
    assert capfd.readouterr().err.endswith("(no answer in 2 minutes): nothing is planned\n")


def test_stop_after_without_ssh_plans_nothing(aws_site, clock, capfd, monkeypatch, tmp_path):
    stop_after_ready(aws_site, monkeypatch)
    bin_folder = tmp_path / "no ssh here"
    bin_folder.mkdir()
    for program in ("aws", "osascript"):
        (bin_folder / program).symlink_to(STUBS / program)
    monkeypatch.setenv("PATH", only_these(bin_folder))
    assert aws_server(clock, "stop-after", "257") == 180
    assert "could not be asked (ssh could not be started: No such file or directory)" in capfd.readouterr().err


def test_firewall_when_curl_does_not_answer(aws_site, clock, capfd, monkeypatch):
    times_out("curl", monkeypatch)
    assert aws_server(clock, "firewall") == 174
    assert "could not be found (no answer in a minute, from https://checkip.amazonaws.com)" in capfd.readouterr().err


def test_firewall_without_curl(aws_site, clock, capfd, monkeypatch, tmp_path):
    bin_folder = tmp_path / "no curl here"
    bin_folder.mkdir()
    (bin_folder / "aws").symlink_to(STUBS / "aws")
    monkeypatch.setenv("PATH", only_these(bin_folder))
    assert aws_server(clock, "firewall") == 174
    assert "could not be found (curl could not be started: No such file or directory" in capfd.readouterr().err


def firewall_ready(site):
    (site.test_dir / "answers" / "curl.out").write_text("198.51.100.4\n")


def test_firewall_when_aws_will_not_describe_the_server(aws_site, clock, capfd):
    firewall_ready(aws_site)
    aws_site.aws_fails("describe-instances", 1, "UnauthorizedOperation", "Not you.")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to describe the server (UnauthorizedOperation): Not you.\n")


def test_firewall_when_aws_names_no_security_group(aws_site, clock, capfd):
    firewall_ready(aws_site)
    aws_site.answer("describe-instances", 1, out="[]\n")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS's answer about the server's security groups is not in the form vmiao-server knows: '[]'\n")


def test_firewall_when_aws_refuses_for_another_reason_adds_no_hint(aws_site, clock, capfd):
    firewall_ready(aws_site)
    aws_site.answer("describe-instances", 1, out='["sg-0123456789abcdef0"]\n')
    aws_site.aws_fails("describe-security-groups", 1, "RequestLimitExceeded", "Slow down.")
    assert aws_server(clock, "firewall") == 174
    assert capfd.readouterr().err == (
        "vmiao-server: AWS refused to read the server's firewall (RequestLimitExceeded): Slow down.\n")


def test_firewall_says_an_ipv6_address_to_add_whole(aws_site, clock, capfd):
    (aws_site.test_dir / "answers" / "curl.out").write_text("2001:db8::7\n")
    aws_site.answer("describe-instances", 1, out='["sg-0123456789abcdef0"]\n')
    aws_site.answer("describe-security-groups", 1, out="[]\n")
    assert aws_server(clock, "firewall") == 182
    assert "add 2001:db8::7/128 in AWS's console" in capfd.readouterr().out
