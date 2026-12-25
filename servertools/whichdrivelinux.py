"""which-drive on Linux: the disks that hang on a USB device, by /sys, with that device's serial number and, where the disk gives one, the disk's own. PLAN.md, "which-drive"."""
import json
from pathlib import Path

from servertools.whichdrivebase import ENCRYPTED, CannotRead, Drive, ask, not_expected, plain

SYS = Path("/sys")
SCHEMES = {"gpt": "GUID", "dos": "MBR", None: "none"}
ENCRYPTED_KINDS = ("crypto_LUKS", "BitLocker")
SECTOR = 512             # /sys gives a disk's size in these, whatever the disk's own are


def _word(place, name):
    """What a file of /sys says; "" if it is not there."""
    try:
        return plain((place / name).read_text(encoding="utf-8", errors="replace"))
    except FileNotFoundError:
        return ""


def _own_number(place):
    """The disk's own serial number, as the kernel read it from the disk (page 80 of its product data: a head of four bytes, then the number); "" if it gives none, None if the kernel did not read that page, as with many cases. Not lsblk's, which is the USB device's then."""
    try:
        page = (place / "device" / "vpd_pg80").read_bytes()
    except FileNotFoundError:
        return None
    return plain(page[4:4 + int.from_bytes(page[2:4], "big")].decode("ascii", "replace"))


def _label(row):
    return plain(row["label"]) + (ENCRYPTED if row["fstype"] in ENCRYPTED_KINDS else "")


def _unread(rows):
    """Why something may be on a disk that is not among its volumes, in words; None if all is read. rows: the disk, then each thing on it."""
    if any(row["fstype"] in ENCRYPTED_KINDS for row in rows):
        return "something on it is encrypted"
    if any(not row["fstype"] for row in rows[1:] or rows):
        return "Linux cannot tell what is on it, or nothing is"
    return None


def _drive(disk, size, device, own):
    try:
        rows = json.loads(ask("lsblk", "-J", "-l", "-o", "PATH,PTTYPE,FSTYPE,LABEL", f"/dev/{disk}"))["blockdevices"]      # the disk, then each thing on it
        scheme, volumes = rows[0]["pttype"], [_label(row) for row in rows if row["label"]]
        unread = _unread(rows)
        if any("children" in row for row in rows):
            raise LookupError
    except (ValueError, LookupError, TypeError):
        raise not_expected("lsblk") from None
    maker = " ".join(word for word in (_word(device, "manufacturer"), _word(device, "product")) if word)
    return Drive(disk, size, maker, _word(device, "serial"), SCHEMES.get(scheme, plain(scheme)), volumes, own, unread)


def drives():
    """The drives on USB; a card reader with no card in it is none."""
    found = []
    try:
        for block in sorted((SYS / "block").iterdir()):
            place = block.resolve()
            device = next((above for above in place.parents if (above / "idVendor").exists()), None)
            size = int(_word(place, "size") or 0) * SECTOR if device else 0
            if size:
                found.append(_drive(block.name, size, device, _own_number(place)))
    except OSError as error:
        raise CannotRead(f"{error.filename}: {error.strerror}") from None
    return found
