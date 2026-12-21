"""A casual sandbox's set file, `/etc/card-sandbox/NAME.conf`, read as a pure function, and the systemd lines made from it.

A set file holds only `MEMORY=/run/NAME` (the memory disk, a server-boot mount) and one `ALLOW=PATH` line for each path that may be
written besides it. The sandbox's properties are fixed in code, so no file can weaken them. server-boot (a unit's lines) and card
(the `-p` words of a transient unit) both take them from `properties`."""
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

SET_FOLDER = Path("/etc/card-sandbox")


@dataclass
class SandboxSet:
    """A parsed set file: name, memory disk and allowed paths."""
    name: str
    memory: str
    allow: list


class SandboxSetError(Exception):
    """An error reading or parsing a sandbox set file."""

    def __init__(self, message):
        self.message = message
        super().__init__(message)


def valid_name(name):
    """True if name is 1-40 chars of a-z, 0-9, -, starting with letter/digit."""
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", name))


def parse_set(text, name):
    """Parse set file text into a SandboxSet, raising SandboxSetError on fault."""
    prefix = f"sandbox set {name}: "
    lines = text.splitlines()
    memory = None
    allow = []
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise SandboxSetError(f"{prefix}{name}.conf line {i}: not KEY=value: '{stripped}'")
        key_part, val_part = stripped.split("=", 1)
        key = key_part.strip()
        value = val_part.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key == "MEMORY":
            if memory is not None:
                raise SandboxSetError(f"{prefix}{name}.conf line {i}: MEMORY is given twice: a set has one memory disk")
            if not value:
                raise SandboxSetError(f"{prefix}{name}.conf line {i}: MEMORY is empty")
            if not re.fullmatch(r"/run/[a-z0-9_]+", value):
                raise SandboxSetError(f"{prefix}{name}.conf line {i}: MEMORY: '{value}' is not a memory disk: give /run/NAME, NAME of a-z, 0-9 and _")
            memory = value
        elif key == "ALLOW":
            if not value:
                raise SandboxSetError(f"{prefix}{name}.conf line {i}: ALLOW is empty")
            if not value.startswith("/") or any(c.isspace() for c in value) or any(c in "'\"$%\\" for c in value) or ".." in value.split("/") or value == "/":
                raise SandboxSetError(f"{prefix}{name}.conf line {i}: ALLOW: '{value}' is not a whole path: give one beginning /, with no space, quote, $, % or \\, no .. and not / itself")
            allow.append(value)
        else:
            raise SandboxSetError(f"{prefix}{name}.conf line {i}: unknown setting '{key}': a set has MEMORY and ALLOW")
    if memory is None:
        raise SandboxSetError(f"{prefix}{name}.conf has no MEMORY: a set needs one MEMORY line, the memory disk")
    return SandboxSet(name=name, memory=memory, allow=allow)


def properties(sset):
    """Return fixed systemd property lines plus ReadWritePaths from sset."""
    paths = [sset.memory] + sset.allow
    rw = "ReadWritePaths=" + " ".join(paths)
    return [
        "ProtectSystem=strict",
        "ProtectHome=read-only",
        "PrivateTmp=yes",
        "NoNewPrivileges=yes",
        "PrivateDevices=no",
        rw,
    ]


def read_set(name):
    """Read and parse the set file for name, validating name and file first."""
    if not valid_name(name):
        raise SandboxSetError(f"sandbox set {name}: not a set name: give 1 to 40 of a-z, 0-9 and -, beginning with a letter or digit")
    folder = SET_FOLDER
    path = folder / (name + ".conf")
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise SandboxSetError(f"sandbox set {name}: there is no file {folder}/{name}.conf: write one, with MEMORY=/run/NAME and an ALLOW=PATH line for each path that may be written besides")
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise SandboxSetError(f"sandbox set {name}: {name}.conf is a link, not a plain file: no set is read from it")
    if st.st_uid not in (0, os.getuid()) or (st.st_mode & 0o022):
        raise SandboxSetError(f"sandbox set {name}: {name}.conf can be written by others than the user running this: no set is read from it")
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise SandboxSetError(f"sandbox set {name}: {name}.conf is not text (UTF-8)")
    return parse_set(text, name)
