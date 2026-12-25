"""which-drive on Linux: the disks that hang on a USB device, by /sys, with that device's own serial number: lsblk may give the one of the disk inside the case, which a Mac does not show. PLAN.md, "which-drive"."""
import json
from pathlib import Path

from servertools.whichdrivebase import CannotRead, Drive, ask, not_expected, plain

SYS = Path("/sys")
SCHEMES = {"gpt": "GUID", "dos": "MBR", None: "none"}
SECTOR = 512             # /sys gives a disk's size in these, whatever the disk's own are


def _word(place, name):
    """What a file of /sys says; "" if it is not there."""
    try:
        return plain((place / name).read_text(encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        return ""


def _label(row):
    return plain(row["label"]) + (" (encrypted)" if row["fstype"] == "crypto_LUKS" else "")


def _drive(disk, size, device):
    try:
        rows = json.loads(ask("lsblk", "-J", "-o", "PATH,PTTYPE,FSTYPE,LABEL", f"/dev/{disk}"))["blockdevices"]      # the disk, then each thing on it
        scheme, volumes = rows[0]["pttype"], [_label(row) for row in rows if row["label"]]
    except (ValueError, LookupError, TypeError):
        raise not_expected("lsblk") from None
    maker = " ".join(word for word in (_word(device, "manufacturer"), _word(device, "product")) if word)
    return Drive(disk, size, maker, _word(device, "serial"), SCHEMES.get(scheme, plain(scheme)), volumes)


def drives():
    """The drives on USB; a card reader with no card in it is none."""
    found = []
    try:
        for block in sorted((SYS / "block").iterdir()):
            place = block.resolve()
            device = next((above for above in place.parents if (above / "idVendor").exists()), None)
            size = int(_word(place, "size") or 0) * SECTOR if device else 0
            if size:
                found.append(_drive(block.name, size, device))
    except OSError as error:
        raise CannotRead(f"{error.filename}: {error.strerror}") from None
    return found
