"""What accept's burn-in reads while it runs: the memory left, the temperatures, the graphics card, a disk's health. Reads only. PLAN.md,
"server-setup accept --burn-in"."""
import json
import re
from pathlib import Path

# The last is how many degrees the card is from its highest working temperature: 58 at 27 C on an RTX PRO 6000 (driver 595), so 85 C.
CARD = ["--query-gpu=power.draw,temperature.gpu,power.limit,temperature.gpu.tlimit", "--format=csv,noheader,nounits"]


def _memory(root, name):
    """This line of the machine's /proc/meminfo, in KiB; None if the machine does not say."""
    try:
        text = (Path(root) / "proc/meminfo").read_text(encoding="utf-8")
    except OSError:
        return None
    found = re.search(rf"^{name}:\s+(\d+) kB", text, re.MULTILINE)
    return int(found[1]) if found else None


def available(root=Path("/")):
    """The memory a program could still have, in MiB; None if the machine does not say."""
    free = _memory(root, "MemAvailable")
    return None if free is None else free // 1024


def unwritten(root=Path("/")):
    """What waits in memory to be written, to any disk, in bytes; None if the machine does not say."""
    parts = [_memory(root, name) for name in ("Dirty", "Writeback")]          # given to no disk yet; being taken by one
    return None if None in parts else sum(parts) * 1024


def _number(text, kind=float):
    try:
        return kind(text)
    except (TypeError, ValueError):
        return None


def temperatures(root=Path("/")):
    """The hottest of each kind of sensor, in whole degrees: {"k10temp": 72, "nvme": 45}."""
    hottest = {}
    for folder in sorted((Path(root) / "sys/class/hwmon").glob("hwmon*")):
        try:
            name = (folder / "name").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        for file in folder.glob("temp*_input"):
            try:
                value = _number(file.read_text(encoding="utf-8").strip(), int)
            except OSError:
                continue
            if value is not None:
                hottest[name] = max(hottest.get(name, -1000), round(value / 1000))
    return hottest


def read_card(text):
    """nvidia-smi's line for CARD: its power, temperature, power limit and degrees left; None if no card answers."""
    parts = [part.strip() for part in (text.splitlines() or [""])[0].split(",")]
    if len(parts) != 4:
        return None
    return {"power": _number(parts[0]), "temperature": _number(parts[1], int), "limit": _number(parts[2]),
            "left": _number(parts[3], int)}


def read_smart(text):
    """A disk's health from `smartctl -j -H -A`: its verdict, hours on and media errors (each None if not said); None if it says none."""
    try:
        facts = json.loads(text)
    except ValueError:
        return None
    if not isinstance(facts, dict) or not isinstance(facts.get("smart_status"), dict):
        return None
    return {"passed": facts["smart_status"].get("passed"), "hours": (facts.get("power_on_time") or {}).get("hours"),
            "media_errors": (facts.get("nvme_smart_health_information_log") or {}).get("media_errors")}
