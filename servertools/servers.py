"""The settings file and the ssh line shared by the tools that reach a server from the Mac.

The settings file is in the form server-run's task gives: a [project] section with log and
known_hosts, and a [server NAME] section for each server, which may also name the server's card
command and the stop and state commands run here. No tool connects to a server that is not in it
and in its known_hosts (L1).
"""
import configparser
import os
import re
import shlex
import subprocess
from pathlib import Path

from servertools import drivemarks

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
NOT_FIRST = drivemarks.NOT_FIRST
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.:-]*")
USER = re.compile(r"[A-Za-z_][A-Za-z0-9._-]*")
BAD_PATH = re.compile(r'[%"\x00-\x1f\x7f]')
SERVER_KEYS = ("address", "user", "key", "port", "card", "stop", "state", "processes", "llama_swap",
               "aws_instance", "aws_region", "aws_secret", "nebius_instance", "nebius_project", "nebius_secret",
               "hourly_cost", "projects")
COMMAND_KEYS = ("card", "stop", "state", "processes", "llama_swap")
AWS_KEYS = ("aws_instance", "aws_region", "aws_secret", "hourly_cost")   # vmiao-server's; it checks them
NEBIUS_KEYS = ("nebius_instance", "nebius_project", "nebius_secret", "hourly_cost")   # ning-server's; it checks them


class ServerError(Exception):
    """A failure with a plain message for stderr and an exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


class SshNotStarted(Exception):
    """ssh itself could not be started, so the server was asked nothing: why, in words."""


def read_settings(path, program):
    """The project's settings: its log folder, known_hosts and servers, paths made whole."""
    path = Path(path)
    if not path.is_file():
        raise ServerError(f"{program}: there is no settings file {path}: give --settings FILE, or set "
                          "SERVER_TOOLS_SETTINGS to the file; to write one, see the README", 120)
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(path.read_text(encoding="utf-8"))
    except (configparser.Error, OSError, UnicodeDecodeError) as error:
        first = str(error).splitlines()[0]
        raise ServerError(f"{program}: {path} cannot be read as settings: {first}", 120) from None

    def wrong(problem):
        return ServerError(f"{program}: {path}: {problem}", 120)

    settings = {"path": path, "servers": {}, "default": None}
    for section in parser.sections():
        if section == "project":
            settings.update(read_project(parser[section], path.parent, wrong))
        elif section.startswith("server "):
            name = section[len("server "):]
            settings["servers"][name] = read_server(name, parser[section], path.parent, wrong)
        else:
            raise wrong(f"unknown section [{section}]: the sections are [project] and [server NAME]")
    if "log" not in settings:
        raise wrong("[project] needs log and known_hosts")

    check_default(settings, wrong)
    return settings


def check_default(settings, wrong):
    """Refuse a default that names no server in the file."""
    default_name = settings.get("default")
    if default_name is None:
        return
    server_names = sorted(settings["servers"].keys())
    if default_name not in settings["servers"]:
        if server_names:
            has_str = f"(it has: {', '.join(server_names)})"
        else:
            has_str = "(it has none)"
        raise wrong(f"[project] default '{default_name}' names no server in this file {has_str}")


def chosen_server(settings, given):
    """The name of the server a command uses: given when it is given; else the only server, when the
    file has exactly one; else the file's default; else None. It never raises."""
    if given is not None:
        return given

    servers_dict = settings.get("servers", {})
    if len(servers_dict) == 1:
        return next(iter(servers_dict.keys()))

    return settings.get("default")


def pick_server(settings, given, program, refused, code):
    """Return the server name if one is determined; otherwise raise refused with a message and code."""
    name = chosen_server(settings, given)
    if name is not None:
        return name

    servers_dict = settings.get("servers", {})
    if len(servers_dict) > 1:
        names = ", ".join(sorted(servers_dict.keys()))
        message = f"{program}: the settings file has more than one server: name one with --server ({names})"
    else:
        message = f"{program}: {settings['path']} names no server"

    raise refused(message, code)


def read_project(section, folder, wrong):
    """The [project] section: the log folder and known_hosts."""
    for key in section:
        if key not in ("log", "known_hosts", "default"):
            raise wrong(f"[project] has an unknown key '{key}': it has log and known_hosts")
    if not {"log", "known_hosts"} <= set(section):
        raise wrong("[project] needs log and known_hosts")

    result = {}
    for key in ("log", "known_hosts"):
        result[key] = whole_path(section[key], folder, "[project]", key, wrong)

    if "default" in section:
        result["default"] = section["default"]

    return result


def read_server(name, section, folder, wrong):
    """One [server NAME] section."""
    where = f"[server {name}]"
    if not NAME.fullmatch(name):
        raise wrong(f"{where}: a name is letters, digits, '.', '_' and '-', beginning with a "
                    "letter or digit")
    for key in section:
        if key not in SERVER_KEYS:
            raise wrong(f"{where} has an unknown key '{key}': a server may have "
                        f"{', '.join(SERVER_KEYS[:-1])} and {SERVER_KEYS[-1]}")
    if not {"address", "user", "key"} <= set(section):
        optional = [key for key in SERVER_KEYS if key not in ("address", "user", "key")]
        raise wrong(f"{where} needs address, user and key, and may have {', '.join(optional[:-1])} and "
                    f"{optional[-1]}")
    address, user = section["address"], section["user"]
    if not ADDRESS.fullmatch(address):
        raise wrong(f"{where} address '{address}': an address is letters, digits, '.', ':' and "
                    "'-', beginning with a letter or digit")
    if not USER.fullmatch(user):
        raise wrong(f"{where} user '{user}': a user is letters, digits, '.', '_' and '-', "
                    "beginning with a letter or '_'")
    port = section.get("port", "22")
    if not port.isdigit() or not 1 <= int(port) <= 65535:
        raise wrong(f"{where} port '{port}': a port is a number, 1 to 65535")
    server = {"address": address, "user": user, "port": int(port),
              "key": whole_path(section["key"], folder, where, "key", wrong)}
    for key in COMMAND_KEYS:
        server[key] = split_command(section[key], where, key, wrong) if key in section else None
    for key in AWS_KEYS + NEBIUS_KEYS[:3]:
        server[key] = section.get(key)
    server["projects"] = check_folder_key("projects", section.get("projects"), where, wrong,
                                          "under which each project has a folder of its own, such as /data/work") \
        if "projects" in section else None
    return server


def check_folder_key(key, value, where, wrong, suffix):
    """Check a folder key: absolute, no dots, no bad chars, not root. Returns stripped path."""
    if not value.strip():
        raise wrong(f"{where} {key} is empty: write a path after it")
    if BAD_PATH.search(value):
        raise wrong(f"{where} {key} '{value}': give an absolute folder on the server {suffix}")
    if not value.startswith("/"):
        raise wrong(f"{where} {key} '{value}': give an absolute folder on the server {suffix}")
    parts = value.split("/")
    if any(part in (".", "..") for part in parts):
        raise wrong(f"{where} {key} '{value}': give an absolute folder on the server {suffix}")
    stripped = value.rstrip("/")
    if not stripped or stripped == "/":
        raise wrong(f"{where} {key} '{value}': give an absolute folder on the server {suffix}")
    return stripped


def whole_path(value, folder, where, key, wrong):
    """A path from the settings: ~ is the home folder, a relative one is from the settings folder."""
    if not value.strip():   # else it would be the settings folder itself
        raise wrong(f"{where} {key} is empty: write a path after it")
    if BAD_PATH.search(value):
        raise wrong(f"{where} {key} '{value}': a path may not have %, \" or a control character "
                    "in it")
    return folder / Path(value).expanduser()


def split_command(value, where, key, wrong):
    """A command from the settings, split into words as a shell would, never run by one."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise wrong(f'{where} {key}: "{value}" cannot be split into words: {error}') from None


ONLY_OWN_LINES = ("server-run",)


def missing_lines(server):
    """The names of the lines a server lacks, in order."""
    missing = []
    if server.get("card") is None:
        missing.append("card")
    if server.get("projects") is None:
        missing.append("projects")
    keys = cloud_keys(server)
    if keys:
        missing += [k for k in keys if not server.get(k)]
    return missing


def cloud_keys(server):
    """The set of cloud lines the server has begun: Nebius's when it has a nebius_ line, else AWS's when it has any of
    AWS's (hourly_cost alone counts as AWS's, as it did before Nebius); None when it has neither."""
    if any(server.get(k) for k in NEBIUS_KEYS[:3]):
        return NEBIUS_KEYS
    if any(server.get(k) for k in AWS_KEYS):
        return AWS_KEYS
    return None


def check_whole(settings, name, program, server):
    """Refuse a server that lacks a line some step of server-tools needs."""
    if any(server.get(k) for k in AWS_KEYS[:3]) and any(server.get(k) for k in NEBIUS_KEYS[:3]):
        raise ServerError(f"{program}: {settings['path']}: [server {name}] has both aws_ and nebius_ lines: a server is "
                          "on AWS (vmiao-server) or on Nebius (ning-server), not both", 120)
    missing = missing_lines(server)
    if not missing:
        return
    first = missing[0]
    if first in ("card", "projects"):
        suffix = ("add one, such as card = /data/work/server-tools/current/card --dir /data/card-queue"
                  if first == "card" else "add one, such as projects = /data/work")
        msg = (f"{program}: {settings['path']}: [server {name}] has no {first} line: {suffix} "
               "(every step of server-tools needs it)")
        raise ServerError(msg, 120)
    keys = cloud_keys(server)
    present = next(k for k in keys if server.get(k))
    where = "AWS" if keys == AWS_KEYS else "Nebius"
    msg = (f"{program}: {settings['path']}: [server {name}] has {present} but no {first}: "
           f"a server on {where} needs {', '.join(keys[:-1])} and {keys[-1]}")
    raise ServerError(msg, 120)


def check_server(settings, name, program, need_all=True):
    """The server, if it may be reached: in the settings, in known_hosts, its key readable (L1)."""
    server = named_server(settings, name, program)
    if need_all and program not in ONLY_OWN_LINES:
        check_whole(settings, name, program, server)
    check_reach(settings, name, program)
    return server


def named_server(settings, name, program):
    """The server of this name in the settings. By itself it is no leave to connect to it: that is check_server's."""
    servers = settings["servers"]
    if name not in servers:
        raise ServerError(f"{program}: there is no server '{name}' in the settings file: it has "
                            f"{', '.join(sorted(servers))}", 121)
    return servers[name]


def check_reach(settings, name, program):
    """Refuse a server that has no line in known_hosts (121), or whose key cannot be read (122): nothing connects to it."""
    server, known_hosts = settings["servers"][name], settings["known_hosts"]
    try:
        lines = known_hosts.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as error:
        raise ServerError(f"{program}: {known_hosts} cannot be read ({error}): check the "
                            "known_hosts path in the settings file", 121) from None
    host = server["address"] if server["port"] == 22 else f"[{server['address']}]:{server['port']}"
    if not any(host in line.split()[0].split(",") for line in lines
               if line.strip() and line.lstrip()[0] not in "#|@"):
        raise ServerError(f"{program}: server {name} ({server['address']}) has no line in "
                            f"{known_hosts}: add its host key there first; {program} never adds "
                            "one", 121)
    try:
        with open(server["key"], "rb"):
            pass
    except OSError:
        raise ServerError(f"{program}: the key {server['key']} for server {name} cannot be "
                            "read: check the path in the settings file", 122) from None


def as_account(server, command):
    """This command as it is run by the account that the call names (--run-as), or as it is."""
    user = server.get("run_as")
    return f"sudo -n -u {shlex.quote(user)} -- sh -c {shlex.quote(command)}" if user else command


UNASKED = object()         # a server's `first` for a call that asks nothing: a value of its own, so that no list that came to be empty by a slip means the same


def unasked(server):
    """This server, for a call that need not ask for a private drive first: one that shows nothing of the work disk and does nothing to it. Who may say so is named in tests/tier1/test_asking_is_the_rule.py."""
    return dict(server, first=UNASKED)


def ssh_argv(settings, server, command):
    """ssh's arguments for one command on the server, as the server-run task gives them. Whoever calls, the question for a private drive (drivemarks) is run there with the command after it: it goes on to it, or ends with NOT_FIRST. Where the server has `first`, those words stand in its place: card-try's, which ask too, server-run's, or none (unasked)."""
    first = server.get("first")
    if first is None:
        first = drivemarks.beside_none()
    if not first:
        raise ValueError("no question for a private drive: servers.unasked is the only way to leave it out")
    if first is not UNASKED:
        command = remote([*first, "sh", "-c", command])
    command = as_account(server, command)
    return ["ssh", "-F", "/dev/null", "-i", str(server["key"]), "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{settings["known_hosts"]}"',
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=6", "-o", "ConnectTimeout=30",
            "-p", str(server["port"]), "-T", "--", f"{server['user']}@{server['address']}",
            command]


def run_ssh(argv, limit, **given):
    """The call that ssh_argv made (at the machine itself, sh or sudo), once it has ended, with what was said as text whatever bytes were in it; None if it ran past the limit (seconds). An SshNotStarted if the program cannot be started."""
    try:
        return subprocess.run(argv, capture_output=True, timeout=limit, encoding="utf-8", errors="replace", check=False, **given)
    except subprocess.TimeoutExpired:
        return None
    except OSError as error:
        raise SshNotStarted(f"{argv[0]} cannot be started ({error.strerror})") from None


def remote(parts):
    """A command for the server's shell, each part quoted so it arrives whole."""
    return " ".join(shlex.quote(part) for part in parts)


def card_folder(words):
    """card's folder on the server, from --dir in the words of the server's card line; None if they name none."""
    for word, after in zip(words, [*words[1:], None]):
        if word == "--dir":
            return after or None
        if word.startswith("--dir="):
            return word.partition("=")[2] or None
    return None


def run_as_problem(value):
    if isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_-]{0,30}", value):
        return None
    return "give 1 to 31 of a-z, 0-9, _ and -, beginning with a letter"



def settings_path(given):
    """The settings file: the one named on the command line, else SERVER_TOOLS_SETTINGS, else
    servers.conf in the working folder (Settled 21)."""
    return Path(given or os.environ.get("SERVER_TOOLS_SETTINGS") or "servers.conf").absolute()
