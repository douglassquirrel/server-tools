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
from pathlib import Path

NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9.:-]*")
USER = re.compile(r"[A-Za-z_][A-Za-z0-9._-]*")
BAD_PATH = re.compile(r'[%"\x00-\x1f\x7f]')
SERVER_KEYS = ("address", "user", "key", "port", "card", "stop", "state", "processes",
               "aws_instance", "aws_region", "aws_secret", "hourly_cost", "install", "projects")
COMMAND_KEYS = ("card", "stop", "state", "processes")
AWS_KEYS = ("aws_instance", "aws_region", "aws_secret", "hourly_cost")   # aws-server's; it checks them


class ServerError(Exception):
    """A failure with a plain message for stderr and an exit code."""

    def __init__(self, message, code):
        super().__init__(message)
        self.message = message
        self.code = code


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

    settings = {"servers": {}}
    owners = {}
    for section in parser.sections():
        if section == "project":
            settings.update(read_project(parser[section], path.parent, wrong))
        elif section.startswith("server "):
            name = section[len("server "):]
            settings["servers"][name] = read_server(name, parser[section], path.parent, wrong)
        elif section.startswith("owners "):
            name = section[len("owners "):]
            owners[name] = read_owners(name, parser[section], wrong)
        else:
            raise wrong(f"unknown section [{section}]: the sections are [project], [server NAME] and "
                        "[owners NAME]")
    for name, server in settings["servers"].items():
        server["owners"] = owners.get(name, {})
    for name in owners:
        if name not in settings["servers"]:
            raise wrong(f"[owners {name}] names no server in this file: add [server {name}] first")
    if "log" not in settings:
        raise wrong("[project] needs log and known_hosts")
    return settings


def read_owners(name, section, wrong):
    """The [owners SERVER] section: a dict of project to list of folders."""
    where = f"[owners {name}]"
    result = {}
    for key in section:
        if not NAME.fullmatch(key):
            raise wrong(f"{where} '{key}': a project's name is letters, digits, '.', '_' and '-', "
                        "beginning with a letter or digit")
        value = section[key]
        if not value.strip():
            raise wrong(f"{where} {key} names no folder: write its folders after it")
        try:
            words = shlex.split(value)
        except ValueError as error:
            raise wrong(f'{where} {key}: "{value}" cannot be split into words: {error}') from None
        result[key] = [check_owner_folder(word, where, key, wrong) for word in words]
    return result


def check_owner_folder(folder, where, key, wrong):
    """Check one owner folder: absolute, no dots, no bad chars, not root."""
    stripped = folder.rstrip("/")
    if (not stripped.startswith("/") or any(part in (".", "..") for part in stripped.split("/"))
            or BAD_PATH.search(stripped)):
        raise wrong(f"{where} {key}: '{folder}' is not an absolute folder below / on the server "
                    "(no . or .. part, no %, \" or control character)")
    return stripped


def read_project(section, folder, wrong):
    """The [project] section: the log folder and known_hosts."""
    for key in section:
        if key not in ("log", "known_hosts"):
            raise wrong(f"[project] has an unknown key '{key}': it has log and known_hosts")
    if set(section) != {"log", "known_hosts"}:
        raise wrong("[project] needs log and known_hosts")
    return {key: whole_path(section[key], folder, "[project]", key, wrong) for key in section}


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
    for key in AWS_KEYS:
        server[key] = section.get(key)
    server["install"] = check_folder_key("install", section.get("install"), where, wrong,
                                         "that is server-tools' own, such as /data/work/server-tools") \
        if "install" in section else None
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


def check_server(settings, name, program):
    """The server, if it may be reached: in the settings, in known_hosts, its key readable (L1)."""
    servers = settings["servers"]
    if name not in servers:
        raise ServerError(f"{program}: there is no server '{name}' in the settings file: it has "
                            f"{', '.join(sorted(servers))}", 121)
    server = servers[name]
    known_hosts = settings["known_hosts"]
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
    return server


def ssh_argv(settings, server, command):
    """ssh's arguments for one command on the server, as the server-run task gives them."""
    return ["ssh", "-F", "/dev/null", "-i", str(server["key"]), "-o", "IdentitiesOnly=yes",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", f'UserKnownHostsFile="{settings["known_hosts"]}"',
            "-o", "GlobalKnownHostsFile=/dev/null", "-o", "ServerAliveInterval=30",
            "-o", "ServerAliveCountMax=6", "-o", "ConnectTimeout=30",
            "-p", str(server["port"]), "-T", "--", f"{server['user']}@{server['address']}",
            command]


def remote(parts):
    """A command for the server's shell, each part quoted so it arrives whole."""
    return " ".join(shlex.quote(part) for part in parts)



def settings_path(given):
    """The settings file: the one named on the command line, else SERVER_TOOLS_SETTINGS, else
    servers.conf in the working folder (Settled 21)."""
    return Path(given or os.environ.get("SERVER_TOOLS_SETTINGS") or "servers.conf").absolute()
