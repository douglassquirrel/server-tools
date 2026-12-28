"""Run one command on a named server over ssh, pass its output through, and log the run.

A settings file names the servers and the log and known_hosts files. The log holds one file per UTC
day with one entry per run: the command, the output as it arrived, and the exit code. What is logged
is cleaned as a terminal would show it and has its secrets masked; what is passed through to the
caller is left exactly as it came. Its parts are in the serverrun*.py modules beside this one.
"""
import os
import shlex
import shutil

from servertools import drivemarks, servers
from servertools.masking import mask
from servertools.serverrunargs import parse_arguments, usage
from servertools.serverrunbase import (
    EXIT_BY_SIGNAL,
    EXIT_KEY_OR_SCRIPT,
    EXIT_NO_SSH,
    EXIT_SERVER,
    SCRIPT_COMMAND,
    SSH_NAME,
    Clock,
    Refusal,
    StopFlag,
    Stopped,
    explain,
    refuse,
    report_failure,
    utf8_bytes,
    write_our_own,
)
from servertools.serverrunlog import Log, log_path, open_log
from servertools.serverrunssh import install_signal_recorder, run_job


def resolve_name(settings, given):
    """The server name: from --server, the NAME argument, or the only server if --args allows it."""
    name = given["name"]
    if name is not None:
        return name
    servers = sorted(settings["servers"])
    if not servers:
        refuse(EXIT_SERVER, "no server in the settings file; add one, or name one with --server")
    if len(servers) > 1:
        refuse(EXIT_SERVER,
               f"the settings file has several servers ({', '.join(servers)}); "
               "give one with --server")
    return servers[0]


def check_readable(path, what):
    """Refuse a file that is not there, is a folder, or cannot be read; nothing is ever made."""
    try:
        with open(path, "rb"):
            return
    except IsADirectoryError:
        refuse(EXIT_KEY_OR_SCRIPT, f"the {what} {path} is a folder; name a {what} file to use")
    except OSError as error:
        refuse(EXIT_KEY_OR_SCRIPT,
               f"the {what} {path} cannot be read ({explain(error)}); name a readable {what} file")


def check_ssh_on_path():
    """Refuse when there is no ssh to start; the name is looked up on PATH, never hard-coded."""
    if shutil.which(SSH_NAME) is None:
        refuse(EXIT_NO_SSH, f"{SSH_NAME} is not on PATH; put it there, or run server-run where "
                           "it is")


def read_script_bytes(path):
    """The script's bytes, to send unchanged and to log."""
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as error:
        refuse(EXIT_KEY_OR_SCRIPT,
               f"the script {path} cannot be read ({explain(error)}); name a readable script file")


def prepare(argv):
    """Every check a run needs, then everything it needs; None for --help, otherwise the job."""
    given = parse_arguments(argv)
    if given["help"]:
        return None
    try:
        settings = servers.read_settings(servers.settings_path(given["settings"]), "server-run")
        name = resolve_name(settings, given)
        server = dict(servers.check_server(settings, name, "server-run"), name=name, run_as=given["run_as"])
    except servers.ServerError as error:
        message = error.message[len("server-run: "):]
        raise Refusal(error.code + 1, message) from None
    project = {"log": str(settings["log"]), "known_hosts": str(settings["known_hosts"])}
    script_path, command = given["script"], given["command"]
    script = None
    if script_path is not None:
        # Checked and read as the real file, but kept in the job as it was given: a dry run names
        # the script the way the caller wrote it.
        script_file = os.path.abspath(os.path.expanduser(script_path))
        check_readable(script_file, "script")
        script = read_script_bytes(script_file)
        command = SCRIPT_COMMAND
    check_ssh_on_path()
    return {"given": given, "project": project, "server": server, "command": command,
            "script_path": script_path, "script": script,
            "ssh_arguments": servers.ssh_argv(settings, dict(server, first=words_before(given)), command),
            "as_given": servers.as_account(server, command),
            "use_stdin": given["stdin"]}


def words_before(given):
    """What stands before the command there: the question for a private drive, or, where a person said --beside-a-drive, only a shell in the work disk. The command goes to the login's own shell, as another account to sh: a service account's own may let nobody in."""
    before = drivemarks.standing_there() if given["beside_a_drive"] else drivemarks.beside_none()
    return before if given["run_as"] else drivemarks.in_own_shell(before)


def dry_run_lines(job, clock):
    """The lines a dry run prints: the ssh command as it was given, without what is put before it there, the script it would send, the log file, and whether it would ask for a private drive."""
    arguments = [*job["ssh_arguments"][:-1], mask(job["as_given"])]
    lines = ["would run: " + shlex.join(arguments)]
    if job["script_path"] is not None:
        lines.append(f"would send: {job['script_path']} ({len(job['script'])} bytes)")
    if job["use_stdin"]:
        lines.append("would pass on: standard input")
    lines.append("would log to: " + log_path(job["project"], clock.utc().date()))
    lines.append("would not ask whether a private drive is open there" if job["given"]["beside_a_drive"] else
                 f"would first ask there whether a private drive is open, and run nothing beside one (exit {servers.NOT_FIRST})")
    if job["given"]["timeout"] is not None:
        lines.append(f"would stop it after: {job['given']['timeout']['text']}")
    return lines


def report_dry_run(job, clock):
    """Print what a real run would do, and do nothing of it."""
    write_our_own(1, utf8_bytes("\n".join(dry_run_lines(job, clock)) + "\n"))


def do_the_job(job, stop, clock):
    """The one thing a prepared job does: a dry run that prints, or a real run that is logged."""
    if job["given"]["dry_run"]:
        report_dry_run(job, clock)
        return 0
    path = log_path(job["project"], clock.utc().date())
    return run_job(job, Log(path, open_log(path)), stop, clock)


def main(argv, clock=None):
    """The whole program: check, then do, then report the one failure. The only place that exits."""
    if clock is None:
        clock = Clock()
    stop = StopFlag()
    install_signal_recorder(stop)
    try:
        job = prepare(argv)
        if job is None:
            write_our_own(1, utf8_bytes(usage()))
            return 0
        return do_the_job(job, stop, clock)
    except Stopped as stopped:
        return EXIT_BY_SIGNAL + stopped.signum
    except Refusal as failure:
        return report_failure(failure)
