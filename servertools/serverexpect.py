"""The file of expected values server-setup accept compares a new machine with (--expect FILE): KEY=VALUE lines, the machine's own, never in
the code. PLAN.md, "server-setup accept"."""
import re


class ExpectError(Exception):
    """A line that cannot be read: its number and why, in words."""


_TABLE = {
    "PROCESSOR": ("processor", re.compile(r".+"), lambda m: m.group(0), None),
    "RELEASE": ("release", re.compile(r".+"), lambda m: m.group(0), None),
    "SECURE_BOOT": ("secure_boot", re.compile(r"(on|off)"), lambda m: m.group(1),
                    "is not on or off"),
    "DRIVER": ("driver", re.compile(r".+"), lambda m: m.group(0), None),
    "CUDA": ("cuda", re.compile(r"([0-9]+)\.([0-9]+)"), lambda m: (int(m[1]), int(m[2])),
             "is not a version such as 13.2"),
    "CARD": ("card", re.compile(r".+"), lambda m: m.group(0), None),
    "CARD_MEMORY": ("card_memory", re.compile(r"([0-9]+)G"), lambda m: int(m[1]),
                    "is not a size such as 250G"),
    "CARD_POWER": ("card_power", re.compile(r"([0-9]+)W"), lambda m: int(m[1]),
                   "is not a power such as 600W"),
    "MEMORY": ("memory", re.compile(r"([0-9]+)G"), lambda m: int(m[1]),
               "is not a size such as 250G"),
    "MODULES": ("modules", re.compile(r"([0-9]+)x([0-9]+)G"), lambda m: (int(m[1]), int(m[2])),
                "is not a number of modules and their size such as 4x64G"),
    "DISK": ("disk", re.compile(r"([0-9]+(?:\.[0-9]+)?)T\s+(.+)"), lambda m: (float(m[1]), m[2].strip()),
             "is not a size and a model such as 2T Example SSD"),
    "DISK_HOURS": ("disk_hours", re.compile(r"[0-9]+"), lambda m: int(m[0]),
                   "is not a number of hours such as 50")
}


def _read_line(line):
    """The key and its value made from the match; an ExpectError with the words only."""
    if "=" not in line:
        raise ExpectError(f"'{line}' is not KEY=VALUE")
    key_part, val_part = line.split("=", 1)
    key = key_part.strip()
    value = val_part.strip()
    if key not in _TABLE:
        known = ", ".join(list(_TABLE.keys())[:-1]) + " and DISK_HOURS"
        raise ExpectError(f"unknown key '{key}': it knows {known}")
    if not value:
        raise ExpectError(f"{key} has no value")
    _name, pattern, func, error = _TABLE[key]
    m = pattern.fullmatch(value)
    if not m:
        if error:
            raise ExpectError(f"{key}: '{value}' {error}")
        raise ExpectError(f"{key}: '{value}' is invalid")
    return key, func(m)


def read_expected(text):
    """The expected values in the file's text, by their names; an ExpectError for a wrong line."""
    result = {"disks": []}
    seen = set()
    lines = text.splitlines()
    for n, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        try:
            key, value = _read_line(stripped)
        except ExpectError as e:
            raise ExpectError(f"line {n}: {e}") from None
        if key == "DISK":
            result["disks"].append(value)
            continue
        if key in seen:
            raise ExpectError(f"line {n}: {key} is there twice")
        seen.add(key)
        result[_TABLE[key][0]] = value
    return result
