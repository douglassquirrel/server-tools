"""Tier 2: whose the folders are in which `server-boot add` makes the folder of a program's log, and gives it to the program's account (finding A1 of gardener's reading of the table of what runs as root, 25 December 2026; PLAN.md, Settled 278a). Whoever could
change /data/work could put a link in the project's place, and root gave the folder `boot` behind it away: for a link to /, the machine's own, with the kernel in it. So no link is followed, the folders on the way are root's or the program's account's,
and a `boot` that was there already is given to nobody: it is the account's, or the add is refused. The machine is that of test_server_boot.py, where everything is root's until a test says otherwise."""
import grp
import json
import os
import pwd

import pytest
from test_server_boot import machine, page, said
from test_server_boot_sandbox import machine as sandbox_machine
from test_server_boot_sandbox import sandboxed

from servertools import serverboot

__all__ = ["machine", "sandbox_machine"]
NOBODY = pwd.getpwnam("nobody")
WORK, WHO, BOOT = "data/work", "data/work/in-house-tools", "data/work/in-house-tools/boot"
OTHER = 4711                                      # an account's number that this machine has no name for
GROUP = grp.getgrgid(0).gr_name                   # root's group: wheel on a Mac
NOTHING = "; nothing was changed"
THERE = f"/{BOOT} is there already and belongs to {{}}, not to nobody, and is not given away with what is in it: look at that, then: sudo chown nobody: /{BOOT}"


def refused(machine, capfd, why):
    """Whether add, tried and for real, says this and changes nothing."""
    for dry_run in (True, False):
        assert serverboot.add(page(), dry_run) == 247
        assert capfd.readouterr() == ("", said("add", why + NOTHING))
    return not machine.unit().exists() and machine.given == [] and machine.calls() == []


def test_a_link_in_the_projects_place_is_not_followed_to_the_boot_behind_it(machine, capfd):
    """/data/work/WHO -> /: the folder boot there is the machine's own."""
    (machine.root / "boot").mkdir()
    (machine.root / WHO).rmdir()
    (machine.root / WHO).symlink_to(machine.root)
    assert refused(machine, capfd, f"/{WHO} is a link: no log is kept through one: take it away")


def test_a_link_in_the_place_of_the_work_folder_is_not_followed(machine, capfd):
    (machine.root / WORK).rename(machine.root / "data/elsewhere")
    (machine.root / WORK).symlink_to(machine.root / "data/elsewhere")
    assert refused(machine, capfd, f"/{WORK} is a link: no log is kept through one: take it away")


def test_a_work_folder_that_is_an_accounts_is_refused(machine, capfd):
    machine.owned(WORK, OTHER)
    assert refused(machine, capfd, f"/{WORK} can be changed by another account than root (4711 {GROUP} drwxr-xr-x), who could lead root elsewhere: sudo chown root:root /{WORK}; sudo chmod go-w /{WORK}")


def test_a_work_folder_that_others_may_write_in_is_refused(machine, capfd):
    (machine.root / WORK).chmod(0o757)
    assert refused(machine, capfd, f"/{WORK} can be changed by another account than root (root {GROUP} drwxr-xrwx), who could lead root elsewhere: sudo chown root:root /{WORK}; sudo chmod go-w /{WORK}")


@pytest.mark.xfail(strict=True, reason="waiting for the code")
@pytest.mark.parametrize("folder", ["data", WORK])
def test_a_folder_above_the_projects_that_roots_own_group_may_write_in_is_refused(machine, capfd, folder):
    """An access rule (setfacl) for another account shows as a right of root's own group; and whoever could change /data could put another folder in the place of /data/work (gardener's I1 and I2 of its reading of da5126d, 26 December 2026)."""
    (machine.root / folder).chmod(0o775)
    for dry_run in (True, False):
        assert serverboot.add(page(), dry_run) == 247
        err = capfd.readouterr().err
        assert err.startswith(said("add", f"/{folder} can be changed by another account than root (")[:-1]) and err.endswith(f" drwxrwxr-x), who could lead root elsewhere: sudo chown root:root /{folder}; sudo chmod go-w /{folder}{NOTHING}\n")
    assert machine.given == [] and not machine.unit().exists()


def test_a_projects_folder_of_a_third_account_is_refused(machine, capfd):
    machine.owned(WHO, OTHER)
    assert refused(machine, capfd, f"/{WHO} belongs to user 4711, and is neither root's nor nobody's, who runs this program: run it as user 4711, or give the folder to one of the two")


def test_a_projects_folder_of_the_programs_own_account_is_right(machine):
    machine.owned(WHO, NOBODY.pw_uid)
    assert serverboot.add(page(), False) == 0
    assert machine.given_to(BOOT) == [(NOBODY.pw_uid, NOBODY.pw_gid)]


@pytest.mark.parametrize(("owner", "whose"), [(0, "root"), (OTHER, "user 4711")])
def test_a_folder_boot_that_is_there_and_is_another_accounts_is_given_to_nobody(machine, capfd, owner, whose):
    machine.write(f"{BOOT}/vmlinuz", "the kernel\n")
    machine.owned(BOOT, owner)
    assert refused(machine, capfd, THERE.format(whose))


def test_an_empty_folder_boot_of_roots_is_given_as_one_just_made(machine):
    """Another add made it, and could not go on."""
    (machine.root / BOOT).mkdir()
    assert serverboot.add(page(), False) == 0
    assert machine.given_to(BOOT) == [(NOBODY.pw_uid, NOBODY.pw_gid)]


def test_a_folder_boot_that_is_there_and_is_the_programs_account_s_is_right(machine):
    (machine.root / BOOT).mkdir()
    machine.owned(BOOT, NOBODY.pw_uid)
    assert serverboot.add(page(), False) == 0


def test_a_folder_that_took_the_place_of_the_one_just_made_is_not_given_away(machine, capfd, monkeypatch):
    """The account owns the project's folder: between the making and the opening it moves another folder of root's there, one with something in it."""
    machine.owned(WHO, NOBODY.pw_uid)
    make = os.mkdir

    def and_filled(name, *args, dir_fd=None, **more):
        make(name, *args, dir_fd=dir_fd, **more)
        os.close(os.open(f"{name}/releases", os.O_CREAT | os.O_WRONLY, dir_fd=dir_fd))
    monkeypatch.setattr(os, "mkdir", and_filled)
    assert serverboot.add(page(), False) == 248
    assert capfd.readouterr() == ("", said("add", f"{THERE.format('root')}; the unit was taken back, so nothing is changed"))
    assert machine.given == [] and not machine.unit().exists()


def test_a_program_whose_log_is_in_memory_needs_none_of_these_folders(sandbox_machine):
    sandbox_machine.owned(WORK, OTHER)
    assert serverboot.add(sandboxed(), False) == 0


# Whose logs lie in the same folder (gardener's M1 and M3 of its reading of da5126d, 26 December 2026)

def neighbour(machine, *lines, name="keeper", **meta):
    """The unit of another program of the same WHO."""
    said_of_it = {"who": "in-house-tools", "name": name, "user": "root", "folder": "/", "program": ["/bin/true"], **meta}
    machine.write(f"etc/systemd/system/server-boot-in-house-tools.{name}.service", "\n".join([f"{serverboot.PREFIX}{json.dumps(said_of_it)}", "[Service]", *lines, ""]))


OWN_WHO = "give this program a --who of its own"


@pytest.mark.parametrize("there", [True, False])
def test_a_folder_boot_in_which_a_program_of_another_accounts_keeps_its_log_is_given_to_nobody(machine, capfd, there):
    """Its owner could put a link in the place of that log, which root opens at that program's next start: and the line that gave the folder away was ours."""
    neighbour(machine)
    if there:
        machine.write(f"{BOOT}/keeper.log", "root's\n")
    assert refused(machine, capfd, f"in-house-tools/keeper runs as root and keeps its log in /{BOOT} too, and whoever is given that folder could lead that log elsewhere: {OWN_WHO}")


def test_a_program_of_the_same_account_in_the_same_folder_is_no_hindrance(machine):
    neighbour(machine, user="nobody")
    assert serverboot.add(page(), False) == 0


def test_a_program_of_another_accounts_whose_log_is_in_memory_is_no_hindrance(machine):
    neighbour(machine, sandbox="casual", memory="/run/casual")
    assert serverboot.add(page(), False) == 0


def test_a_program_whose_own_log_is_in_memory_is_not_asked_who_else_is_there(sandbox_machine):
    neighbour(sandbox_machine)
    assert serverboot.add(sandboxed(), False) == 0


def test_a_unit_that_cannot_be_read_counts_as_anothers(machine, capfd):
    neighbour(machine)
    machine.write("etc/systemd/system/server-boot-in-house-tools.keeper.service", "[Service]\n")
    assert refused(machine, capfd, f"as whom in-house-tools/keeper runs cannot be read, and it may keep its log in /{BOOT} too, where whoever is given that folder could lead it elsewhere: {OWN_WHO}, or take that unit away first")


def test_a_program_of_an_older_release_whose_log_systemd_opens_as_root_is_to_go_first(machine, capfd):
    neighbour(machine, f"StandardOutput=append:/{BOOT}/keeper.log", user="nobody")
    assert refused(machine, capfd, f"in-house-tools/keeper is of an older release, which has its log in /{BOOT} opened as root, and whoever is given that folder could lead that log elsewhere: remove it as well, then add both again")


@pytest.mark.parametrize("wrong", ["another file", "a second name", "a link", "another account's", "open to others"])
def test_a_folder_boot_of_roots_with_more_in_it_than_roots_own_logs_is_still_given_to_nobody(machine, capfd, wrong):
    log = machine.write(f"{BOOT}/page.log", "an older line\n")
    if wrong == "another file":
        machine.write(f"{BOOT}/vmlinuz", "the kernel\n")
    elif wrong == "a second name":
        os.link(log, machine.root / "etc/also.log")
    elif wrong == "a link":
        (machine.root / BOOT / "other.log").symlink_to(log)
    elif wrong == "another account's":
        machine.owned(f"{BOOT}/page.log", OTHER)
    else:
        (machine.root / BOOT).chmod(0o777)
    assert refused(machine, capfd, THERE.format("root"))
