"""Run one command on a named server over ssh, pass its output through, and log the run.

A settings file names the servers and the log and known_hosts files. The log holds one file per UTC
day with one entry per run: the command, the output as it arrived, and the exit code. What is logged
is cleaned as a terminal would show it and has its secrets masked; what is passed through to the
caller is left exactly as it came.
"""

import base64
import codecs
import configparser
import contextlib
import os
import re
import selectors
import shlex
import shutil
import signal
import subprocess
import textwrap
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import NoReturn

EXIT_COMMAND_LINE = 120
EXIT_SETTINGS = 121
EXIT_SERVER = 122
EXIT_KEY_OR_SCRIPT = 123
EXIT_LOG = 124
EXIT_NO_SSH = 125
EXIT_TIMEOUT = 126
EXIT_BY_SIGNAL = 128
EXIT_SSH_BROKEN = 255
SSH_HOST_KEY_LINE = re.compile(r"^Host key verification failed\.\r?$", re.MULTILINE)
SSH_CANNOT_REACH_LINE = re.compile(
    r"^ssh: (connect to host \S+ port \d+: "
    r"(Operation timed out|Connection timed out|Connection refused|No route to host)"
    r"|Could not resolve hostname )", re.MULTILINE)
SSH_REASON_ROOM = 16384   # bytes of stderr kept to find ssh's reason: ssh says it before any output of the command
HOST_KEY_REASON = "host key does not match"
CANNOT_REACH_REASON = "cannot reach the server"
TIMEOUT_PATTERN = re.compile(r"\A([0-9]+(?:\.[0-9]+)?)([smh])\Z")
MAX_PORT = 65535

USAGE_WIDTH = 79
DEFAULT_SETTINGS = "servers.conf"
SHARED_SETTINGS_VARIABLE = "SERVER_TOOLS_SETTINGS"
DEFAULT_PORT = 22
SCRIPT_COMMAND = "bash -s"
SSH_NAME = "ssh"
PROJECT_KEYS = ("log", "known_hosts")
SERVER_KEYS = ("address", "user", "key", "port")
REQUIRED_SERVER_KEYS = ("address", "user", "key")
# Commands for another tool that shares this settings file: read, and nothing is done with them.
SHARED_SERVER_KEYS = ("card", "stop", "state", "processes")
ALLOWED_SERVER_KEYS = SERVER_KEYS + SHARED_SERVER_KEYS
STOPPING_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
LOG_FOLDER_MODE = 0o700
LOG_FILE_MODE = 0o600
LOG_BLOCK = 2000
READ_SIZE = 65536
SELECT_TIMEOUT = 0.05
POLL_INTERVAL = 0.02
DAYS_TO_MARK = (0, 1)
ENTRY_ID_LENGTH = 3
NAME_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
ADDRESS_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9.:-]*\Z")
USER_PATTERN = re.compile(r"\A[A-Za-z_][A-Za-z0-9._-]*\Z")
PORT_PATTERN = re.compile(r"\A[0-9]{1,5}\Z")
BAD_PATH_PATTERN = re.compile('[%"\\x00-\\x1f\\x7f]')
HEADER_PATTERN = re.compile(r"\A\[\S+ ([0-9a-fA-F]{6}) pid (\d+)\] ")
END_PATTERN = re.compile(r"\A\[([0-9a-fA-F]{6}) (?:exit |unfinished: )")
CONTROL_PATTERN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
SURROGATE_PATTERN = re.compile(r"[\ud800-\udfff]")
OSC_PATTERN = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
CSI_PATTERN = re.compile(r"\x1b\[[0-9:;<=>? -]*[A-Za-z@-~]")

# How secrets are masked, in this order, in the log and in a dry run. A value is either a run of
# characters that are not spaces, or a string in single or double quotes, which is masked whole.
MASKS = (
    (re.compile(r"\bhf_[A-Za-z0-9]{20,}"), "hf_***"),
    (re.compile(r"(?i)(--(?:password|passwd|token))(=|\s+)"
                r"(?:'[^']*'|\"[^\"]*\"|[^\s]*)"), r"\1\2***"),
    (re.compile(r"(?i)([A-Za-z0-9_-]*(?:password|passwd|token|secret)=)"
                r"(?:'[^']*'|\"[^\"]*\"|[^\s]*)"), r"\1***"),
    (re.compile(r"(?i)(://[^/\s:@]*:)[^@\s]*@"), r"\1***@"),
)


class Refusal(Exception):
    """A failure the user must be told about: it carries the exit code and the message for it."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


class StopFlag:
    """The number of a stopping signal that has come: the handler writes it, the run acts on it."""

    def __init__(self):
        self._signum = 0

    def record(self, signum):
        """Mark that this signal has come; the run itself deals with it at a safe point."""
        self._signum = signum

    def taken(self):
        """The number of the stop that has come, or 0 when none has."""
        return self._signum


class Stopped(Exception):
    """A stopping signal arrived while a run was going on; it carries the signal number."""

    def __init__(self, signum):
        super().__init__(f"stopped by signal {signum}")
        self.signum = signum


class TimeoutReached(Exception):
    """The run reached its time limit."""

    def __init__(self, duration_text):
        super().__init__(f"time limit {duration_text}")
        self.duration_text = duration_text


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
usage: server-run [--settings FILE] [--dry-run] [--timeout DURATION] (--server NAME | NAME) COMMAND
       server-run [--settings FILE] [--dry-run] [--timeout DURATION] (--server NAME | NAME) --script FILE
       server-run [--settings FILE] [--dry-run] [--timeout DURATION] [--stdin] [--server NAME | NAME] --args PROGRAM [ARG...]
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
  --timeout DURATION  stop the run if it takes longer than this duration.
                    The duration is a number followed by 's', 'm' or 'h'
                    (e.g., 90s, 45m, 2h). Must be greater than 0.
  --dry-run         make every check a real run makes, then print the ssh
                    command and the log file that would be used, and
                    start nothing, make nothing and write nothing.
  --help            print this text and exit 0.

exit codes:
"""


def usage():
    """The whole text of --help: the usage, each argument and flag, and the exit codes."""
    return HELP_TOP + code_table()


def refuse(code, message) -> NoReturn:
    """Raise the one failure for this cause; reporting it and exiting happen at the top."""
    raise Refusal(code, message)


def explain(error):
    """The plain reason a call into the operating system or the codec failed."""
    return getattr(error, "strerror", None) or str(error)


def clean_line(line):
    """One line as a terminal would show it: carriage returns settled, escapes and controls gone."""
    line = line.rstrip("\r")
    if "\r" in line:
        line = line[line.rindex("\r") + 1:]
    line = OSC_PATTERN.sub("", line)
    line = CSI_PATTERN.sub("", line)
    return CONTROL_PATTERN.sub("", line)


def clean_lines(text):
    """Every line of this text, cleaned; a last empty line is not a line of its own."""
    lines = [clean_line(line) for line in text.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def mask(text):
    """This text with each secret in MASKS replaced; only the log and a dry run are masked."""
    for pattern, replacement in MASKS:
        text = pattern.sub(replacement, text)
    return text


def logged_lines(text):
    """The lines to log for this text: cleaned as a terminal shows them, then masked."""
    return [mask(line) for line in clean_lines(text)]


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


def read_option(argv, position, given):
    """Read one flag into the job's values; return the position of the word after it."""
    word = argv[position]
    if word == "--dry-run":
        given["dry_run"] = True
        return position + 1
    if word in ("--settings", "--script", "--server"):
        return option_with_file(argv, position, given, word)
    if word == "--timeout":
        return option_with_value(argv, position, given, word)
    refuse(EXIT_COMMAND_LINE,
           f"unknown flag {word}; a command that begins with '-' goes after '--', and "
           "'server-run --help' gives the usage")


def parse_arguments(argv):
    """The command line as a job's values: settings path, dry run, timeout, name, command, script,
    the words after --args (all of them: none is read as a flag) and --stdin."""
    given = {"settings": None, "dry_run": False, "help": False,
             "name": None, "command": None, "script": None,
             "args_words": None, "stdin": False, "server": None, "timeout": None}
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


def expand_path(text, base_folder, what):
    """A path from the settings file: '~' is home, a relative path is from the file's folder."""
    if not text:
        refuse(EXIT_SETTINGS, f"the settings file names no {what}; write a path after it")
    if BAD_PATH_PATTERN.search(text):
        refuse(EXIT_SETTINGS,
               f"the path {text!r} holds a character ssh would change the meaning of; write it "
               "without '%', a double quote or a control character")
    return os.path.normpath(os.path.join(base_folder, os.path.expanduser(text)))


def check_name(name):
    """Refuse a server name that could not be carried through the settings file and the log."""
    if not NAME_PATTERN.match(name):
        refuse(EXIT_SETTINGS,
               f"the server name {name!r} must be letters, digits, '.', '_' and '-', beginning "
               "with a letter or a digit")


def check_address(name, address):
    """Refuse an address that could not be sent to ssh."""
    if not ADDRESS_PATTERN.match(address):
        refuse(EXIT_SETTINGS,
               f"server {name}: address {address!r} must be letters, digits, '.', ':' and '-', "
               "beginning with a letter or a digit")


def check_user(name, user):
    """Refuse a user name that could not be sent to ssh."""
    if not USER_PATTERN.match(user):
        refuse(EXIT_SETTINGS,
               f"server {name}: user {user!r} must be letters, digits, '.', '_' and '-', beginning "
               "with a letter or '_'")


def check_port(name, port):
    """The port as a number, refused when it is not one ssh can be sent."""
    if not PORT_PATTERN.match(port) or not 1 <= int(port) <= MAX_PORT:
        refuse(EXIT_SETTINGS, f"server {name}: port {port!r} must be a whole number from 1 to "
                              f"{MAX_PORT}")
    return int(port)


def check_server(name, values, base_folder):
    """One server's settings, with the port a number and the key an absolute path."""
    missing = sorted(set(REQUIRED_SERVER_KEYS) - set(values))
    if missing:
        optional_keys = [k for k in SERVER_KEYS if k not in REQUIRED_SERVER_KEYS] + list(SHARED_SERVER_KEYS)
        allowed_list = ", ".join(optional_keys[:-1]) + " and " + optional_keys[-1]
        refuse(EXIT_SETTINGS,
               f"server {name} has no {', '.join(missing)}: a server needs address, user and key, "
               f"and may have {allowed_list}")
    check_address(name, values["address"])
    check_user(name, values["user"])
    return {"name": name, "address": values["address"], "user": values["user"],
            "port": check_port(name, values.get("port", str(DEFAULT_PORT))),
            "key": expand_path(values["key"], base_folder, "key")}


def read_server_section(parser, section, servers, base_folder):
    """One [server NAME] section, checked, added to the servers by name."""
    name = section[len("server "):]
    check_name(name)
    values = dict(parser.items(section))
    unknown = sorted(set(values) - set(ALLOWED_SERVER_KEYS))
    if unknown:
        refuse(EXIT_SETTINGS, f"server {name} has the key or keys {', '.join(unknown)}; a server "
                              f"may have only {', '.join(ALLOWED_SERVER_KEYS)}")
    servers[name] = check_server(name, values, base_folder)


def read_servers(parser, base_folder):
    """Every [server NAME] section of the settings file, checked, as servers by name."""
    servers = {}
    for section in parser.sections():
        if section == "project":
            continue
        if not section.startswith("server ") or not section[len("server "):]:
            refuse(EXIT_SETTINGS, f"the settings file has the section [{section}]; only "
                                  "[project] and [server NAME] are read")
        read_server_section(parser, section, servers, base_folder)
    return servers


def check_project_keys(values):
    """Refuse a [project] section that lacks one of its two keys or holds a third."""
    extra = sorted(set(values) - set(PROJECT_KEYS))
    missing = sorted(set(PROJECT_KEYS) - set(values))
    if not extra and not missing:
        return
    complaint = ""
    if missing:
        complaint += " it lacks " + ", ".join(missing)
    if extra:
        complaint += " it holds " + ", ".join(extra)
    refuse(EXIT_SETTINGS, "the [project] section must have exactly the keys "
           + " and ".join(PROJECT_KEYS) + ";" + complaint)


def read_project(parser, base_folder):
    """The [project] section: the log folder and the known_hosts file, both absolute."""
    if not parser.has_section("project"):
        refuse(EXIT_SETTINGS, "the settings file has no [project] section, which holds the log "
                              "folder and the known_hosts file")
    values = dict(parser.items("project"))
    check_project_keys(values)
    return {"log": expand_path(values["log"], base_folder, "log"),
            "known_hosts": expand_path(values["known_hosts"], base_folder, "known_hosts")}


class CaseKeepingParser(configparser.ConfigParser):
    """A parser that keeps the case the keys were written in, so that any other key is refused."""

    def optionxform(self, optionstr):  # noqa: V105 - vulture cannot see configparser calling it
        """The key exactly as it stands in the file."""
        return optionstr


def refuse_unreadable_settings(path, error):
    """The one message for a settings file that is not there, and the one for a file that is."""
    if isinstance(error, FileNotFoundError):
        refuse(EXIT_SETTINGS, f"there is no settings file at {path}; name the file to read with "
                              f"--settings, or set {SHARED_SETTINGS_VARIABLE} to it, or write one")
    refuse(EXIT_SETTINGS, f"the settings file {path} cannot be read ({explain(error)}); make it "
                          "readable, or name another file with --settings")


def read_ini(path):
    """The settings file parsed, or the one refusal that says why it cannot be read or parsed."""
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as error:
        refuse_unreadable_settings(path, error)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        refuse(EXIT_SETTINGS, f"the settings file {path} is not plain text ({explain(error)}); "
                              "write it as UTF-8 text")
    parser = CaseKeepingParser(interpolation=None, strict=True)
    try:
        parser.read_string(text, source=path)
    except configparser.Error as error:
        refuse(EXIT_SETTINGS, f"the settings file {path} is not in the form server-run reads "
                              f"({error}); write it as a [project] section and [server NAME] "
                              "sections of key = value lines")
    return parser


def read_settings(path):
    """The settings file as the project's settings and the servers, all paths absolute."""
    parser = read_ini(path)
    base_folder = os.path.dirname(os.path.abspath(path))
    return {"project": read_project(parser, base_folder),
            "servers": read_servers(parser, base_folder)}


def settings_path(given):
    """The settings file: the one named by --settings, else by the shared variable, else
    the default."""
    return given or os.environ.get(SHARED_SETTINGS_VARIABLE) or DEFAULT_SETTINGS


def choose_server(settings, name):
    """The server named, naming the servers there are when this one is not among them."""
    if name not in settings["servers"]:
        refuse(EXIT_SERVER,
               f"{name} is not a server in the settings file; the servers there are: "
               + ", ".join(sorted(settings["servers"]) or ["none"]))
    return settings["servers"][name]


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


def known_hosts_field(address, port):
    """The field a known_hosts line must hold for this server."""
    return f"[{address}]:{port}" if port != DEFAULT_PORT else address


def host_is_known(line, wanted):
    """Whether this known_hosts line names the wanted host in its first field."""
    fields = line.split()
    if not fields or line.lstrip().startswith("#") or fields[0][0] in "|@":
        return False
    return wanted in fields[0].split(",")


def check_known_hosts(known_hosts_path, address, port):
    """Refuse a server whose host key is not in the file, or a file that cannot be read."""
    wanted = known_hosts_field(address, port)
    try:
        with open(known_hosts_path, encoding="utf-8", errors="replace") as handle:
            lines = handle.read().split("\n")
    except OSError as error:
        refuse(EXIT_SERVER,
               f"the known_hosts file {known_hosts_path} cannot be read ({explain(error)}); make "
               "it readable, or name another one with known_hosts in the settings file")
    if not any(host_is_known(line, wanted) for line in lines):
        refuse(EXIT_SERVER,
               f"{address} is not in {known_hosts_path}; add its host key there, or name another "
               "known_hosts file with known_hosts in the settings file")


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


def build_ssh_arguments(server, command, known_hosts_path):
    """The whole ssh command, as it will be started, with no shell in between."""
    target = f"{server['user']}@{server['address']}"
    return ["ssh", "-F", "/dev/null", "-i", server["key"], "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{known_hosts_path}"',
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=6", "-p", str(server["port"]), "-T", "--",
            target, command]


def describe(server):
    """The server as the log names it."""
    return f"{server['name']} ({server['user']}@{server['address']}:{server['port']})"


def utc_day(day):
    """One UTC day as the name of its log file."""
    return day.strftime("%Y-%m-%d")


def log_path(project, day):
    """The log file of one UTC day."""
    return os.path.join(project["log"], f"{utc_day(day)}.log")


def make_log_folder(folder):
    """Make the log folder when it is not there, keeping other users out of it."""
    if os.path.isdir(folder):
        return
    try:
        os.makedirs(folder, LOG_FOLDER_MODE, exist_ok=True)
        os.chmod(folder, LOG_FOLDER_MODE)
    except OSError as error:
        refuse(EXIT_LOG, f"the log folder {folder} cannot be made ({explain(error)}); make it "
                         "writable, or name another log folder with log in the settings file")


def log_write_failure(path, reason):
    """The message for a log that cannot be written: the reason, and what to do about it."""
    return (f"the log {path} cannot be written ({reason}); make the log folder writable, "
            "or name another log folder with log in the settings file")


def open_log(path):
    """Today's log, open for appending only, with the modes that keep other users out."""
    make_log_folder(os.path.dirname(path))
    existed = os.path.exists(path)
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, LOG_FILE_MODE)
    except OSError as error:
        refuse(EXIT_LOG, log_write_failure(path, explain(error)))
    if not existed:
        os.chmod(path, LOG_FILE_MODE)
    return descriptor


def utf8_bytes(text):
    """These characters as UTF-8 bytes. A command line byte that was not UTF-8 is kept by the
    interpreter as a lone surrogate; here it becomes U+FFFD, as the task asks for text that cannot
    be decoded. The log must be valid UTF-8, so nothing else may reach the file."""
    return SURROGATE_PATTERN.sub("\ufffd", text).encode("utf-8", "replace")


def write_lines(descriptor, lines):
    """Whole lines only, in one write, so that two runs at once never cut into each other's."""
    data = utf8_bytes("\n".join(lines) + "\n")
    while data:
        data = data[os.write(descriptor, data):]


def new_entry_id():
    """Six hex digits, new for each entry."""
    return base64.b16encode(os.urandom(ENTRY_ID_LENGTH)).decode("ascii").lower()


def seconds_taken(started, clock):
    """The seconds since the run began, to one decimal place."""
    return f"{clock.monotonic() - started:.1f}"


class Clock:
    """The real clock: utc() for the time now, monotonic() for measuring."""

    def utc(self):
        return datetime.now(timezone.utc)

    def monotonic(self):
        return time.monotonic()


def process_is_running(pid):
    """Whether this process number still belongs to a live process."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stale_entries(lines):
    """The entries in these log lines that recorded no end and whose process number is gone."""
    started, ended = {}, set()
    for line in lines:
        header, end = HEADER_PATTERN.match(line), END_PATTERN.match(line)
        if header:
            started[header.group(1)] = int(header.group(2))
        elif end:
            ended.add(end.group(1))
    return sorted(entry for entry, pid in started.items()
                  if entry not in ended and not process_is_running(pid))


def mark_stale(path):
    """Mark, in this log file, each entry whose run was killed outright and recorded no end."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            stale = stale_entries(handle.read().split("\n"))
    except OSError:
        return
    if not stale:
        return
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_APPEND)
    except OSError:
        return
    with contextlib.suppress(OSError):
        write_lines(descriptor, [f"[{entry} unfinished: no end was recorded]" for entry in stale])
    os.close(descriptor)


def mark_unfinished_runs(project, today):
    """Mark the unfinished entries of today and yesterday: the days a killed run can start on."""
    for offset in DAYS_TO_MARK:
        path = log_path(project, today - timedelta(days=offset))
        if os.path.isfile(path):
            mark_stale(path)


def write_our_own(descriptor, data):
    """Put these bytes on our own standard output or error, ignoring a reader who has closed it."""
    with contextlib.suppress(OSError):
        while data:
            data = data[os.write(descriptor, data):]


def read_or_end(descriptor):
    """The next bytes on this pipe, or None when there will be no more of them."""
    try:
        return os.read(descriptor, READ_SIZE) or None
    except OSError:
        return None


def stop_ssh(process):
    """Stop the ssh process, so that nothing of the run is left running."""
    if process is not None and process.poll() is None:
        with contextlib.suppress(OSError):
            process.terminate()


def report_ssh_failure(job, reason_key):
    """Write the plain message for a specific ssh failure on standard error."""
    name = job["server"]["name"]
    address = job["server"]["address"]
    if reason_key == HOST_KEY_REASON:
        message = (f"the host key of server {name} does not match the one in known_hosts: the server "
                   "may have been replaced, or its address given to another machine. Check before trusting it; "
                   "server-run never changes known_hosts.")
    else:
        message = (f"cannot reach server {name} ({address}): it may be stopped, or its address "
                   "in the settings file out of date. server-run never starts a server.")
    report_failure(Refusal(EXIT_SSH_BROKEN, message))


def wait_for_process_end(process):
    """Wait for ssh to end; kill it if it does not end within 5 seconds."""
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def feed_script(process, data):
    """Hand the script to ssh and close the pipe; a broken pipe only means ssh has gone."""
    with contextlib.suppress(OSError):
        process.stdin.write(data)
    with contextlib.suppress(OSError):
        process.stdin.close()


def start_script_writer(process, data):
    """Write the script in a thread, so that neither ssh nor we can block the other."""
    threading.Thread(target=feed_script, args=(process, data), daemon=True).start()


class LineReader:
    """One output stream's bytes, kept until whole lines of them are there, decoded as they come."""

    def __init__(self):
        self.pending = b""
        self.decoder = codecs.getincrementaldecoder("utf-8")("replace")

    def feed(self, data):
        """The lines these bytes finished; what has no newline yet is kept for the next call."""
        self.pending += data
        cut = self.pending.rfind(b"\n")
        if cut < 0:
            return []
        whole, self.pending = self.pending[:cut + 1], self.pending[cut + 1:]
        return logged_lines(self.decoder.decode(whole))

    def last(self):
        """The last line, when the stream ended without a newline; nothing when it ended at one."""
        rest, self.pending = self.decoder.decode(self.pending, True), b""
        return logged_lines(rest)


class Log:
    """The log file of a run, open for appending whole lines only, and the reason it failed.

    A log that stops taking lines is not a failure of the run: the reason is kept here, said once
    at the end, and the log is left alone. Only refuse_if_failed can still turn it into a refusal,
    which is what a run that has not started ssh yet does (see Run.run).
    """

    def __init__(self, path, descriptor):
        self.path = path
        self.descriptor = descriptor
        self.failed = None

    def write(self, lines):
        """Append these whole lines, or keep the reason once when the log stops taking them."""
        if not lines or self.failed is not None:
            return
        try:
            write_lines(self.descriptor, lines)
        except OSError as error:
            self.failed = explain(error)

    def refuse_if_failed(self):
        """Refuse with the reason the log failed, while 124 still means ssh was never started."""
        if self.failed is not None:
            reason, self.failed = self.failed, None
            refuse(EXIT_LOG, log_write_failure(self.path, reason))

    def close(self):
        """Let go of the log file."""
        with contextlib.suppress(OSError):
            os.close(self.descriptor)


class Run:
    """One run: its log entry, the ssh process, and a stopping signal not yet dealt with."""

    def __init__(self, job, log, stop, clock):
        self.job = job
        self.log = log
        self.stop = stop
        self.clock = clock
        self.entry = new_entry_id()
        self.started = clock.monotonic()
        self.start_time = clock.utc().strftime("%Y-%m-%dT%H:%M:%SZ")
        self.process = None
        self.timeout_reached = False
        self.stderr_start = bytearray()   # the first SSH_REASON_ROOM bytes of stderr, where ssh says why it failed
        self.stderr_text = ""

    def log_lines(self, lines):
        """Append these whole lines of the entry."""
        self.log.write(lines)

    def log_in_blocks(self, prefix, lines):
        """Log these lines in blocks of whole lines, so a long command is not a write per line."""
        for start in range(0, len(lines), LOG_BLOCK):
            self.log_lines([f"{prefix} {line}" for line in lines[start:start + LOG_BLOCK]])

    def log_header(self):
        """The entry's first line, written before ssh is started."""
        server = describe(self.job["server"])
        self.log_lines([f"[{self.start_time} {self.entry} pid {os.getpid()}] {server}"])

    def log_command(self):
        """Log the command, or the script, one line for each of its lines."""
        if self.job["script"] is None:
            self.log_in_blocks(f"{self.entry}$", logged_lines(self.job["command"]))
            return
        self.log_lines([f"{self.entry}$ {SCRIPT_COMMAND}"])
        text = self.job["script"].decode("utf-8", "replace")
        self.log_in_blocks(f"{self.entry}>", logged_lines(text))

    def log_output(self, lines):
        """Log these lines of output, cleaned and masked by whoever read them."""
        self.log_in_blocks(f"{self.entry}|", lines)

    def log_exit(self, exit_code):
        """The entry's last line: the exit code, or the reason the entry is unfinished."""
        taken = seconds_taken(self.started, self.clock)
        if exit_code == EXIT_SSH_BROKEN:
            cause = self.ssh_failure_cause() or "connection failed or lost"
            reason = f"unfinished: {cause}, exit {EXIT_SSH_BROKEN}, {taken} s"
        elif self.timeout_reached:
            duration_text = self.job["given"]["timeout"]["text"]
            reason = f"unfinished: time limit {duration_text}, {taken} s"
        else:
            reason = f"exit {exit_code}, {taken} s"
        self.log_lines([f"[{self.entry} {reason}]"])

    def ssh_failure_cause(self):
        """Why ssh could not connect, from the line it wrote at the start of stderr; None if it did not say."""
        if SSH_HOST_KEY_LINE.search(self.stderr_text):
            return HOST_KEY_REASON
        if SSH_CANNOT_REACH_LINE.search(self.stderr_text):
            return CANNOT_REACH_REASON
        return None

    def log_signal(self, signum):
        """End the entry with the signal that stopped the run."""
        reason = f"unfinished: signal {signum}, {seconds_taken(self.started, self.clock)} s"
        self.log_lines([f"[{self.entry} {reason}]"])

    def start_ssh(self):
        """Start ssh: on its input the script, our own input (--stdin) or /dev/null; its two
        output streams on pipes."""
        script = self.job["script"]
        try:
            with open(os.devnull, "rb") as null:
                if script is not None:
                    source = subprocess.PIPE
                else:
                    source = None if self.job["use_stdin"] else null
                # No "with" on Popen itself: its __exit__ waits for ssh, and the run must go on
                # while ssh is running. The pipes are closed at the end of pass_through.
                self.process = subprocess.Popen(  # pylint: disable=consider-using-with
                    self.job["ssh_arguments"], stdin=source,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            refuse(EXIT_NO_SSH, f"{SSH_NAME} could not be started ({explain(error)}); check that "
                                "it is on PATH and can be run")
        if script is not None:
            start_script_writer(self.process, script)

    def stop_if_signalled(self):
        """Stop ssh when a stop has come, so waiting for its last output cannot go on for ever."""
        if self.stop.taken() and self.process.poll() is None:
            stop_ssh(self.process)

    def stop_and_ssh_has_gone(self):
        """Whether a stopped run may stop waiting for output: ssh has ended and nothing is ready."""
        return bool(self.stop.taken()) and self.process.poll() is not None

    def pass_through(self):
        """Copy ssh's output to our own streams and to the log as it arrives, then log the rest."""
        readers = [LineReader(), LineReader()]
        streams = [(self.process.stdout, 1, readers[0]), (self.process.stderr, 2, readers[1])]
        try:
            self.follow_both_streams(streams)
        finally:
            for stream, _our_own, _reader in streams:
                stream.close()
        for reader in readers:
            self.log_output(reader.last())
        self.stderr_text = bytes(self.stderr_start).decode("utf-8", "replace")

    def follow_both_streams(self, streams):
        """Read the two output streams until both have ended, copying and logging each chunk."""
        with selectors.DefaultSelector() as selector:
            watching = follow_streams(selector, streams)
            timeout_info = self.job["given"]["timeout"]
            deadline = self.started + timeout_info["seconds"] if timeout_info else None
            while watching:
                self.stop_if_signalled()
                ready = ready_streams(selector)
                for descriptor in ready:
                    self.take_one_chunk(watching, selector, descriptor)
                if not ready and self.stop_and_ssh_has_gone():
                    break
                if deadline is not None and self.clock.monotonic() >= deadline:
                    stop_ssh(self.process)
                    wait_for_process_end(self.process)
                    raise TimeoutReached(timeout_info["text"])

    def take_one_chunk(self, watching, selector, descriptor):
        """Copy one chunk of one stream, and stop watching that stream when it has ended."""
        our_own, reader = watching[descriptor]
        chunk = read_or_end(descriptor)
        if chunk is not None:
            write_our_own(our_own, chunk)
            self.log_output(reader.feed(chunk))
            if our_own == 2:
                self.stderr_start += chunk[:SSH_REASON_ROOM - len(self.stderr_start)]
            return
        watching.pop(descriptor)
        selector.unregister(descriptor)

    def run(self):
        """The run itself: log, start ssh, follow it, and return the code to exit with."""
        self.log_header()
        self.log.refuse_if_failed()   # before ssh is started, a log that cannot be written is 124
        check_signal(self)
        self.log_command()
        self.log.refuse_if_failed()
        check_signal(self)
        self.start_ssh()
        check_signal(self)
        try:
            self.pass_through()
            exit_code = wait_for_ssh(self)
            check_signal(self)
            self.log_exit(exit_code)
            cause = self.ssh_failure_cause() if exit_code == EXIT_SSH_BROKEN else None
            if cause:
                report_ssh_failure(self.job, cause)
            return exit_code
        except TimeoutReached as timeout:
            stop_ssh(self.process)
            self.timeout_reached = True
            self.log_exit(EXIT_TIMEOUT)
            report_failure(Refusal(EXIT_TIMEOUT,
                                   f"the run was stopped at its time limit of {timeout.duration_text}; "
                                   "the command may still be running on the server"))
            return EXIT_TIMEOUT


def follow_streams(selector, streams):
    """Watch these output streams for reading; the map from descriptor to what to do with it."""
    watching = {}
    for stream, our_own, reader in streams:
        selector.register(stream.fileno(), selectors.EVENT_READ)
        watching[stream.fileno()] = (our_own, reader)
    return watching


def ready_streams(selector):
    """The watched descriptors with bytes to read now; none when the short wait was interrupted."""
    try:
        return [key.fd for key, _events in selector.select(SELECT_TIMEOUT)]
    except OSError:
        return []


def install_signal_recorder(stop):
    """Record a stopping signal in the flag only; the main flow looks at the flag at safe points."""
    def record(signum, _frame):
        """Record the signal number; the frame is part of the signature and is not needed."""
        stop.record(signum)

    for signum in STOPPING_SIGNALS:
        signal.signal(signum, record)


def check_signal(run):
    """Act on a stop that has come: stop ssh, end the entry, and tell the top of the program."""
    signum = run.stop.taken()
    if signum:
        stop_ssh(run.process)
        run.log_signal(signum)
        raise Stopped(signum)


def exit_code_of(process):
    """The code to exit with: the command's own, or 128 + N when a signal ended it."""
    return process.returncode if process.returncode >= 0 else EXIT_BY_SIGNAL - process.returncode


def wait_for_ssh(run):
    """Wait for ssh to end, looking at the stop flag while it is still running."""
    while run.process.poll() is None:
        check_signal(run)
        time.sleep(POLL_INTERVAL)
    return exit_code_of(run.process)


def report_log_failure(log):
    """Say once, on standard error, that the log stopped taking lines; the run itself is kept."""
    if log.failed is not None:
        message = (f"the log {log.path} stopped taking lines once the run had started ({log.failed}); "
                   "the run went on, and its exit code is the command's own, but its log entry is incomplete. "
                   "Make the log folder writable, or name another log folder with log in the settings file")
        report_failure(Refusal(EXIT_LOG, message))


def run_job(job, log, stop, clock):
    """Do the run: mark unfinished entries, log this one, and return the code to exit with."""
    run = Run(job, log, stop, clock)
    mark_unfinished_runs(job["project"], clock.utc().date())
    try:
        return run.run()
    except Refusal:
        stop_ssh(run.process)   # a refusal part-way through a run must not leave ssh running
        raise
    finally:
        log.close()
        report_log_failure(log)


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
    settings = read_settings(settings_path(given["settings"]))
    name = resolve_name(settings, given)
    server = choose_server(settings, name)
    check_known_hosts(settings["project"]["known_hosts"], server["address"], server["port"])
    check_readable(server["key"], "key")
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
    return {"given": given, "project": settings["project"], "server": server, "command": command,
            "script_path": script_path, "script": script,
            "ssh_arguments": build_ssh_arguments(server, command,
                                                 settings["project"]["known_hosts"]),
            "use_stdin": given["stdin"]}


def dry_run_lines(job, clock):
    """The lines a dry run prints: the ssh command, the script it would send, and the log file."""
    arguments = list(job["ssh_arguments"])
    arguments[-1] = mask(arguments[-1])
    lines = ["would run: " + shlex.join(arguments)]
    if job["script_path"] is not None:
        lines.append(f"would send: {job['script_path']} ({len(job['script'])} bytes)")
    if job["use_stdin"]:
        lines.append("would pass on: standard input")
    lines.append("would log to: " + log_path(job["project"], clock.utc().date()))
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


def report_failure(failure):
    """The one place a failure is written: one plain message on standard error, and its code."""
    write_our_own(2, utf8_bytes(f"server-run: {failure.message}\n"))
    return failure.code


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
