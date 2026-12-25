"""which-drive on a Mac: the external drives as diskutil lists them, each with the maker and serial number of the USB device that ioreg shows it under. PLAN.md, "which-drive"."""
import plistlib
import xml.parsers.expat

from servertools.whichdrivebase import Drive, ask, not_expected, plain

SCHEMES = {"GUID_partition_scheme": "GUID", "FDisk_partition_scheme": "MBR", "": "none"}
UNREAD = "something on it cannot be read here, or nothing is on it: on a Mac a private drive looks like that"
MAKER, PRODUCT = ("USB Vendor Name", "kUSBVendorString"), ("USB Product Name", "kUSBProductString")
SERIAL = ("USB Serial Number", "kUSBSerialNumberString")


def _plist(*words):
    """The property list that a program prints; [] if it prints nothing, as ioreg does when nothing matches."""
    answer = ask(*words)
    if not answer.strip():
        return []
    try:
        return plistlib.loads(answer)
    except (plistlib.InvalidFileException, xml.parsers.expat.ExpatError, ValueError):
        raise not_expected(words[0]) from None


def _first(node, keys):
    return next((plain(node[key]) for key in keys if plain(node.get(key))), "")


def _is_usb_device(node):
    """Whether this is a USB device, a hub included, and not one of a device's interfaces. In doubt it is one: a drive then loses the number of what it hangs on, and never takes it."""
    return node.get("IOObjectClass") in ("IOUSBHostDevice", "IOUSBDevice") or ("idVendor" in node and "bInterfaceNumber" not in node)


def _under_usb(nodes, device=None):
    """Each whole disk with the USB device nearest above it: (disk's name, size, device)."""
    for node in nodes:
        nearest = node if _is_usb_device(node) else device
        if nearest is not None and node.get("Whole") is True and "BSD Name" in node:
            yield node["BSD Name"], node.get("Size"), nearest
        yield from _under_usb(node.get("IORegistryEntryChildren", ()), nearest)


def _volumes(disk, others):
    """The names of the volumes on a disk; APFS ones are on a disk made for them, which names the partition that they are on."""
    parts = {part["DeviceIdentifier"] for part in disk.get("Partitions", ())} | {disk["DeviceIdentifier"]}
    names = [disk.get("VolumeName"), *(part.get("VolumeName") for part in disk.get("Partitions", ()))]
    for other in others:
        if any(store["DeviceIdentifier"] in parts for store in other.get("APFSPhysicalStores", ())):
            names += [volume.get("VolumeName") for volume in other.get("APFSVolumes", ())]
    return [plain(name) for name in names if plain(name)]


def _all_read(disk, others):
    """Whether each partition has a name here, or holds an APFS container, and there is one at all: a private drive, encrypted as a whole, shows as a disk with nothing on it."""
    held = {store["DeviceIdentifier"] for other in others for store in other.get("APFSPhysicalStores", ())}
    parts = disk.get("Partitions", ())
    return bool(parts or plain(disk.get("VolumeName"))) and all(plain(part.get("VolumeName")) or part["DeviceIdentifier"] in held for part in parts)


def drives():
    """The external drives, disk images not among them."""
    try:
        disks = _plist("diskutil", "list", "-plist", "external", "physical")["AllDisksAndPartitions"]
        others = _plist("diskutil", "list", "-plist", "external")["AllDisksAndPartitions"]
        held = {(name, size): device for name, size, device in _under_usb(_plist("ioreg", "-a", "-l", "-r", "-c", "IOUSBHostDevice"))}
        found = []
        for disk in disks:
            device = held.get((disk["DeviceIdentifier"], disk["Size"]), {})      # by its size too: a drive may have been changed for another since diskutil looked
            maker = " ".join(word for word in (_first(device, MAKER), _first(device, PRODUCT)) if word)
            scheme = plain(disk.get("Content"))
            found.append(Drive(disk["DeviceIdentifier"], disk["Size"], maker, _first(device, SERIAL), SCHEMES.get(scheme, scheme), _volumes(disk, others), unread=None if _all_read(disk, others) else UNREAD))
        return found
    except (KeyError, TypeError, AttributeError):
        raise not_expected("diskutil or ioreg") from None
