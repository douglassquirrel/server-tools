"""server-run's command line: its help, its flags and their refusals."""
import re
import shlex
import textwrap

from servertools import servers
from servertools.serverrunbase import (
    EXIT_BY_SIGNAL,
    EXIT_COMMAND_LINE,
    EXIT_KEY_OR_SCRIPT,
    EXIT_LOG,
    EXIT_NO_SSH,
    EXIT_SERVER,
    EXIT_SETTINGS,
    EXIT_TIMEOUT,
    SCRIPT_COMMAND,
    refuse,
)

TIMEOUT_PATTERN = re.compile(r"\A([0-9]+(?:\.[0-9]+)?)([smh])\Z")
SHARED_SETTINGS_VARIABLE = "SERVER_TOOLS_SETTINGS"   # named in --help; the shared reader reads it
DEFAULT_SETTINGS = "servers.conf"                    # named in --help

USAGE_WIDTH = 79

CODE_LABEL_WIDTH = 20
CODE_INDENT = " " * (2 + CODE_LABEL_WIDTH + 1)
EXIT_CODE_TABLE = (
    ("the command's own", ("the command ran. 255 is also ssh's own code for a failed or dropped "
                           "connection, and is then logged as an unfinished entry.")),
    (str(EXIT_COMMAND_LINE), "the command line is wrong"),
    (str(EXIT_SETTINGS), "the settings file is missing, cannot be read, or is wrong"),
    (str(EXIT_SERVER), ("the server is refused: not in the settings file, not in known_hosts, or "
                        "the known_hosts file cannot be read")),
    (str(EXIT_KEY_OR_SCRIPT), "the key or the script file is missing or cannot be read"),
    (str(EXIT_LOG), "the log cannot be written"),
    (str(EXIT_NO_SSH), "ssh is not on PATH"),
    (str(EXIT_TIMEOUT), "the run was stopped at its time limit"),
    (str(servers.NOT_FIRST), ("a private drive is open on the server, or was since its last start, or that "
                              "cannot be told: nothing was run")),
    (f"{EXIT_BY_SIGNAL} + N", "the run was stopped by signal N"),
)


def parse_duration(text):
    """The seconds in a duration like 90s, or None if it is not one."""
    match = TIMEOUT_PATTERN.match(text)
    if not match:
        return None
    value, unit = float(match.group(1)), match.group(2)
    multiplier = {"s": 1, "m": 60, "h": 3600}[unit]
    seconds = value * multiplier
    if seconds <= 0:
        return None
    return seconds


def code_table():
    """The exit codes as the lines of the --help table, wrapped under their own description."""
    lines = []
    for label, meaning in EXIT_CODE_TABLE:
        wrapped = textwrap.wrap(meaning, width=USAGE_WIDTH - len(CODE_INDENT))
        first = f"  {label:<{CODE_LABEL_WIDTH}} {wrapped[0]}"
        lines += [first] + [CODE_INDENT + line for line in wrapped[1:]]
    return "\n".join(lines) + "\n"


# The text of --help up to the exit-code table, which code_table() builds and usage() appends.
HELP_TOP = f"""\
usage: server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] [--run-as USER] (--server NAME | NAME) COMMAND
       server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] [--run-as USER] (--server NAME | NAME) --script FILE
       server-run [--settings FILE] [--dry-run] [--beside-a-drive] [--timeout DURATION] [--stdin] [--run-as USER] [--server NAME | NAME] --args PROGRAM [ARG...]
       server-run --help

Runs COMMAND on the server NAME over ssh, passes the command's output
through as it arrives, and logs the run. Each run is one entry in a log
file named for the UTC day it started on, cleaned as a terminal would
show it and with its secrets masked; the output passed through is left
exactly as it came.

arguments:
  NAME      a server in the settings file: letters, digits, '.', '_' and
            '-', beginning with a letter or a digit.
  COMMAND   exactly one argument, sent to the server unchanged. A command
            that begins with '-' goes after '--':
              server-run NAME -- '-x'
            It may not be empty or only spaces.
  FILE      a file: the settings file to read, or the script to send.

flags:
  --settings FILE   the settings file to read; the default is the file
                    named by {SHARED_SETTINGS_VARIABLE}, if it is set,
                    else '{DEFAULT_SETTINGS}' in the current folder.
  --server NAME     name the server with this flag instead of as the first
                    argument. With this flag, no argument is the server's
                    name. Give either --server NAME or NAME, not both.
                    With --args, both may be left out when the settings
                    file has only one server.
  --script FILE     instead of a command, send the file's bytes,
                    unchanged, on standard input, to the remote command
                    '{SCRIPT_COMMAND}'. Give exactly one of COMMAND,
                    --script and --args.
  --args PROGRAM    every word after this flag is one argument of the
                    command to run on the server, quoted for its shell.
                    None are read as server-run's own flags. Give exactly
                    one of COMMAND, --script and --args.
  --stdin           pass server-run's own standard input to the command,
                    in place of /dev/null. Not logged. Cannot be given
                    with --script.
  --run-as USER     run the command on the server as this user, through
                    sudo -n -u USER (a plain name: 1 to 31 of a-z, 0-9, _
                    and -, beginning with a letter). The command, the
                    script and the arguments are run by that user's shell.
  --timeout DURATION  stop the run if it takes longer than this duration.
                    The duration is a number followed by 's', 'm' or 'h'
                    (e.g., 90s, 45m, 2h). Must be greater than 0.
  --beside-a-drive  run it though a private drive may be open on the server
                    (cleanroom): what it shows of the drive comes to this
                    Mac and into the log. For a person to type, never for
                    a program or a script. Without it the server is asked
                    first, and nothing is run beside a drive (exit {servers.NOT_FIRST}).
  --dry-run         make every check a real run makes, then print the ssh
                    command and the log file that would be used, and
                    start nothing, make nothing and write nothing.
  --help            print this text and exit 0.

exit codes:
"""


def usage():
    """The whole text of --help: the usage, each argument and flag, and the exit codes."""
    return HELP_TOP + code_table()


def option_with_file(argv, position, given, word):
    """An option that names a file or value: read it into the job, and step over both words."""
    key = {"--settings": "settings", "--script": "script", "--server": "server"}[word]
    if position + 1 == len(argv) or not argv[position + 1]:
        if word == "--server":
            refuse(EXIT_COMMAND_LINE, f"{word} needs the server's name after it")
        refuse(EXIT_COMMAND_LINE, f"{word} needs the file named after it")
    given[key] = argv[position + 1]
    return position + 2


def option_with_value(argv, position, given, word):
    """Read the value of --timeout into the job."""
    if position + 1 == len(argv):
        refuse(EXIT_COMMAND_LINE, "--timeout needs a duration after it")
    value = argv[position + 1]
    seconds = parse_duration(value)
    if seconds is None:
        refuse(EXIT_COMMAND_LINE,
               "--timeout needs a duration: give a number and s, m or h, such as 90s, 45m or 2h")
    given["timeout"] = {"seconds": seconds, "text": value}
    return position + 2


def option_run_as(argv, position, given):
    """Read the value of --run-as into the job."""
    if position + 1 == len(argv) or not argv[position + 1]:
        refuse(EXIT_COMMAND_LINE, "--run-as needs the user's name after it")
    value = argv[position + 1]
    problem = servers.run_as_problem(value)
    if problem is not None:
        refuse(EXIT_COMMAND_LINE, f"--run-as {value}: {problem}")
    given["run_as"] = value
    return position + 2


def new_job_values():
    """The empty values of a job's command line."""
    return {"settings": None, "dry_run": False, "help": False,
            "name": None, "command": None, "script": None,
            "args_words": None, "stdin": False, "server": None, "timeout": None,
            "run_as": None, "beside_a_drive": False}


def read_option(argv, position, given):
    """Read one flag into the job's values; return the position of the word after it."""
    word = argv[position]
    if word == "--dry-run":
        given["dry_run"] = True
        return position + 1
    if word == "--beside-a-drive":
        given["beside_a_drive"] = True
        return position + 1
    if word in ("--settings", "--script", "--server"):
        return option_with_file(argv, position, given, word)
    if word == "--timeout":
        return option_with_value(argv, position, given, word)
    if word == "--run-as":
        return option_run_as(argv, position, given)
    refuse(EXIT_COMMAND_LINE,
           f"unknown flag {word}; a command that begins with '-' goes after '--', and "
           "'server-run --help' gives the usage")


def parse_arguments(argv):
    """The command line as a job's values: settings path, dry run, timeout, name, command, script,
    the words after --args (all of them: none is read as a flag), --stdin and run_as."""
    given = new_job_values()
    positional, explicit, position = [], False, 0
    while position < len(argv):
        word = argv[position]
        if explicit or not word.startswith("-"):
            positional.append(word)
            position += 1
        elif word == "--":
            explicit = True
            position += 1
        elif word == "--help":
            given["help"] = True
            return given
        elif word == "--args":
            given["args_words"] = list(argv[position + 1:])
            break
        elif word == "--stdin":
            given["stdin"] = True
            position += 1
        else:
            position = read_option(argv, position, given)
    if not positional and given["server"] is None and given["args_words"] is None:
        refuse(EXIT_COMMAND_LINE,
               "no server name: give a name and a command, or a name and --script FILE")
    return take_command(given, positional, explicit)


def take_command(given, positional, explicit):
    """The name and its one command: exactly one of a COMMAND, --script FILE and --args PROGRAM.
    With --args, the command is its words, each quoted for the server's shell."""
    name, left = server_and_words(given, positional)
    given["name"] = name
    has_script, has_args = given["script"] is not None, given["args_words"] is not None
    if [bool(left), has_script, has_args].count(True) > 1:
        refuse(EXIT_COMMAND_LINE,
               "give either a command, --script FILE or --args PROGRAM, not two of them")
    if has_args:
        if not given["args_words"]:
            refuse(EXIT_COMMAND_LINE, "--args needs the program to run")
        given["command"] = " ".join(shlex.quote(word) for word in given["args_words"])
        return given
    if given["stdin"] and has_script:
        refuse(EXIT_COMMAND_LINE, "--stdin cannot be given with --script")
    if has_script:
        return given

    given["command"] = check_command(left, explicit, given["name"] or "")
    return given


def server_and_words(given, positional):
    """The server name (or None) and the words left for the command."""
    has_server_flag = given["server"] is not None
    if has_server_flag:
        other_form = given["script"] is not None or given["args_words"] is not None
        if (positional and other_form) or len(positional) > 1:
            refuse(EXIT_COMMAND_LINE,
                   "give the server either with --server or as NAME, not both")
        return given["server"], positional
    if not positional:  # only with --args: parse has refused the other forms without a name
        return None, []
    return positional[0], positional[1:]


def check_command(left, explicit, name):
    """The one command to run, refused when it is missing, several, an option, or only spaces."""
    if not left:
        refuse(EXIT_COMMAND_LINE, f"server {name} needs a command or --script FILE")
    if len(left) > 1:
        refuse(EXIT_COMMAND_LINE,
               f"the command is exactly one argument, but {len(left)} were given: "
               f"{' '.join(left[:2])} ...")
    if not explicit and left[0].startswith("-"):
        refuse(EXIT_COMMAND_LINE,
               f"the command {left[0]!r} begins with '-'; give it after '--': "
               f"server-run NAME -- {left[0]}")
    if not left[0].strip():
        refuse(EXIT_COMMAND_LINE, "the command is empty: give the command to run on the server")
    return left[0]
