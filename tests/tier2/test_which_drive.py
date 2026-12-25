"""Tier 2: which-drive (PLAN.md, "which-drive"; qiang's Request 42): what each external drive is, before anything is erased. The programs are stand-ins (tests/stubs/drives), in the form that macOS 27's give;
/sys is a folder. Every serial number, name and drive here is invented."""
import datetime
import json
import os
import plistlib
import subprocess
import sys

import pytest
from conftest import STUBS

NETAC, SSK = "NX55Q0AB12", "SK77Z9CD34"
LIST = f"{NETAC} | NETAC | the recordings | no\n{SSK} | SSK | nothing that is needed | yes, Ana, 2026-12-24 | 256.0 GB | one piece\n"
GB = 1_000_000_000
READS = {"diskutil list -plist external physical", "diskutil list -plist external", "ioreg -a -l -r -c IOUSBHostDevice"}


def usb(disk, size, serial, vendor="SSK", product="Storage", keys=("USB Vendor Name", "USB Product Name", "USB Serial Number")):
    """A USB device as ioreg gives it: the disk lies some way under it."""
    device = {"IOObjectClass": "IOUSBHostDevice", "idVendor": 1256}
    device.update({key: value for key, value in zip(keys, (vendor, product, serial)) if value is not None})
    media = {"IOObjectClass": "IOMedia", "BSD Name": disk, "Whole": True, "Size": size, "IORegistryEntryChildren": [{"IOObjectClass": "IOMedia", "BSD Name": f"{disk}s1", "Whole": False, "Size": size - 1}]}
    return {**device, "IORegistryEntryChildren": [{"IOObjectClass": "IOUSBHostInterface", "idVendor": 1256, "bInterfaceNumber": 0, "IORegistryEntryChildren": [{"IOObjectClass": "IOBlockStorageDriver", "IORegistryEntryChildren": [media]}]}]}


class Mac:
    """The drives that are plugged in, and the answers of diskutil and ioreg that follow from them."""

    def __init__(self, folder):
        self.folder, self.disks, self.made_disks, self.devices = folder, [], [], []
        self.list = folder / "drives.list"
        self.list.write_text(LIST, encoding="utf-8")
        self.write()

    def plug(self, disk, size, serial, volumes=("STICK",), scheme="GUID_partition_scheme", **more):
        parts = [{"DeviceIdentifier": f"{disk}s{number}", "Content": "Microsoft Basic Data", "Size": 1, **({"VolumeName": name} if name else {})} for number, name in enumerate(volumes, 1)]
        self.disks.append({"DeviceIdentifier": disk, "Content": scheme, "Size": size, "Partitions": parts})
        self.devices.append(usb(disk, size, serial, **more))
        self.write()

    def write(self):
        def put(name, whole):
            (self.folder / name).write_bytes(plistlib.dumps({"AllDisksAndPartitions": whole, "WholeDisks": [disk["DeviceIdentifier"] for disk in whole]}, fmt=plistlib.FMT_BINARY))   # a form that may hold control characters
        put("diskutil_list_-plist_external_physical", self.disks)
        put("diskutil_list_-plist_external", self.disks + self.made_disks)
        (self.folder / "ioreg_-a_-l_-r_-c_IOUSBHostDevice").write_bytes(plistlib.dumps(self.devices, fmt=plistlib.FMT_BINARY) if self.devices else b"")

    def fails(self, name, code, words):
        (self.folder / f"{name}.code").write_text(f"{code}\n", encoding="utf-8")
        (self.folder / f"{name}.err").write_text(words, encoding="utf-8")

    def calls(self):
        path = self.folder / "calls"
        return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


@pytest.fixture
def mac(tmp_path, monkeypatch):
    folder = tmp_path / "drives"
    folder.mkdir()
    monkeypatch.setenv("DRIVES_TEST_DIR", str(folder))
    monkeypatch.setenv("PATH", f"{STUBS / 'drives'}:/bin")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(sys, "platform", "darwin")
    return Mac(folder)


def which(place, *args, code=0):
    """The command with the test's list: its lines, after its exit code was looked at."""
    from servertools import whichdrive
    assert whichdrive.main(["--list", str(place.list), *args]) == code


def lines(capfd):
    out, err = capfd.readouterr()
    assert err == ""
    return out.splitlines()


# The three answers

def test_a_drive_that_is_not_to_be_erased_and_all_that_is_said_of_it(mac, capfd):
    mac.plug("disk4", 500_107_862_016, NETAC, volumes=("EFI", "Z Slim"), vendor="Netac", product="MobileDataStar")
    which(mac)
    assert lines(capfd) == ["which-drive: 1 external drive is plugged in", "", "disk4: Netac MobileDataStar, 500.1 GB", f"  serial number of the USB device: {NETAC}", "  serial number of the disk itself: not known: a Mac does not show it", "  partitions: GUID; volumes: EFI, Z Slim",
                            "  NETAC: holds the recordings: do not erase"]


def test_a_drive_that_may_be_erased_and_who_said_so_when(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    which(mac)
    assert lines(capfd)[-1] == "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)"


def test_a_drive_that_is_not_in_the_list(mac, capfd):
    mac.plug("disk4", 256 * GB, "FK00P1EF56", vendor="SSK", volumes=("SSK",))        # its maker and its volume's name are the ones of a drive that may be erased
    which(mac, code=1)
    assert lines(capfd)[-1] == "  not known: do not erase (its serial number is not in the list)"


def test_a_new_volume_name_changes_nothing(mac, capfd):
    mac.plug("disk4", 500 * GB, NETAC, volumes=("SSK",), vendor="SSK")
    which(mac)
    assert lines(capfd)[-1] == "  NETAC: holds the recordings: do not erase"


def test_no_external_drive(mac, capfd):
    which(mac)
    assert lines(capfd) == ["which-drive: no external drive is plugged in"]


# More than one

def test_two_of_one_size_each_have_their_own_line_and_all_but_one_are_to_come_out_first(mac, capfd):
    mac.plug("disk4", 256 * GB, NETAC)
    mac.plug("disk5", 256 * GB, SSK)
    which(mac)
    said = lines(capfd)
    assert said[0] == "which-drive: 2 external drives are plugged in: before anything is erased, take out all but the one that is meant"
    assert [line for line in said if "erase" in line][1:] == ["  NETAC: holds the recordings: do not erase", "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24), once it is the only one plugged in"]
    assert said.index("disk4: SSK Storage, 256.0 GB") < said.index("  NETAC: holds the recordings: do not erase") < said.index("disk5: SSK Storage, 256.0 GB")


def test_two_drives_that_give_the_same_serial_number_are_both_not_known(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.plug("disk5", 500 * GB, SSK)
    which(mac, code=1)
    assert [line for line in lines(capfd) if "erase" in line][1:] == ["  not known: do not erase (another drive that is plugged in gives the same serial number)"] * 2


def test_one_usb_device_with_two_disks_is_two_drives_with_one_number(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.plug("disk5", 500 * GB, None)
    two = mac.devices.pop()["IORegistryEntryChildren"]
    mac.devices[0]["IORegistryEntryChildren"] += two
    mac.write()
    which(mac, code=1)
    assert sum("gives the same serial number" in line for line in lines(capfd)) == 2


# No serial number to go by

@pytest.mark.parametrize("serial, shown, why", [
    (None, "none", "it gives no serial number"), ("", "none", "it gives no serial number"), ("   ", "none", "it gives no serial number"),
    ("000000000000", "000000000000", "its serial number is one that many drives give")])
def test_a_drive_with_no_number_of_its_own(mac, capfd, serial, shown, why):
    mac.list.write_text(f"{LIST}000000000000 | CHEAP | nothing | yes, Ana, 2026-12-24\n", encoding="utf-8")
    mac.plug("disk4", 256 * GB, serial)
    which(mac, code=1)
    said = lines(capfd)
    assert f"  serial number of the USB device: {shown}" in said and said[-1] == f"  not known: do not erase ({why})"


def test_a_disk_that_no_usb_device_holds_has_no_number_and_its_maker_is_not_known(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.devices.clear()                  # in a card reader of the Mac's own, or on Thunderbolt: ioreg then prints nothing at all
    mac.write()
    which(mac, code=1)
    said = lines(capfd)
    assert "disk4: maker not known, 256.0 GB" in said and said[-1] == "  not known: do not erase (it gives no serial number)"


def test_a_drive_changed_for_another_while_it_looked_is_not_known(mac, capfd):
    mac.plug("disk4", 500 * GB, None)
    mac.devices[:] = [usb("disk4", 256 * GB, SSK)]          # ioreg, asked a moment later, has another drive under the same name
    mac.write()
    which(mac, code=1)
    assert lines(capfd)[-1] == "  not known: do not erase (it gives no serial number)"


def test_spaces_round_a_serial_number_are_no_part_of_it(mac, capfd):
    mac.plug("disk4", 256 * GB, f"  {SSK} ")
    which(mac)
    assert lines(capfd)[-1] == "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)"


def test_a_number_in_other_letters_is_another_number(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK.lower())
    which(mac, code=1)
    assert lines(capfd)[-1] == "  not known: do not erase (its serial number is not in the list)"


def test_the_kernels_other_names_for_the_same_things_are_read_too(mac, capfd):
    mac.plug("disk4", 500 * GB, NETAC, vendor="Netac", product="Disk", keys=("kUSBVendorString", "kUSBProductString", "kUSBSerialNumberString"))
    which(mac)
    said = lines(capfd)
    assert "disk4: Netac Disk, 500.0 GB" in said and said[-1] == "  NETAC: holds the recordings: do not erase"


def test_a_drive_behind_a_hub_has_its_own_number_and_not_the_hubs(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.devices[:] = [{"IOObjectClass": "IOUSBHostDevice", "idVendor": 1, "USB Serial Number": NETAC, "IORegistryEntryChildren": [{"IOObjectClass": "AppleUSB30HubPort", "IORegistryEntryChildren": mac.devices[:]}]}]
    mac.write()
    which(mac)
    assert lines(capfd)[-1] == "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)"


def test_a_drive_with_no_number_behind_a_hub_does_not_take_the_hubs(mac, capfd):
    mac.plug("disk4", 256 * GB, None)
    mac.devices[:] = [{"IOObjectClass": "IOUSBHostDevice", "idVendor": 1, "USB Serial Number": SSK, "IORegistryEntryChildren": mac.devices[:]}]
    mac.write()
    which(mac, code=1)
    assert lines(capfd)[-1] == "  not known: do not erase (it gives no serial number)"


# What is said of a drive

def test_apfs_volumes_are_found_on_the_disk_that_is_made_for_them(mac, capfd):
    mac.plug("disk4", 500 * GB, NETAC, volumes=("EFI", None))
    mac.made_disks = [{"DeviceIdentifier": "disk6", "Content": "Apple_APFS_Container", "Size": 1, "Partitions": [], "APFSPhysicalStores": [{"DeviceIdentifier": "disk4s2"}], "APFSVolumes": [{"VolumeName": "films"}, {"VolumeName": "it's more"}]},
                      {"DeviceIdentifier": "disk7", "Content": "Apple_APFS_Container", "Size": 1, "Partitions": [], "APFSPhysicalStores": [{"DeviceIdentifier": "disk44s2"}], "APFSVolumes": [{"VolumeName": "an image's"}]}]
    mac.write()
    which(mac)
    assert "  partitions: GUID; volumes: EFI, films, it's more" in lines(capfd)


@pytest.mark.parametrize("scheme, volumes, words", [("FDisk_partition_scheme", ("STICK",), "partitions: MBR; volumes: STICK"), ("", (), "partitions: none; volumes: none that can be read here"),
                                                    ("GUID_partition_scheme", (None,), "partitions: GUID; volumes: none that can be read here"), ("Apple_partition_scheme", ("OLD",), "partitions: Apple_partition_scheme; volumes: OLD")])
def test_the_scheme_and_the_volumes(mac, capfd, scheme, volumes, words):
    mac.plug("disk4", 500 * GB, NETAC, scheme=scheme, volumes=volumes)
    which(mac)
    assert f"  {words}" in lines(capfd)


def test_what_a_drive_says_of_itself_cannot_move_the_cursor(mac, capfd):
    mac.plug("disk4", 256 * GB, "FK00P1\x1b[2KEF", vendor="Bad\x1b[1A\r", product="Disk\n  SSK: may be erased", volumes=("a\x07b\nc",))
    which(mac, code=1)
    said = lines(capfd)
    assert said[2:] == ["disk4: Bad[1A Disk  SSK: may be erased, 256.0 GB", "  serial number of the USB device: FK00P1[2KEF", "  serial number of the disk itself: not known: a Mac does not show it", "  partitions: GUID; volumes: abc", "  not known: do not erase (its serial number is not in the list)"]


# The list

def test_with_no_list_every_drive_is_not_known_and_it_says_why(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.list.unlink()
    which(mac, code=1)
    assert lines(capfd)[-1] == f"  not known: do not erase (the list {mac.list} cannot be read: No such file or directory)"


def test_with_one_bad_line_in_the_list_every_drive_is_not_known(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.list.write_text(LIST + "FK00P1EF56 | FIKWOT\n", encoding="utf-8")
    which(mac, code=1)
    assert lines(capfd)[-1] == f"  not known: do not erase (the list {mac.list} cannot be used: line 3: it has 2 parts, not 4 or 6)"


def test_a_list_that_is_no_text(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    mac.list.write_bytes(LIST.encode() + b"\xff\xfe\n")
    which(mac, code=1)
    assert lines(capfd)[-1] == f"  not known: do not erase (the list {mac.list} cannot be used: it is not plain text)"


def test_a_faulty_list_is_said_with_no_drive_in_too(mac, capfd):
    mac.list.write_text("FK00P1EF56 | FIKWOT\n", encoding="utf-8")
    which(mac, code=1)
    assert lines(capfd) == ["which-drive: no external drive is plugged in", f"which-drive: the list {mac.list} cannot be used: line 1: it has 2 parts, not 4 or 6"]


def test_the_lists_own_place_when_none_is_given(mac, capfd):
    from servertools import whichdrive
    mac.plug("disk4", 256 * GB, SSK)
    home = mac.folder.parent / "home"
    home.mkdir()
    (home / ".which-drive.list").write_text(LIST, encoding="utf-8")
    assert whichdrive.main([]) == 0
    assert lines(capfd)[-1] == "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)"


# It only reads

def test_only_the_three_reading_calls_are_made_and_the_list_is_as_it_was(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    before = {path.name: path.read_bytes() for path in mac.folder.iterdir()}
    which(mac)
    assert set(mac.calls()) == READS and len(mac.calls()) == 3
    assert {path.name: path.read_bytes() for path in mac.folder.iterdir() if path.name != "calls"} == before


# When it cannot look

@pytest.mark.parametrize("name", ["diskutil", "ioreg"])
def test_a_program_that_fails_is_said_and_nothing_is_said_of_any_drive(mac, capfd, name):
    mac.plug("disk4", 256 * GB, SSK)
    mac.fails(name, 1, "it said no\nand no more\n")
    which(mac, code=3)
    assert capfd.readouterr() == ("", f"which-drive: the drives cannot be read ({name}: exit 1: and no more): do not erase anything\n")


def test_an_answer_that_is_no_plist(mac, capfd):
    (mac.folder / "diskutil_list_-plist_external_physical").write_text("hello", encoding="utf-8")
    which(mac, code=3)
    assert capfd.readouterr() == ("", "which-drive: the drives cannot be read (diskutil: its answer is not in the form expected): do not erase anything\n")


def test_a_program_that_is_not_there(mac, capfd, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")
    which(mac, code=3)
    assert capfd.readouterr() == ("", "which-drive: the drives cannot be read (diskutil: not on this machine): do not erase anything\n")


# On Linux

class Linux:
    """/sys as Linux has it: a block device is a link into the tree of devices, below the USB device that it hangs on."""

    def __init__(self, folder):
        self.folder, self.sys, self.list = folder, folder / "sys", folder / "drives.list"
        (self.sys / "block").mkdir(parents=True)
        self.list.write_text(LIST, encoding="utf-8")

    def plug(self, disk, size, serial=None, vendor="SSK", product="Storage", on_usb=True, answer=None, own=None):
        port = self.sys / "devices" / "pci0" / ("usb2" if on_usb else "nvme") / f"at-{disk}"
        place = port / "2-1:1.0" / "host0" / "block" / disk
        place.mkdir(parents=True)
        if own is not None:                 # what the kernel keeps of the disk's own number: four bytes before it, the last two its length
            (place / "device").mkdir()
            (place / "device" / "vpd_pg80").write_bytes(own if isinstance(own, bytes) else b"\0\x80\0" + bytes([len(own)]) + own.encode())
        (place / "size").write_text(f"{size // 512}\n", encoding="utf-8")
        if on_usb:
            for name, value in (("idVendor", "04e8"), ("manufacturer", vendor), ("product", product), ("serial", serial)):
                if value is not None:
                    (port / name).write_text(f"{value}\n", encoding="utf-8")
        os.symlink(place, self.sys / "block" / disk)
        rows = answer or [{"path": f"/dev/{disk}", "pttype": "gpt", "fstype": None, "label": None}, {"path": f"/dev/{disk}1", "pttype": "gpt", "fstype": "exfat", "label": "STICK"},
                          {"path": f"/dev/{disk}2", "pttype": "gpt", "fstype": "crypto_LUKS", "label": "c07"}]        # one after another, as util-linux 2.41.3 prints them
        (self.folder / f"lsblk_-J_-l_-o_PATH,PTTYPE,FSTYPE,LABEL_{disk}").write_text(json.dumps({"blockdevices": rows}), encoding="utf-8")


@pytest.fixture
def linux(tmp_path, monkeypatch):
    folder = tmp_path / "machine"
    folder.mkdir()
    monkeypatch.setenv("DRIVES_TEST_DIR", str(folder))
    monkeypatch.setenv("PATH", f"{STUBS / 'drives'}:/bin")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("servertools.whichdrivelinux.SYS", folder / "sys")
    return Linux(folder)


def test_on_linux_the_usb_devices_own_number_counts(linux, capfd):
    linux.plug("sda", 500_107_862_016, NETAC, vendor="Netac", product="MobileDataStar")
    linux.plug("nvme0n1", 2000 * GB, on_usb=False)                    # the machine's own disk is no external drive
    which(linux)
    assert lines(capfd) == ["which-drive: 1 external drive is plugged in", "", "sda: Netac MobileDataStar, 500.1 GB", f"  serial number of the USB device: {NETAC}", "  serial number of the disk itself: not known: Linux did not read it", "  partitions: GUID; volumes: STICK, c07 (encrypted)",
                            "  NETAC: holds the recordings: do not erase"]


def test_on_linux_a_drive_encrypted_whole_and_one_with_nothing_on_it(linux, capfd):
    linux.plug("sda", 256 * GB, SSK, answer=[{"path": "/dev/sda", "pttype": None, "fstype": "crypto_LUKS", "label": "b01"}])
    linux.plug("sdb", 256 * GB, NETAC, answer=[{"path": "/dev/sdb", "pttype": "dos", "fstype": None, "label": None}])
    which(linux, code=1)                       # b01 is a backup's name
    said = lines(capfd)
    assert "  partitions: none; volumes: b01 (encrypted)" in said and "  partitions: MBR; volumes: none that can be read here" in said


def test_on_linux_with_no_serial_number_and_no_maker(linux, capfd):
    linux.plug("sda", 256 * GB, vendor=None, product=None)
    which(linux, code=1)
    said = lines(capfd)
    assert "sda: maker not known, 256.0 GB" in said and said[-1] == "  not known: do not erase (it gives no serial number)"


def test_on_linux_an_empty_card_reader_is_no_drive(linux, capfd):
    linux.plug("sda", 0, SSK)
    which(linux)
    assert lines(capfd) == ["which-drive: no external drive is plugged in"]


def test_on_linux_a_failing_lsblk_is_said(linux, capfd):
    linux.plug("sda", 256 * GB, SSK)
    (linux.folder / "lsblk.code").write_text("32\n", encoding="utf-8")
    (linux.folder / "lsblk.err").write_text("lsblk: /dev/sda: not a block device\n", encoding="utf-8")
    which(linux, code=3)
    assert capfd.readouterr().err == "which-drive: the drives cannot be read (lsblk: exit 32: lsblk: /dev/sda: not a block device): do not erase anything\n"


@pytest.mark.parametrize("answer", ["hello", "{}", '{"blockdevices": []}', '{"blockdevices": [{"path": "/dev/sda", "pttype": "gpt", "fstype": null, "label": null, "children": []}]}', '{"blockdevices": [{"path": "/dev/sda"}]}', "[]"])
def test_on_linux_an_answer_in_another_form_is_said(linux, capfd, answer):
    linux.plug("sda", 256 * GB, SSK)
    (linux.folder / "lsblk_-J_-l_-o_PATH,PTTYPE,FSTYPE,LABEL_sda").write_text(answer, encoding="utf-8")
    which(linux, code=3)
    assert capfd.readouterr().err == "which-drive: the drives cannot be read (lsblk: its answer is not in the form expected): do not erase anything\n"


def test_on_linux_with_no_sys(linux, capfd, monkeypatch):
    monkeypatch.setattr("servertools.whichdrivelinux.SYS", linux.folder / "nowhere")
    which(linux, code=3)
    assert capfd.readouterr().err == f"which-drive: the drives cannot be read ({linux.folder / 'nowhere' / 'block'}: No such file or directory): do not erase anything\n"


@pytest.mark.parametrize("raised, words", [(subprocess.TimeoutExpired("diskutil", 60), "no answer in 60 seconds"), (PermissionError(13, "Permission denied"), "Permission denied")])
def test_a_program_that_does_not_answer_or_cannot_be_started(mac, capfd, monkeypatch, raised, words):
    def run(*_args, **_more):
        raise raised
    monkeypatch.setattr("servertools.whichdrivebase.subprocess.run", run)
    which(mac, code=3)
    assert capfd.readouterr().err == f"which-drive: the drives cannot be read (diskutil: {words}): do not erase anything\n"


def test_a_mac_answer_that_lacks_a_part(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK)
    del mac.disks[0]["Size"]
    mac.write()
    which(mac, code=3)
    assert capfd.readouterr().err == "which-drive: the drives cannot be read (diskutil or ioreg: its answer is not in the form expected): do not erase anything\n"


# The command

def test_the_help_and_a_shortened_flag(capfd):
    from servertools import whichdrive
    with pytest.raises(SystemExit) as ended:
        whichdrive.main(["--help"])
    out = " ".join(capfd.readouterr().out.split())
    assert ended.value.code == 0 and "It only reads" in out and "exit codes: 0 every drive is known, or none is plugged in 1 a drive is not known, or the list cannot be used 2 bad arguments 3 the drives cannot be read" in out
    with pytest.raises(SystemExit) as ended:
        whichdrive.main(["--lis", "x"])
    assert ended.value.code == 2 and "unrecognized arguments: --lis" in capfd.readouterr().err


def test_the_command_itself(mac):
    mac.plug("disk4", 256 * GB, SSK)
    done = subprocess.run([sys.executable, str(STUBS.parent.parent / "which-drive"), "--list", str(mac.list)], capture_output=True, text=True, check=False)
    assert (done.returncode, done.stderr) == (0, "") and done.stdout.endswith("\n  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)\n")


def test_the_date_of_today_is_the_real_one():
    from servertools import whichdrive
    assert whichdrive.today() == datetime.date.today()


# Whose number it is (gardener's Request 46): the USB device's may be a dock's or a case's, whatever disk is in it. The list says that a drive is in one piece, and how big; the machine can only refuse

YES = f"{SSK} | SSK | nothing that is needed | yes, Ana, 2026-12-24"
NOT = "  not known: do not erase "


def test_a_yes_without_the_size_and_one_piece_is_none(mac, capfd):
    mac.list.write_text(f"{YES}\n", encoding="utf-8")
    mac.plug("disk4", 256 * GB, SSK)
    which(mac, code=1)
    assert lines(capfd)[-1] == NOT + "(the list says yes, but not the drive's size and that it is in one piece)"


def test_a_dock_listed_with_a_yes_and_two_disks_one_after_the_other(mac, capfd):
    mac.list.write_text(f"{YES}\n", encoding="utf-8")
    for size in (256, 500):
        mac.disks, mac.devices = [], []
        mac.plug("disk4", size * GB, SSK, vendor="ORICO", product="Storage")
        which(mac, code=1)
        assert "may be erased" not in " ".join(lines(capfd))


@pytest.mark.parametrize("line", [YES, f"{SSK} | SSK | the recordings | no"])
def test_another_size_than_the_listed_one_is_another_disk(mac, capfd, line):
    mac.list.write_text(f"{line} | 256.0 GB | one piece\n", encoding="utf-8")
    mac.plug("disk4", 256_100_000_000, SSK)
    which(mac, code=1)
    assert lines(capfd)[-1] == NOT + "(this one has 256.1 GB, the list says 256.0 GB: another disk is in it, or the list is wrong)"


@pytest.mark.parametrize("vendor, product", [("Generic", "USB3.0 Card Reader"), ("ORICO", "Docking Station"), ("SABRENT", "SATA Bridge"), ("UGREEN", "NVMe Enclosure"), ("StarTech", "usb ADAPTER")])
def test_a_drive_that_calls_itself_a_reader_a_dock_or_a_case_is_never_to_be_erased(mac, capfd, vendor, product):
    mac.plug("disk4", 256 * GB, SSK, vendor=vendor, product=product)
    which(mac, code=1)
    assert lines(capfd)[-1] == NOT + "(by its name it is a dock, a reader or a case, whatever the list says)"


@pytest.mark.parametrize("name", ["c07", "I01", "b012"])
def test_a_volume_with_a_private_drives_name_takes_the_yes_away(mac, capfd, name):
    mac.plug("disk4", 256 * GB, SSK, volumes=("EFI", name))
    which(mac, code=1)
    assert lines(capfd)[-1] == NOT + f"(a volume on it is named {name}, as a private drive or a backup is)"


PLAIN = [{"path": "/dev/sda", "pttype": "gpt", "fstype": None, "label": None}, {"path": "/dev/sda1", "pttype": "gpt", "fstype": "exfat", "label": "STICK"}]


@pytest.mark.parametrize("own, said", [(None, "not known: Linux did not read it"), (b"", "it gives none"), ("", "it gives none"), (SSK, SSK), (f"  {SSK}0000", f"{SSK}0000")])
def test_on_linux_the_disks_own_number_is_said_and_none_or_the_same_is_no_hindrance(linux, capfd, own, said):
    linux.plug("sda", 256 * GB, SSK, answer=PLAIN, own=own)
    which(linux)
    heard = lines(capfd)
    assert f"  serial number of the disk itself: {said}" in heard and heard[-1] == "  SSK: may be erased (the list says: one piece, 256.0 GB; Ana, 2026-12-24)"


def test_on_linux_a_disk_with_another_number_than_the_usb_device_is_a_disk_in_a_case(linux, capfd):
    linux.plug("sda", 256 * GB, SSK, answer=PLAIN, own="WD-WX11A22B3344")
    which(linux, code=1)
    assert lines(capfd)[-1] == NOT + "(the disk itself gives another serial number than the USB device: it is in a dock or a case)"


def test_on_linux_an_encrypted_private_drive_takes_the_yes_away(linux, capfd):
    linux.plug("sda", 256 * GB, SSK)                  # with c07 on it
    which(linux, code=1)
    assert lines(capfd)[-1] == NOT + "(a volume on it is named c07, as a private drive or a backup is)"


def test_the_help_says_whose_number_it_is_and_what_one_piece_means(capfd):
    from servertools import whichdrive
    with pytest.raises(SystemExit):
        whichdrive.main(["--help"])
    out = " ".join(capfd.readouterr().out.split())
    assert "The serial number is the USB device's: for a dock, a card reader or a case it is not the disk's" in out
    assert "one piece: not a dock, a card reader or a case that opens, however seldom it is opened" in out


# Something on the drive that cannot be read here: a private drive shows on a Mac as a disk with nothing on it

UNREAD = "(something on it cannot be read here, or nothing is on it: on a Mac a private drive looks like that)"


@pytest.mark.parametrize("scheme, volumes", [("", ()), ("GUID_partition_scheme", ("EFI", None)), ("GUID_partition_scheme", ())])
def test_on_a_mac_what_cannot_be_read_takes_the_yes_away(mac, capfd, scheme, volumes):
    mac.plug("disk4", 256 * GB, SSK, scheme=scheme, volumes=volumes)
    which(mac, code=1)
    assert lines(capfd)[-1] == NOT + UNREAD


def test_on_a_mac_apfs_volumes_with_names_are_read(mac, capfd):
    mac.plug("disk4", 256 * GB, SSK, volumes=("EFI", None))
    mac.made_disks = [{"DeviceIdentifier": "disk6", "Content": "Apple_APFS_Container", "Size": 1, "Partitions": [], "APFSPhysicalStores": [{"DeviceIdentifier": "disk4s2"}], "APFSVolumes": [{"VolumeName": "films"}]}]
    mac.write()
    which(mac)
    assert "SSK: may be erased" in lines(capfd)[-1]


@pytest.mark.parametrize("label", [None, "vault"])
def test_on_linux_anything_encrypted_takes_the_yes_away(linux, capfd, label):
    linux.plug("sda", 256 * GB, SSK, answer=[{"path": "/dev/sda", "pttype": None, "fstype": "crypto_LUKS", "label": label}])
    which(linux, code=1)
    assert lines(capfd)[-1] == NOT + "(something on it is encrypted)"


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("rows, why", [
    ([{"path": "/dev/sda", "pttype": "gpt", "fstype": None, "label": None}, {"path": "/dev/sda1", "pttype": "gpt", "fstype": "BitLocker", "label": None}], "something on it is encrypted"),
    ([{"path": "/dev/sda", "pttype": "gpt", "fstype": None, "label": None}, {"path": "/dev/sda1", "pttype": "gpt", "fstype": None, "label": None}], "Linux cannot tell what is on it, or nothing is"),
    ([{"path": "/dev/sda", "pttype": "dos", "fstype": None, "label": None}], "Linux cannot tell what is on it, or nothing is"),
    ([{"path": "/dev/sda", "pttype": None, "fstype": None, "label": None}], "Linux cannot tell what is on it, or nothing is"),
])
def test_on_linux_what_is_encrypted_in_another_way_or_has_no_kind_takes_the_yes_away(linux, capfd, rows, why):
    linux.plug("sda", 256 * GB, SSK, answer=rows)
    which(linux, code=1)
    assert lines(capfd)[-1] == NOT + f"({why})"
