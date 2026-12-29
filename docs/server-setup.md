# server-setup

*This is the `server-setup` section of the [README](../README.md), moved here to keep the README short.*

```
server-setup [--settings FILE] [--server NAME] inspect
server-setup [--settings FILE] [--server NAME] check [--card TEXT]
server-setup [--settings FILE] [--server NAME] baseline --out FOLDER
server-setup [--settings FILE] [--server NAME] hold status
server-setup [--settings FILE] [--server NAME] hold on|off [--dry-run]
server-setup [--settings FILE] [--server NAME] driver list
server-setup [--settings FILE] [--server NAME] driver install [--driver NAME] [--dry-run]
server-setup [--settings FILE] [--server NAME] driver install --packages FOLDER [--driver NAME] [--dry-run]
server-setup [--settings FILE] [--server NAME] update [--dry-run]
server-setup update --here --packages FOLDER [--dry-run]
server-setup [--settings FILE] [--server NAME] log status|on|off [--dry-run]
server-setup [--settings FILE] [--server NAME] log on --packages FOLDER [--dry-run]
server-setup [--settings FILE] [--server NAME] block on [--minutes N] [--dry-run]
server-setup [--settings FILE] [--server NAME] block keep|status|off [--dry-run]
server-setup [--settings FILE] [--server NAME] block report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] names start [--minutes N]
server-setup [--settings FILE] [--server NAME] names stop|report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] memlog start [--minutes N]
server-setup [--settings FILE] [--server NAME] memlog stop|report [--out FOLDER]
server-setup [--settings FILE] [--server NAME] freeze --out FOLDER [--models PATH]... [--checksums]
server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--packages FOLDER] [--dry-run]
server-setup [--settings FILE] [--server NAME] accept [--here] [--expect FILE] [--out FOLDER]
server-setup accept --here --burn-in memory|disks|card|all [--time TIME] [--scratch FOLDER]...
             [--blank-disk DEVICE]... [--read-disk DEVICE]... [--card-load COMMAND --card-load-as ACCOUNT]
             [--programs FOLDER] [--out FOLDER] [--dry-run]
server-setup [--settings FILE] [--server NAME] network status [--here]
server-setup [--settings FILE] [--server NAME] network open --days N [--here]
server-setup network off --here [--dry-run]
server-setup network reopen --here [--dry-run]
server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]
server-setup stick check --to FOLDER
server-setup packages fetch --out FOLDER --release NAME [--arch ARCH] (--package NAME | --installed FILE)... [--dry-run]
server-setup packages check --packages FOLDER
server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]
server-setup read-only status --here
server-setup read-only off --here [--dry-run]
server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]
server-setup log-folders --here [--log-group GROUP] [--dry-run] [--work-on-the-system-disk]
server-setup log-folders status --here
server-setup no-traces on|off --here [--dry-run]
server-setup no-traces status --here
server-setup service-account --here --user NAME --log-group NAME --login NAME --card PATH [--read-journal] [--any-command] [--home FOLDER] [--dry-run]
```

The machine set-up, from the Mac, in phases; then, for offline tests, `block`, `names`, `memlog` and `freeze` (below, "The
offline kit"). Each verb finds and checks the server as every tool does, and **does nothing beside a private drive** there (one that is
open, or was since the server's last start: README, "server-card"): it says so as a read or a change that failed, `(exit 223)`, with
the verb's own code. `inspect`,
`check` and `baseline` **only read**: one ssh call each, whose command (fixed, nothing of yours in it) changes nothing
on the server. `hold` is the first that changes something, and only what is said under "hold" below.

- `inspect`: the machine's facts, as the server gives them: system and kernel, drives, the NVIDIA card, memory,
  processor, the packages held, what wants a reboot, and the space on `/` and `/data`.
- `check`: one line each, `ok` or `FAIL`: the card answers (nvidia-smi), its name has `--card TEXT` (if given), the
  open kernel module, every installed NVIDIA package held, and the kernel the server boots next has the NVIDIA module
  of the running driver's version (else a reboot would leave the card without its driver); a reboot wanted is a
  `note`, not a failure.
- `baseline --out FOLDER`: the fuller record, written **on the Mac** as `FOLDER/baseline-SERVER-YYYY-MM-DDTHHMMZ.txt`
  (FOLDER made if missing; a record already there is never written over).

```
$ server-setup check --card "RTX PRO 6000"
server-setup: vmiao: ok: the card answers: NVIDIA RTX PRO 6000 Blackwell Server Edition, 97887 MiB, driver 595.112.07
server-setup: vmiao: ok: the card's name has RTX PRO 6000
server-setup: vmiao: ok: the open kernel module (Dual MIT/GPL)
server-setup: vmiao: ok: all 11 installed NVIDIA packages are held
server-setup: vmiao: ok: the next kernel, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as running
server-setup: vmiao: note: a reboot is wanted, for dbus, linux-image-7.0.0-1021-aws, linux-base, libc6
server-setup: vmiao: check passed (5 of 5)
$ server-setup baseline --out ~/baselines
server-setup: vmiao: baseline written to /Users/ana/baselines/baseline-aws-2026-12-12T1253Z.txt (153 lines)
```

| Code | Meaning |
|---|---|
| 0 | done; for `check`, every check passed |
| 2 | bad arguments |
| 200 | the settings file is missing or wrong, or names several servers and `--server` names none |
| 201 | the server is not in the settings file, or not in known_hosts |
| 202 | the server's key cannot be read |
| 203 | the server does not answer over ssh, or not within 2 minutes; or ssh cannot be started on the Mac (the message says whether anything was changed before) |
| 204 | `check`: a check failed |
| 205 | `baseline`: the record cannot be written (it is there already, or its folder cannot be made) |
| 206 | `hold status`: the hold is not complete |
| 207 | `hold on` or `off`: the change failed on the server, or left the hold not as asked (what is not is said) |
| 208 | `hold`: nothing to hold, or the kernel the server boots next cannot be read (nothing is changed) |
| 209 | `driver install`: the hold is on (run `hold off` first) |
| 210 | `driver install`: no driver to choose, or the one named is not offered or not open; `driver`: which are offered could not be read on the server |
| 211 | `driver`: the server has no `ubuntu-drivers` (Ubuntu's package `ubuntu-drivers-common`) |
| 212 | `driver install` or `update`: a process is using the card; or `update`: its restart would cut off a job, a `card hold`, a reservation or a run of `server-job` (the message says whether the upgrade was made); or `update`, `update --here`, `driver install`, `first-boot`: the machine is to go down soon, by a `shutdown` or a planned `card stop-after` |
| 213 | `driver install` or `update`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 214 | `driver install`: the install failed on the server, or ran and the driver, its modules or its utilities are not installed; or packages are not set up whole |
| 215 | `update`: the upgrade failed on the server (the message says whether the hold was put back); or packages are not set up whole: an upgrade before failed or was cut off and there is nothing to update, or this one left them so (not restarted) |
| 216 | `update`: the kernel booted next has not the driver's NVIDIA module, or the upgrade took the driver away (not rebooted; the message says whether the hold was put back) |
| 217 | `update`: the server did not come back within 10 minutes of the reboot, or was not restarted (the message says which) |
| 218 | `update`: the server is back, but not as expected (another kernel, another driver, or the hold not complete) |
| 219 | `log status`: the command log is not complete (what is not is said) |
| 220 | `inspect`, `check`, `baseline`, `log` or `update`: the read failed on the server (for a user not root, sudo refused, say) |
| 221 | `log on` or `off`: the change failed on the server, or left the log not as asked |
| 222 | `log on`: a new ssh call did not come through our wrapper; our ssh setting goes again by itself within two minutes |
| 223 | `log on`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 224 | `block keep`: the block is not on |
| 225 | `block`: the read or the change failed on the server (or, for `block report`, the read); the kernel's log could not be read, so that what was blocked is not known, or nobody could see which programs sent it; `block keep`: it could not be kept |
| 226 | `block on`: a new ssh call did not come through; the block goes by itself at its time |
| 227 | `block on`: not approved in the dialog (cancelled, nobody answered, or it could not be shown) |
| 228 | `names` and `memlog`: the read or the change failed on the server; `memlog report`: the kernel's log could not be read, so that what was killed is not known; `names report`: the watch did not run to its end |
| 229 | `freeze`: the read failed on the server, or ended before its end (nothing is written) |
| 230 | `freeze`: a `--models` path is not on the server (the rest is written) |
| 231 | `first-boot`: the hold is on (`update` is for later) |
| 232 | `first-boot`: the read or the change failed on the server, or did not take; or packages are not set up whole |
| 233 | `first-boot`: not approved in the dialog |
| 234 | `accept`: a check was not ok, or the read failed |
| 235 | `accept`: the expected values cannot be read, or the report cannot be written |
| 236 | `accept --burn-in`: something was not ok, or it was stopped by hand |
| 237 | `accept --burn-in`: refused before anything was started, or its report cannot be written |
| 238 | `network off` or `network reopen`: refused or not confirmed: nothing was changed |
| 239 | `network off`: something is still open, or what keeps it closed cannot be written; `network reopen`: it went part way (run it again), or a file of the same name is not ours |
| 240 | `network status`: something is open, or the read failed |
| 241 | `network open`: its record cannot be written |
| 242 | `stick fill`: refused, or the drive cannot be written: what was there is as it was |
| 243 | `stick check`: the files are not as listed, or the list cannot be read |
| 184 | `update --here`: refused before anything was changed: the upgrade would leave the kernel booted next without the driver's NVIDIA module |
| 185 | `update --here`: refused before anything was changed (it needs root, or the read failed) |
| 186 | `packages fetch`: refused: nothing was downloaded, and the folder is as it was |
| 187 | `packages fetch`: the download or the writing failed: no finished folder was left |
| 188 | `packages check`, or `--packages FOLDER`: the folder of packages is not as listed, or cannot be checked; `--packages FOLDER`: another account than root could change it, or it is not there |
| 189 | `--packages FOLDER`: a package wanted is not in the folder, or something it needs is not |
| 244 | `read-only on` or `off`: refused: nothing was changed (also where the real disk is still open under the layer: restart); `update`, `driver install`, `first-boot`, `log on` or `log off`, `hold on` or `off`, `network open`, `log-folders`, `folder-links` and `service-account`: refused while the system disk is read-only |
| 245 | `read-only on` or `off`: the change failed, and was taken back; or the real system disk could not be closed again, or not all that was mounted on it for this could be taken off, as it says: restart |
| 246 | `read-only status`: the system disk is not read-only, now (the real one below the layer too) or at the next start, or the layer in memory is nearly full, or the read failed |
| 247 | `folder-links`: refused: nothing was changed |
| 248 | `folder-links`: a folder or a link could not be made, as it says |
| 249 | `log-folders`: refused: nothing was changed |
| 250 | `log-folders`: the change failed, as it says: what was done before it is kept; run it again |
| 251 | `log-folders status`: the log is not kept on /data/work as it should be, or it could not be read |
| 252 | `no-traces on` or `off`: refused: nothing was changed |
| 253 | `no-traces on` or `off`: it went part way, as it says: run it again |
| 254 | `no-traces status`: something could still reach the disk, now or after the next start, or the read failed |

### first-boot

```
server-setup [--settings FILE] [--server NAME] first-boot [--package NAME]... [--packages FOLDER] [--dry-run]
```

Makes a fresh Ubuntu server ready for the rest of its set-up. It reads the server, asks your OK in a dialog that says what will change,
changes it, and reads it again:

1. **Automatic updates off:** our file `/etc/apt/apt.conf.d/99server-tools-no-updates`, and the timers that fetch something by themselves
   (apt's two, fwupd's, the message of the day's news and update-notifier's) disabled. Remove the file and enable the timers to undo it.
2. **snapd removed and kept out** (our file `/etc/apt/preferences.d/server-tools-no-snapd`), when no snap but the base ones is installed.
   If another snap is there, or the snaps cannot be listed, snapd is left and a `note` says why.
3. **Everything upgraded** (`apt-get full-upgrade`), your changed configuration files kept.
4. **The packages you name** with `--package` installed.
5. **The firewall on** (19 December 2026; qiang's adjustments, Settled 162 and 164): `ufw` installed if it is missing, everything coming in denied, everything going out allowed, and **ssh (22/tcp) allowed in from the home network only**: the network of the interface the default route leaves by (read from `ip route`), not the Mac's one address, which the router may change. **It is left off, with a note, when that would shut the session out**: the machine has no default route, or this ssh session comes from outside the home network (a session at the machine's own keyboard has nothing to shut out). It never turns ssh passwords off: `accept` and `network status` say that, and only after a login with a key is shown. Written by Miao (task 130, tests first; one mending round). A read that says nothing of the firewall (an older answer) adds no step. Tried so far only as a dry run on a Lima machine (Ubuntu 26.04.1, 19 December 2026): its read found the network `192.168.5.0/24` and the step said `would turn the firewall on: ssh in from 192.168.5.0/24 only, all other connections in denied`; the real change asks your OK in a dialog. **Tried for real on a clone of it, 20 December 2026** (`kept-scripts/try-ufw.sh`): the firewall came on with one rule (`22/tcp ALLOW IN 192.168.5.0/24`, everything else denied), ssh still answered, a second run said `nothing to do`, a restart kept the firewall and the rule, and from two network namespaces on the machine only a source inside the home network reached ssh, and nothing reached a service on the machine's own address (port 8080). **The guard had never worked over ssh and now does:** the read ran as `sudo -n sh -s`, and sudo drops `SSH_CLIENT`, so the address the session comes from was always empty and a session from outside the home network was never refused; the read is now `sudo -n env "SSH_CLIENT=$SSH_CLIENT" sh -s --`. On a Lima machine, whose tunnel gives sshd no address (`UNKNOWN`), the step is therefore left off with a note; on a real network the address is there. **At the machine's keyboard, if the firewall ever shuts you out: `sudo ufw disable`** (tried; `sudo ufw --force enable` turns it on again).

Steps already done are left out, so it can be run again: after a failure it says which step failed and what was done before it, and a second
run goes on from there. It does not reboot: a `note` says when a reboot is wanted. It is refused once `hold on` has been run (231):
`update` is for later. `--dry-run` says each step and changes nothing. The change is given an hour.

**Where packages are not set up whole** (an upgrade or an install failed or was cut off: the boot image could not be made, say) it names them first and changes nothing (232), and says not to restart: `sudo dpkg --configure -a` on the server, then `first-boot` again. If `dpkg` says that a package is missing, that one comes first: `sudo apt-get -f install`, or its .deb from the folder with `--packages`. **Nor does it begin where the server is to go down soon** (212: see `update`, step 4).
apt may name no change beside them, and a restart would go into a new kernel that has no boot image. `driver install` does the same (214), and `check` has a FAIL line for it.

**With `--packages FOLDER`** (23 December 2026) the upgrade, the packages you name and `ufw` come from a folder of packages on the server
(a drive plugged into it; `server-setup packages fetch` made the folder) and from nowhere else: no step fetches the package lists from the
network. FOLDER is the folder's path on the server and begins with `/`; mind that it is `--packages`, with an s, and that `--package NAME`
still names each package to install. After the read, one more ssh call looks at the folder, as for `log on --packages` (see "log"): the
folder must be as its own list says (**exit 188** if not) and hold each package first-boot would install, `ufw` among them when it is
missing (**exit 189** names one that is not there); nothing is installed or changed in either case, and the OK is not asked. The look
also says how many packages a full upgrade **from the folder alone** would change, and that is the number first-boot plans with and
asks your OK for: the server's own package lists are not used. In the change, the folder is made apt's only source where the lists
would have been fetched, and every `apt-get` after it sees nothing else. Afterwards nothing is said of upgrades the server's own lists
may still offer, since they were not fetched. Without the flag, first-boot is as before.

On the Lima machine `setup-test`, 23 December 2026, with a folder fetched there for one small package:

```
$ ./server-setup --server setup-test first-boot --package hello --packages "/tmp/pkg-try/drive it's \$HOME/packages" --dry-run
server-setup: setup-test: first-boot: Ubuntu 26.04.1 LTS
server-setup: setup-test: first-boot: /tmp/pkg-try/drive it's $HOME/packages on the server: 5 packages as listed (resolute arm64, made 2026-12-23T10:26:46Z)
server-setup: setup-test: first-boot: note: the firewall is left off, since this ssh session comes from UNKNOWN, outside 192.168.5.0/24: turning it on would shut it out
server-setup: setup-test: first-boot: would install 1 package: hello (from /tmp/pkg-try/drive it's $HOME/packages on the server alone)
server-setup: setup-test: --dry-run: nothing was changed
$ ./server-setup --server setup-test first-boot --package hello --package cowsay --packages "/tmp/pkg-try/drive it's \$HOME/packages" --dry-run
server-setup: setup-test: first-boot: Ubuntu 26.04.1 LTS
server-setup: setup-test: first-boot: not in /tmp/pkg-try/drive it's $HOME/packages on the server, or something it needs is not: cowsay: nothing was installed, nothing was changed; make the folder again with it (server-setup packages fetch)
```

The step that installs the packages was then run there by itself and installed `hello` from the folder alone. **The whole change with the
flag (the upgrade among its steps, after the dialog) has not yet been run on a real machine.**

On the throwaway Ubuntu machine, 19 December 2026:

```
$ server-setup first-boot --package libgl1 --package cmatrix --dry-run
server-setup: setup-test: first-boot: Ubuntu 26.04.1 LTS
server-setup: setup-test: first-boot: would turn automatic updates off: our file /etc/apt/apt.conf.d/99server-tools-no-updates, and 5 timers: apt-daily.timer, apt-daily-upgrade.timer, fwupd-refresh.timer, motd-news.timer, update-notifier-download.timer
server-setup: setup-test: first-boot: would remove snapd and keep it out (our file /etc/apt/preferences.d/server-tools-no-snapd): no snap needs it
server-setup: setup-test: first-boot: would upgrade 9 packages (by the package lists as last fetched; it fetches them first)
server-setup: setup-test: first-boot: would install 2 packages: libgl1, cmatrix
server-setup: setup-test: --dry-run: nothing was changed
```

### accept

```
server-setup [--settings FILE] [--server NAME] accept [--here] [--expect FILE] [--out FOLDER]
```

Looks a new machine over and says one line a check: its processor, release, kernel, graphics card, memory, disks, the disks' health, the hardware
errors in the kernel's log, its network links and radios. It only reads. Over ssh, or with `--here` at the machine itself, as root, with no
settings file; the lines are the same. Each is `ok`, `NOT OK` or `to note`. Exit 0 when nothing is `NOT OK`, else 234.

**What is expected comes from a file** you write from the machine's order or build sheet, `--expect FILE`: `KEY=VALUE` lines, `#` for a comment. A key
you leave out is only noted. Without the file only the disks' health and the kernel's errors are judged, and it says so.

**`a restart now`** is a line of its own (29 December 2026): `NOT OK` where packages are not set up whole, where the kernel booted next has not the driver's NVIDIA module, or where the boot image was being made when `network off` or `reopen` failed or was cut off, with the way on (one for a machine without a network too; under the read-only layer, `read-only off` and a restart first). `read-only on` asks the same and refuses (244, nothing changed); `network off`, `network reopen` and `no-traces`
say `do NOT restart yet: ...` in place of their last line; `read-only off`, which needs the restart, says what may come of it and what to choose in GRUB's menu.

| Key | Example | ok when |
|---|---|---|
| `PROCESSOR`, `RELEASE`, `CARD` | `CARD=Example RTX 9` | the text is in what the machine says |
| `DRIVER` | `DRIVER=595` | the driver's version is that, or begins with it and a dot |
| `CUDA` | `CUDA=13.2` | at least that version |
| `CARD_MEMORY`, `MEMORY` | `MEMORY=250G` | at least that many GiB |
| `CARD_POWER` | `CARD_POWER=600W` | exactly that power limit |
| `MODULES` | `MODULES=4x64G` | that many memory modules, all alike, of that size |
| `DISK` (once for each) | `DISK=2T Example SSD` | a disk within a tenth of that size, with that text in its model |
| `DISK_HOURS` | `DISK_HOURS=50` | no disk has been on for longer |
| `SECURE_BOOT` | `SECURE_BOOT=on` | Secure Boot is in that state: `on` or `off`, nothing else |

**Secure Boot's state is the last line** (23 December 2026): `on` or `off`, read from the firmware's own `SecureBoot` variable under
`/sys/firmware/efi/efivars` (no `mokutil` needed). On a machine started by BIOS there is nothing to read and the line says so. With `SECURE_BOOT=`
in the file, a state that differs, and a state that cannot be read, are both `NOT OK`; with nothing expected the line is only noted. On a server
started by BIOS, 23 December 2026, without the key and then with `SECURE_BOOT=on`:

```
server-setup: ning: accept: to note: Secure Boot: cannot be read: this machine was started by BIOS, not UEFI
server-setup: ning: accept: NOT OK: Secure Boot: cannot be read: this machine was started by BIOS, not UEFI (expected on)
```

With no graphics driver yet the card is only seen on the bus and `to note`: run it again once the driver is in. The disks' health needs `smartctl`
(Ubuntu's `smartmontools`) on the machine; without it, it is `to note`. `--out FOLDER` also writes the lines to a file of its own there, never
over another.

On virtual Miao (a rented server), over ssh, 19 December 2026, some lines left out:

```
$ server-setup accept --expect vmiao-expect.conf
server-setup: vmiao: accept: ok: the release: Ubuntu 26.04.1 LTS (expected 26.04)
server-setup: vmiao: accept: ok: the card: NVIDIA RTX PRO 6000 Blackwell Server Edition (expected one RTX PRO 6000 Blackwell)
server-setup: vmiao: accept: ok: the card's power limit: 600 W (expected 600 W)
server-setup: vmiao: accept: ok: the driver's CUDA: 13.2 (expected at least 13.2)
server-setup: vmiao: accept: to note: the memory: 124.8 GiB
server-setup: vmiao: accept: ok: hardware errors in the kernel's log: none (expected none)
server-setup: vmiao: accept: accept passed: 7 ok, 12 to note
```

**What the box shows to the network, and its clock** (19 December 2026; qiang's Request 14 mail and Squirrel's yes, Settled 162 to 164): `accept` ends with six more lines, read-only like the rest. **ssh logins with a password** are `ok` when off (`PasswordAuthentication no`, and `KbdInteractiveAuthentication no` too where `UsePAM` is on, as PAM then asks for the same password); when on they are "to note" (`on; no login with a key is shown yet, so it stays on for now`) until the journal shows a login with a key, and then `NOT OK` (qiang's adjustment, so that nobody is shut out: at the first `accept` passwords are expected to be on). **ssh login as root** is `ok` when off or by key only, `NOT OK` when `yes`. **What listens on the network** is `ok` when it is ssh alone (the DHCP client's 68/udp is allowed and said), `NOT OK` and named when anything else listens on an address other than the machine's own; **what listens on this machine only** (127.0.0.1) is listed, "to note". **The firewall (ufw)** is `ok` on, "to note" off. **The time (UTC)** says the time, the time zone and whether network time is on, always "to note": the clock is set by hand. Written by Miao (tasks 125 to 128, tests first). Tried only against stand-ins: not yet run on a machine (a throwaway Ubuntu machine and virtual Miao are the next tries).

**The monthly look** (20 December 2026; qiang's Request 19, part 2; Settled 173): `accept` ends with seven more lines for one disk (two more for each further disk), read-only like the rest, for the look at an air-gapped box once a month. In this order: **`/data/work` a disk of its own** (`ok` when a device is mounted exactly there; `NOT OK`: "nothing is mounted there, so what is written is lost at the next restart"); **room on /data/work** (`NOT OK` from 90% used); **the system disk** (`ok` when read-only, an overlay; `NOT OK` where the real disk below that can be written, or that cannot be told: restart; "to note" when it can be written, with its kind); **the card's errors** (`NOT OK` for an Xid in the kernel's log, an uncorrected memory error or a page waiting to be retired, each counted; "to note" for corrected memory errors alone, or when the card says `[N/A]`: "does not report memory errors"); **the card's temperature at rest** (`NOT OK` from 70 °C); and for each disk **its wear** (`NOT OK` from 80% used) and **its temperature** (`NOT OK` from 70 °C), from `smartctl -j -A` (anything it cannot read is "to note": "not known: it could not be read"). A machine with no `smartctl` shows the disks as not known; for good it needs the package on the box (the T7's `debs`, installed by `first-boot` while the network is open: waits for Scan's list). The thresholds are set in `servertools/serverlook.py`.

### accept --burn-in

```
server-setup accept --here --burn-in memory|disks|card|all [--time TIME] [--scratch FOLDER]... [--blank-disk DEVICE]...
             [--read-disk DEVICE]... [--card-load COMMAND --card-load-as ACCOUNT] [--programs FOLDER] [--out FOLDER] [--dry-run]
```

Puts a new machine under load for hours, to find a fault before it is relied on. It runs **at the machine itself**, as root (`sudo`), with no
settings file: hours over ssh would hang on the connection. From another machine, start it there with `server-job`.

| Part | What runs | For | ok when |
|---|---|---|---|
| `memory` | `stress-ng` writes and checks patterns in 90% of the memory available, then `memtester` goes once over up to 4 GiB | 4h | no errors, it ran its whole time, and at least 80% of what it asked for was really held |
| `disks` | `fio` on each disk named, one after the other, pass after pass of at most 100 GB, written and read back | 1h each | no errors, and at least one pass finished |
| `card` | the command you give with `--card-load`, stopped at its time | 1h | it ran its whole time, and the card drew at least 80% of its power limit |
| `all` | the three at once (without `memtester`) | 1h | all of these |

**As whom the card's load runs** (26 December 2026): the burn-in needs root, and the load is often an account's own program, which root should not run. So `--card-load` always needs `--card-load-as ACCOUNT` (else 2, nothing started), which runs it as that account (one that may use the card), with its groups and an environment of its own: `--card-load '/data/work/lab/env/bin/python -B /data/work/lab/burn.py' --card-load-as miao`.
**It never runs as root:** `--card-load-as root` is refused (237, nothing started); a load whose files are root's runs as any account that may use the card and read them.
The load runs in `/`, so files are named by their whole path: one named from the folder you stand in is refused before anything starts (237).

**The load ends without us too.** It is stopped at its time; should the burn-in itself have been killed, or be held by a disk that hangs, a small shell of root's ends the load, and all that belongs to its group, a minute after that. Ctrl-C, a closed window, Ctrl-\ or a kill (TERM) stops all of it; Ctrl-Z does nothing, as a paused burn-in would leave the card unwatched. A clock that is set during it changes neither the looks at the card nor the time.

**The card is spared when it gets too hot.** Every 5 seconds the card is asked how far it is from its own highest working temperature. Its load is stopped once 5
degrees or fewer are left, before the card has to slow itself (or at 80 C, if it does not say its limit), and the check is `NOT OK: the card's load: stopped after 12m:
the card reached 80 C, 5 C below its limit of 85 C`. A card that does not answer three times in a row, each time within 10 seconds, or no longer says its temperature, is not left under load either, and one that no longer answers once its load has ended does not pass. In `all`, the memory and the disks go on, and the card is not asked any more. A program that cannot be started, as from a disk that answers with errors, is `NOT OK` for its test, and the others go on.

While the card is under load nobody waits for a disk or for the memory. **What stays behind is `NOT OK`, by name:** a program that is on the card after the load and was not there before (one that the load started in a session of its own, or a container; it is not killed, as it may be another's: look with `nvidia-smi`), a program that does not end though it was killed, and a scratch file that a failing disk does not let go. None of them keeps the card's load going. After a stop by hand they are said too.

Every part also says, afterwards: the hardware errors the kernel wrote down during it, each disk's health beside its health before
(`smartctl`), and the hottest temperatures seen. What cannot be looked at is `to note`, never `ok`. **One exception (20 December 2026):** in the
`disks` part, and in `all` at once, a disk whose health `smartctl` cannot say (the program is not there, or it says nothing) is **`NOT OK`** and the run
does not pass (exit 236): the disks are what is being tested; so too where `lsblk` does not say which disks there are. In every part a disk that went away meanwhile, if only for a moment, is `NOT OK`, by the number that the kernel gave it when it came. In the `memory` and `card` parts it stays a note. `accept` without `--burn-in` is
unchanged: the disks' health is to note there.

**The disks are named**, each in one of three ways:

- `--scratch FOLDER`: a disk in use. One scratch file in that folder, `server-tools-burn-in`, of at most half the room left, removed afterwards. As root the folder, and each above it, must be root's alone: else whoever could change it could put a link in the file's place. Before each pass the folder must still be on the disk that it was on: unmounted meanwhile it would be a folder of the system disk, and nothing is written there (`NOT OK`).
- `--read-disk /dev/NAME`: a whole disk, only read.
- `--blank-disk /dev/NAME`: a whole disk, **written over**. Refused unless the disk is blank (no partition, filesystem or other mark that `lsblk` or
  `wipefs` finds, and not mounted), and then only once you type its name at the keyboard. It is looked at once more right before it is first written, which can be an hour later, and before each pass the number that
  the kernel gave the disk when it came (`/sys/block/NAME/diskseq`) must still be the same: a disk that was taken out, or another in its place, is not written, and the check is `NOT OK`. A kernel that gives no such number (before 5.15) is refused.

Nothing is installed. A program that is not on the machine is taken from a folder of Ubuntu packages (`--programs FOLDER`, the `.deb` files of
`stress-ng`, `fio`, `memtester` and `smartmontools` and what they depend on), unpacked into a temporary folder that is removed at the end.
Ctrl-C, a hang-up or a `kill` stops all that it started, the card's load first, and removes the scratch files; nothing is judged then, but what stays behind is said, and `--out` is written then too, also where the window was closed, or where `accept` itself had a fault. While a disk that hangs holds up the start of a program, Ctrl-C waits for it; the card's load then ends a minute after its time.
`--out FOLDER` also writes the report to a file of its own there, never over another; the folder is made at the start, and where its stick was pulled out meanwhile the report is not written elsewhere, which is said (237). `--dry-run` says each command and runs none.

On the throwaway Ubuntu machine, 19 December 2026 (20 seconds in place of 4 hours; a virtual machine has no disk health or sensors):

```
$ sudo ./server-setup accept --here --burn-in memory --time 20s --programs ../debs --out ../reports
server-setup: here: accept: burn-in memory: 20s
server-setup: here: accept: ok: the memory test: no errors in 20s (expected no errors for 20s)
server-setup: here: accept: ok: the memory it held: 1285 MiB (expected at least 1046 MiB)
server-setup: here: accept: ok: a second memory test: no errors in one pass of 726 MiB (expected no errors)
server-setup: here: accept: ok: hardware errors in the kernel's log during it: none (expected none)
server-setup: here: accept: to note: the health of vda afterwards: not looked at: smartctl says nothing of it
server-setup: here: accept: to note: the hottest sensors: none could be read
server-setup: here: accept: burn-in memory passed: 4 ok, 4 to note
$ sudo ./server-setup accept --here --burn-in disks --blank-disk /dev/vdb --programs ../debs
server-setup: here: accept: /dev/vdb is not blank: it holds gpt; nothing was started
```

(Two more lines about disks left out.) And the card, on virtual Miao, 19 December 2026, 90 seconds in place of an hour, with a load that holds about
90 GB of the card and multiplies large tables:

```
server-setup: here: accept: ok: the card's load: ran for 1m (expected to run for 1m)
server-setup: here: accept: ok: the card's power: at most 601 W (expected at least 480 W, 80% of its 600 W limit)
server-setup: here: accept: to note: the card's temperature: at most 69 C
server-setup: here: accept: burn-in card passed: 3 ok, 4 to note
```

On a server others use, start the card's part through `card run`, so that it waits its turn; the memory part takes 90% of the memory.

### network open and network status

```
server-setup [--settings FILE] [--server NAME] network open --days N [--here]
server-setup [--settings FILE] [--server NAME] network status [--here]
```

For a machine that has a network only while it is set up. `network open` writes down when the set-up began and by when it must end, 1 to 365 days
later, in `/etc/server-tools/network-window`; it opens nothing. `network status` and `check` then say when the limit is past: a reminder, not a
stop; nothing closes the network but `network off`. **Run again on a window that is open, `network open` moves the limit,** counted from now, and keeps the
start: so the set-up may be given the days it takes, and more when it takes longer. A closed window may be opened again.

On a throwaway Ubuntu machine, 19 December 2026:

```
$ sudo ./server-setup network open --days 3 --here
server-setup: here: network open: the set-up window is open from 2026-12-19T09:34:37Z to 2026-12-22T09:34:37Z (3 days); network off closes it
$ sudo ./server-setup network open --days 10 --here
server-setup: here: network open: the set-up window, open since 2026-12-19T09:34:37Z, now ends 2026-12-29T09:34:37Z (10 days from now; it was to end 2026-12-22T09:34:37Z); network off closes it
$ sudo ./server-setup network open --days 366 --here
server-setup: --days: '366' is not a whole number of days from 1 to 365
```

`network status` shows in one report whether the network is closed, and only reads: each link (down, with no address), each radio (blocked), the
default route (none), the Wi-Fi and Bluetooth modules (kept from loading), the links at the next start (kept down), connections with other machines
(none), whether an address was taken since this start, what `block`'s log saw trying to get out, and the set-up window. Exit 0 only when nothing is
open, else 240. Before `network off` it rightly shows the network open; after it, it passes only once the machine has been restarted.

On a throwaway Ubuntu machine, at the first start after `network off`, 19 December 2026:

```
$ sudo ./server-setup network status --here
server-setup: here: network status: ok: the link eth0: down, no address (expected down, no address)
server-setup: here: network status: ok: the default route: none (expected none)
server-setup: here: network status: ok: the Wi-Fi and Bluetooth modules: kept from loading (expected kept from loading)
server-setup: here: network status: ok: the links at the next start: kept down (expected kept down)
server-setup: here: network status: ok: connections with other machines: none (expected none)
server-setup: here: network status: ok: the network since this start: no address was taken (expected no address was taken)
server-setup: here: network status: to note: what tried to get out since this start: not known: server-setup block is not on here
server-setup: here: network status: ok: the set-up window: closed at 2026-12-19T04:46:30Z (expected closed)
server-setup: here: network status: network status passed: 7 ok, 1 to note
```

`network status` ends with the same six lines as `accept` (what the box shows to the network, and its clock; see "accept", above), after its own, from the same read (Miao's tasks 125, 126 and 129).

### network off

```
server-setup network off --here [--dry-run]
```

Closes a machine's network for good at the end of its set-up, for a machine that is to work with no network at all. It runs **at the machine's own
keyboard only**, as root: over ssh, or inside tmux or screen, it is refused, since it cuts whatever it is run through. It says what it found, asks
you to type `off`, and then:

1. **Keeps the radios' modules from loading:** our file `/etc/modprobe.d/server-tools-no-radio.conf`, with `cfg80211`, `bluetooth`, `btusb` and the
   Wi-Fi and Bluetooth drivers found on the machine.
2. **Keeps every link down:** our file `/etc/systemd/network/00-server-tools-off.network`, which comes before any other network file, so netplan's
   and cloud-init's files can stay as they are.
3. **Keeps them down early in a start too**, where the boot image is made by dracut (Ubuntu 26.04): its own network file would bring a cable up and take
   an address for a moment at every start. Our file `/etc/dracut.conf.d/90-server-tools-off.conf` puts the file of step 2 in the image, and
   `update-initramfs` makes the images anew, in about a minute. `/etc/server-tools/boot-image` says `being made` meanwhile and `closed` after it: after a
   power cut in that minute nothing calls the links kept down until `network off` has run again. (A machine closed by a release before 29 December 2026 has no such file: run `network off` once more.) **While it says `being made`, the machine may not start again:** a run that ends so says not to restart it, and `accept`, `read-only on`, `no-traces` and
   both updates say so too, until `network off` or `reopen` has run to its end.
4. **Cuts the network now:** every radio blocked, every link down, NetworkManager's networking off where it runs. NetworkManager would bring links up whatever the file of step 2 says: where it is still on, or will be at the next start, that is `NOT OK`, 239, and no closing is written.

Where packages are not set up whole, or the next kernel has not the driver's NVIDIA module, it says so before it asks: what mends that may need the network.
**Once `off` is typed no stop cuts it off** (Ctrl-C, a closed window, a kill that can be heard): it goes on to its end, and says then that a stop was asked for. Ctrl-C at the question is a no (238). What keeps it closed is written before anything is cut; if that fails, nothing is cut (239). Run again when all is closed, it writes the closing in the window's record where that is missing, as after a run that ended with 239. Then it reads the machine again, says a line for each
link, radio and route, writes the closing in the set-up window's record (`/etc/server-tools/network-window`), and prints the commands that undo it.
Reboot afterwards: until then a radio's module may still be loaded, though blocked. Run again with everything closed, it does nothing.

On a throwaway Ubuntu 26.04 machine with one wired link, 19 December 2026:

```
$ sudo ./server-setup network off --here
server-setup: here: network off: found: eth0 up; no radios
This closes every network of this machine, now and at every later start: eth0 and 0 radios. Only someone at this keyboard can undo it. Type off to go on: off
server-setup: here: network off: wrote /etc/modprobe.d/server-tools-no-radio.conf: bluetooth, btusb, cfg80211 kept from loading
server-setup: here: network off: wrote /etc/systemd/network/00-server-tools-off.network: every link kept down
server-setup: here: network off: making the boot image anew with that file in it: about a minute
server-setup: here: network off: wrote /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew: no link comes up early in a start
server-setup: here: network off: took down eth0
server-setup: here: network off: ok: the link eth0: down, no address (expected down, no address)
server-setup: here: network off: ok: the default route: none (expected none)
server-setup: here: network off: ok: the Wi-Fi and Bluetooth modules: kept from loading, still loaded until a reboot (expected kept from loading)
server-setup: here: network off: ok: the links at the next start: kept down (expected kept down)
server-setup: here: network off: network off passed: 4 ok, 0 to note
server-setup: here: network off: to undo it, at this keyboard: sudo rm /etc/modprobe.d/server-tools-no-radio.conf /etc/systemd/network/00-server-tools-off.network /etc/dracut.conf.d/90-server-tools-off.conf; for r in /sys/class/rfkill/*/soft; do echo 0 | sudo tee $r; done; sudo update-initramfs -u -k all && sudo rm /etc/server-tools/boot-image && sudo reboot
server-setup: here: network off: reboot now, so that the Wi-Fi and Bluetooth modules are gone too
```

After the restart the link was down, no address had been taken since the start, and none of the three modules could be loaded; the undo line
brought the network back. It has not yet been tried on a machine with Wi-Fi or Bluetooth.

Since 20 December 2026 it names the better way back first: `to open it again, at this keyboard: sudo /data/work/server-tools/current/server-setup network reopen --here; if that will not
run, the last resort follows`, and then the long line above, which stays as the last resort.

### network reopen

```
server-setup network reopen --here [--dry-run]
```

The way back from `network off` (qiang's Request 18; Squirrel: a line of some 250 characters copied by hand from a photograph is a poor failsafe).
At the machine's own keyboard only, as root: over ssh, or inside tmux or screen, it is refused (238), as `network off` is (`--dry-run` works anywhere).
It says what it found, asks you to type `reopen`, and **undoes exactly what `network off` did, and nothing else:**

1. **Removes the files `network off` wrote,** `/etc/modprobe.d/server-tools-no-radio.conf`, `/etc/systemd/network/00-server-tools-off.network` and
   `/etc/dracut.conf.d/90-server-tools-off.conf`, **only those that carry its own first line**: a file of the same name that is not ours is left, said, and
   the run ends 239. Where the third was there, `update-initramfs` makes the boot image anew (about a minute).
2. **Unblocks every radio** (`/sys/class/rfkill/*/soft` to 0), turns NetworkManager's networking on where it runs, and tells networkd to read its files again.
3. Reads the machine again and says a line for each radio, for the modules and for the links at the next start; writes the reopening in the set-up
   window's record (`closed=` out, `reopened=TIME` in), so that `network status` goes on to say the network is open again, not NOT OK; and says to
   **restart**: the links come up, and the radios' modules load, at the next start. It does not bring a link up now.

It does **not** touch the firewall, the ssh settings or any network's name or password. Under the read-only root (`read-only on`) it is refused (238),
nothing changed, and says what to type first: `sudo /data/work/server-tools/current/server-setup read-only off --here`, then `sudo reboot`, since what it does in `/etc` would be lost at
the next start. If it stops part way (a file it cannot remove, a boot image that cannot be made: the file is put back so that the next run makes it again,
and it says the network may stay down at the next start), it ends 239, and **run again finishes the job**; so it does after a power cut while the image was made. Like `network off`, no stop cuts it off once the word is typed.
With nothing of `network off`'s left, it says so and does nothing; but where the window's record still says closed (after a run that could not go to its end, or after the lines of last resort) it tells NetworkManager again, looks, and writes the reopening only if all is open: else 239, with what is still closed.
Where systemd-networkd does not run it cannot be told, which is a note; a radio that is off by its own switch or in the BIOS is said, and is not `network reopen`'s to change. It is the same program from the T7's `tools/` folder, so it is there if the box's own copy is damaged.

On a throwaway Ubuntu 26.04 machine with one wired link, 20 December 2026 (the wrong word first, then the right one):

```
$ sudo ./server-setup network reopen --here
server-setup: here: network reopen: found: closed by network off: /etc/modprobe.d/server-tools-no-radio.conf, /etc/systemd/network/00-server-tools-off.network, /etc/dracut.conf.d/90-server-tools-off.conf
This opens every network of this machine again, undoing what network off did: it removes the 3 files that keep it closed. It does not touch the firewall, ssh or any network's name or password. Type reopen to go on: reopen
server-setup: here: network reopen: removed /etc/modprobe.d/server-tools-no-radio.conf
server-setup: here: network reopen: removed /etc/systemd/network/00-server-tools-off.network
server-setup: here: network reopen: making the boot image anew without that file: about a minute
server-setup: here: network reopen: removed /etc/dracut.conf.d/90-server-tools-off.conf, and made the boot image anew
server-setup: here: network reopen: ok: the Wi-Fi and Bluetooth modules: free to load at the next start (expected free to load at the next start)
server-setup: here: network reopen: ok: the links at the next start: free to come up (expected free to come up)
server-setup: here: network reopen: network reopen passed: 2 ok, 0 to note
server-setup: here: network reopen: restart now, so that the links come up and the radios and their modules are loaded
```

Typing `no` at the question said `not confirmed: nothing was changed` (238); run again at once, it said `nothing to do: nothing network off did is left`. After the
restart the link was up with its address and route, and `network status` said `ok: the set-up window: reopened at 2026-12-20T01:43:25Z (expected open again)`.

After the restart, `network status` reads the reopened record: each link up with an address, each radio on, a default route, the modules free to load,
the links free to come up, an address taken since the start (expected now, a note if none), and the window `open again`. `network open --days N` after a reopening starts or extends a window as before; `network off`
after it closes everything again (and drops the reopening from the record).

### stick

```
server-setup stick fill --to FOLDER [--expect FILE] [--programs FOLDER] [--commit REF] [--dry-run]
server-setup stick check --to FOLDER
```

Puts these tools on a USB drive, for a machine with no network, and checks them there. Neither form connects to anything or reads a settings file.

`fill` runs where this checkout is. `--to` is the drive's top folder, which must be there already: an unplugged drive is an error, never a new folder. It
writes only `server-tools/current` on the drive:

| There | What |
|---|---|
| `tools/` | this checkout's newest commit (or `--commit REF`), without its tests; refused while anything is not committed |
| `expect.conf` | the file given with `--expect`, for `accept`; a wrong line in it is refused now, not at the machine |
| `debs/` | the Ubuntu packages (`.deb`) in the folder given with `--programs`, for `accept --burn-in` |
| `FILLED` | the commit and the time |
| `SHA256SUMS` | the sum of every file above, as `sha256sum -c` reads it |

What was not given is said. Everything is written beside the copy already there and read back first; then the old copy becomes `before-TIME`, and the new
one `current`. Nothing is written over or deleted, so old copies are yours to remove. If anything fails, what was there stays as it was.

`check` reads every file of `current` and names each that is missing, changed or not in the list. It runs on the Mac or at the machine. It passes over the
files macOS adds on such drives (`._NAME`, `.DS_Store`). Right after `fill`, the Mac may answer from its memory: the check that counts is the one at the machine.

On an imitation of an exFAT drive, filled on the Mac and then mounted read-only on a throwaway Ubuntu 26.04 machine, 19 December 2026:

```
$ ./server-setup stick fill --to "/Volumes/miao-models 1" --expect expect-lima.conf --programs debs
server-setup: stick: server-tools 7e575b09d855: 77 files
server-setup: stick: expected values: expect-lima.conf
server-setup: stick: 29 Ubuntu packages
server-setup: stick: filled /Volumes/miao-models 1/server-tools/current: 108 files, read back as written
server-setup: stick: the copy that was there is kept as before-2026-12-19T073516Z
$ cd /mnt/t7/server-tools/current
$ sha256sum -c --quiet SHA256SUMS
$ ./tools/server-setup stick check --to /mnt/t7
server-setup: stick: 108 files as listed (server-tools 7e575b09d855, filled 2026-12-19T07:35:16Z)
```

### packages

```
server-setup packages fetch --out FOLDER --release NAME [--arch ARCH] (--package NAME | --installed FILE)... [--dry-run]
server-setup packages check --packages FOLDER
```

A folder of Ubuntu packages for a machine with no network: the `.deb` files, the index apt reads (`Packages`), `MANIFEST` (the release, the
architecture, when the folder was made, the names asked for, then each package with its version and its file) and `SHA256SUMS` over every
file but itself. `packages fetch` needs no root; as root it takes only a folder that lies where nobody else could change it (186). **Built so far (23 December 2026): `packages fetch`, which makes such a folder, `packages check`, and `--packages FOLDER` on `log on`,
`first-boot` and `driver install`** (see "log", "first-boot" and "driver"), which install from it alone over ssh, **and `update --here --packages FOLDER`** (see "update"), run at the machine's own keyboard.

**Whose the folder is (26 December 2026).** The list of sums lies in the folder itself, so whoever may write there writes both. As root every command with `--packages FOLDER`, and `accept --programs FOLDER`, therefore takes nothing from a folder that another account than root could change, in itself or by a folder above it (188, nothing installed;
`accept`: the test is not run), and looks again just before it installs. **A disk that root mounted read-only is always right** (`sudo mount -o ro /dev/disk/by-label/miao-models /mnt/t7`), whoever its files belong to. A folder in a login's home is not: copy it to root's, `sudo cp -R FOLDER /root/`.

**A folder for `driver install` must hold the driver's own package**, `nvidia-driver-NAME` (say `--package nvidia-driver-595-server-open`), as
well as the three that are installed (`nvidia-headless-no-dkms-NAME`, the kernel's `linux-modules-nvidia-NAME-FLAVOUR`, `nvidia-utils-BRANCH`):
Ubuntu's `ubuntu-drivers` offers a driver only where apt's lists hold the package that says which cards it is for, and that is
`nvidia-driver-NAME` alone. It is not installed; with what it depends on it made the folder about 130 MB bigger when measured (branch 595, arm64, 23 December 2026).

**`packages fetch`** runs on an Ubuntu machine that has a network, never on the server the packages are for: on a Mac, in a Lima machine. It
needs `apt-get`, `dpkg-deb` and Ubuntu's keyring (`/usr/share/keyrings/ubuntu-archive-keyring.gpg`), which every Ubuntu has; no root, no
settings file and no server. It installs nothing, and changes nothing on the machine it runs on but FOLDER and, while it runs, a work folder
beside it (`FOLDER.fetching`, removed at the end whatever happened).

1. **The names** are each `--package NAME` and the first word of each line of each `--installed FILE`: a kept list of a server's packages, a
   name a line (what follows the name on its line, such as a version, is not read; empty lines and lines that begin `#` are passed over). A
   name asked twice is asked once.
2. **apt is asked** for those names and all they depend on, for the one release (`--release resolute`) and the one architecture (`--arch`,
   amd64 unless given). It is run with files of its own in the work folder and **an empty record of what is installed**, so what comes does
   not depend on what this machine, or the server, already has. It reads Ubuntu's own sources only, the release with its `-updates` and
   `-security`, from `archive.ubuntu.com` and `security.ubuntu.com` for amd64 (and i386) and from `ports.ubuntu.com` for any other
   architecture, and checks Ubuntu's signatures as it downloads. This machine's own sources and apt settings are not read. What a package
   only recommends is not fetched: name it too if it is wanted.
3. It says how many packages would be downloaded and how big they are. **`--dry-run` stops there**: nothing is downloaded and FOLDER is not
   made (the package lists are fetched, into the work folder).
4. It downloads, writes the index from what each package says of itself (`dpkg-deb -f`), then `MANIFEST`, and last of all `SHA256SUMS`,
   without which no check passes. Then it checks the folder as `packages check` does.

FOLDER must not be there yet, or be empty; the folder it is to be made in must be there. Nothing of a package's name reaches apt unless it is
a name (small letters, digits and `+ . -`, with `:ARCHITECTURE` after it if any), and names go to apt after `--`, as names only.

It refuses with **exit 186**, nothing downloaded and FOLDER as it was, when: a name, the release or the architecture is not one; an
`--installed` file cannot be read or names nothing; FOLDER is a file or is not empty, or its own folder is not there; a work folder is left
from a fetch that was stopped (look at it and remove it), or the work folder cannot be made; `apt-get`, `dpkg-deb` or the keyring is not
there; the account it runs as has no name; the package lists cannot be
fetched (no network, or no such release); apt does not know a name or cannot meet what it needs. apt's own last lines are passed on, each
after `apt-get:`. It fails with **exit 187**, leaving no finished folder, when the download fails, a downloaded file is not a package, FOLDER
cannot be written, or the folder it wrote does not pass its own check.

On a Lima machine (Ubuntu 26.04, arm64), 23 December 2026:

```
$ ./server-setup packages fetch --out /tmp/pkg-try/out/packages --release resolute --arch arm64 --package tlog --package auditd --dry-run
server-setup: packages: asking apt for 2 names and all they depend on, for resolute arm64: the package lists first
server-setup: packages: 65 packages to download, 15.6 MB
server-setup: packages: --dry-run: nothing was downloaded and /tmp/pkg-try/out/packages was not made
$ ./server-setup packages fetch --out /tmp/pkg-try/out/packages --release resolute --arch arm64 --package tlog --package auditd
server-setup: packages: asking apt for 2 names and all they depend on, for resolute arm64: the package lists first
server-setup: packages: 65 packages to download, 15.6 MB
server-setup: packages: downloading
server-setup: packages: 65 packages as listed (resolute arm64, made 2026-12-23T09:50:36Z)
server-setup: packages: /tmp/pkg-try/out/packages is made: on the machine with no network, give it as --packages FOLDER
$ ./server-setup packages fetch --out /tmp/pkg-try/out/p2 --release resolute --arch arm64 --package tlog --package no-such-package-xyz
server-setup: packages: asking apt for 2 names and all they depend on, for resolute arm64: the package lists first
server-setup: packages: apt-get: E: Unable to locate package no-such-package-xyz
server-setup: packages: apt cannot give what was asked (apt-get, exit 100): a name it does not know, or one whose needs cannot be met for resolute arm64: nothing was downloaded and /tmp/pkg-try/out/p2 is as it was
```

apt, given that folder as its only source, resolved an install of both packages from it alone (simulated: 65 newly installed), and said of
a package that is not in it `E: Unable to locate package`.

**`packages check`** runs where the folder is, with no settings file and no server. It passes (exit 0) only when every file in the list is there
with its SHA-256, no other file is in the folder, the index names exactly the `.deb` files with the sums of the list, and `MANIFEST` says the
release, the architecture and when it was made. It says every problem, by file, and ends with exit 188. It reads only: nothing is written,
changed or installed.

```
$ ./server-setup packages check --packages /mnt/t7/packages
server-setup: packages: 3 packages as listed (resolute amd64, made 2026-12-23T09:30:00Z)
$ ./server-setup packages check --packages /mnt/t7/packages
server-setup: packages: tlog_14-2.1_amd64.deb is not the file listed: its SHA-256 is different
server-setup: packages: NOT as listed: 1 problem: nothing from this folder is to be installed
```

### read-only

```
server-setup read-only on --here [--network-open] [--work-on-the-system-disk] [--dry-run]
server-setup read-only status --here
server-setup read-only off --here [--dry-run]
```

Makes a machine's system disk read-only at every start, with a layer in memory over it: programs write as before, but what they write to the system disk is gone at the next
start. Other disks and partitions that are mounted writable stay so, and what is on them is kept. At the machine itself, as root. For Ubuntu 26.04, whose boot image is made
by `dracut` and can do this by itself; nothing is installed.

- **`on`** writes our file `/etc/default/grub.d/90-server-tools-read-only.cfg`, which puts the word `rd.overlay` on the kernel's command line, runs `update-grub`, and says what
  stays writable. It takes hold **at the next start**. It comes last in a set-up: it is refused unless the network is closed, now and for the next start, as `network status` judges it (or add `--network-open`), since anything set up
  afterwards would be gone at the next start. If GRUB does not take it, our file is taken back. **It is refused when `/data/work` is not a disk of its own** (a mount from a `/dev/` device): everything written there would be in the memory layer and gone at the next start, with no error; `--work-on-the-system-disk` goes on all the same, for a test machine.
- **`status`** is ok (exit 0) when the system disk is read-only now, will be at the next start, and the layer is less than 80% full. After `read-only off` it is not ok (246) and says `writable: read-only is off`: right while something is being set up, no fault. The real disk below the layer is looked at too: where it can be written, or that cannot be told, it is not ok, and the machine is to be restarted first; `cleanroom open` and `backup` refuse then. The layer shares a fifth of the machine's
  memory with everything else in `/run`; a machine that fills it fails in odd ways, and a restart empties it.
- **`off`** opens the real system disk for a moment, takes our file away, runs `update-grub` there and closes it again, trying for ten seconds where it is busy; if it is still open then, it says so and ends with 245: restart at once (until then `off` again says so, 244, and no private drive is opened). From the next start on the system disk is writable,
  **until `on` again**. This is the way to change or update anything on it. Neither `on` nor `off` is cut off by Ctrl-C, a closed window or a kill that can be heard; after a power cut between our file and GRUB's settings, `off` again finishes it.
- **While the layer is there, every command of ours that would change the system disk is refused, with `--dry-run` too** (28 December 2026): `update`, `driver install`, `first-boot`, `log on` and `off`, `hold on` and `off`, `network open`, `log-folders`,
  `folder-links`, `service-account` (244), `network off` and `reopen` (238), `no-traces` (252), and `server-boot add`, `remove`, `mount add` and `mount remove` (247): what they said to be done was gone at the next start. `block`, `names` and `memlog` may go on: what they keep ends with
  the machine's start anyhow. `log-folders status` says in a line that it reads the layer.

On a throwaway Ubuntu 26.04 machine, 19 December 2026 (`read-only on` and a restart came before):

```
$ sudo ./server-setup read-only status --here
server-setup: here: read-only status: ok: the system disk: read-only, under a layer in memory (expected read-only, under a layer in memory)
server-setup: here: read-only status: ok: the next start: read-only too (expected read-only too)
server-setup: here: read-only status: ok: the layer in memory: 38 MiB of 390 MiB used, 9% (expected under 80%)
server-setup: here: read-only status: to note: writable besides it, and kept: /boot, /boot/efi
server-setup: here: read-only status: read-only status passed: 3 ok, 1 to note
$ sudo ./server-setup read-only off --here
server-setup: here: read-only off: took away /etc/default/grub.d/90-server-tools-read-only.cfg, and made GRUB's settings anew: the system disk is writable from the next start on, until read-only on
server-setup: here: read-only off: restart now: sudo reboot
```

### folder-links

```
server-setup folder-links --here FROM=TO... [--dry-run] [--work-on-the-system-disk]
```

Makes folders on `/data/work`, the disk that is kept under the read-only root, and links to them from where programs look: for example `/data/hf` and `/data/card-queue`, which would otherwise be folders of the system disk and gone at each
start (the card's queue, its `card.conf` and its record of jobs; the Hugging Face folder in which model-manager-tools' `model-links` writes). At the machine itself, as root. **Run it after `/data/work` is mounted as a disk of its own, before
`model-links`, and before `read-only on`.**

- Each `FROM=TO` is two whole paths. `TO` must be under `/data/work`; `FROM` must not be. For each pair it makes the folder `TO` if it is missing (what is in it is kept) and the link `FROM` to it, and says so. **Run again, it changes nothing** (a plain `ln -s` run
  twice makes a link inside the folder).
- **It looks at everything first and makes nothing if anything is wrong** (247): not root; a pair that is not two whole paths; `TO` not under `/data/work`; `FROM` inside `/data/work`; a `FROM` given twice; `/data/work` not a disk of its own
  (`--work-on-the-system-disk` for a test machine); a `FROM` that is a real folder or file ("move what it holds to TO first"), or a link to somewhere else; a `TO` that is a file. A folder or link that cannot be made is said, with what was made before kept (248).
- **In an account's folder** (26 December 2026) the folder and the link are made as that account, so that they are its own; where a group or everybody may write, nothing is made (247).
- `--dry-run` says what would be made.

On a throwaway Ubuntu machine with a disk of its own for `/data/work`, 19 December 2026; then `read-only on` and two restarts; a file was written through `/data/hf` after the first restart, and one in `/etc`:

```
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try --dry-run
server-setup: here: folder-links: /data/hf: would make, a link to /data/work/hf (and the folder)
server-setup: here: folder-links: /data/queue-try: would make, a link to /data/work/queue-try (and the folder)
server-setup: here: folder-links: --dry-run: nothing was changed
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try
server-setup: here: folder-links: /data/hf: made, a link to /data/work/hf (the folder is made too)
server-setup: here: folder-links: /data/queue-try: made, a link to /data/work/queue-try (the folder is made too)
server-setup: here: folder-links: 2 made
$ sudo ./server-setup folder-links --here /data/hf=/data/work/hf /data/queue-try=/data/work/queue-try
server-setup: here: folder-links: /data/hf: a link to /data/work/hf already
server-setup: here: folder-links: /data/queue-try: a link to /data/work/queue-try already
server-setup: here: folder-links: nothing to do: every link is there already
```

After the second restart: `/data/hf/x: kept through the link`; `/etc/fl-lost`: gone. On a machine whose `/data/work` is on the system disk: `folder-links: /data/work is not a disk of its own: ...; nothing was changed` (247), and
`read-only on` says the same (244). Where an old real folder stood at `/data/card-queue`, it said `/data/card-queue is there, and is a real folder or file: move what it holds to /data/work/card-queue first`.

### log-folders

```
server-setup log-folders --here [--log-group GROUP] [--dry-run] [--work-on-the-system-disk]
server-setup log-folders status --here
```

Keeps the machine's command log (auditd's, which `log on` sets up) and its journal (where tlog's terminal recordings go) on `/data/work`, so that they last through a restart under the read-only root. Without it, `read-only on` keeps only `/data/work`, `/boot` and `/boot/efi`: the audit log and the journal are written to memory and gone at each restart. At the machine itself, as root. **Run it after `log on` and after `/data/work` is mounted as a disk of its own, and before `read-only on`** (changes made in `/etc` under it are lost).

- **It looks at everything first and changes nothing if anything is wrong** (249): not root; `/data/work` not a disk of its own (`--work-on-the-system-disk` for a test machine); auditd not set up (`log on` not run); `/var/log/journal` a link to somewhere else; a file in `/var/log/audit` or `/var/log/journal` that would be moved over one already in `/data/work/log`; and (26 December 2026) a `/data/work`, `/data/work/log`, `audit` or `journal` that another account than root could change, or that is a link: that account could read, forge or hide the logs. It gives the line that mends it, also where all is done already; `log-folders status` has a line of its own for it, `the folders of the logs`.
- **Then, in this order, each said as it is done:** `/data/work/log/audit` and `/data/work/log/journal` are made; auditd is stopped; its files are moved there; `/etc/audit/auditd.conf` is given `log_file = /data/work/log/audit/audit.log` and `ignore` for `disk_full_action`, `disk_error_action`, `space_left_action` and `admin_space_left_action` (**a log that cannot be written never stops the box or a job**; the ceiling of `log on`, 10 files of 200 MB, is kept); three systemd drop-ins are written; auditd is started; `/var/log/journal` is moved to `/data/work/log/journal` and made a link to it; `systemd-journald` is restarted (`Storage=persistent`, at most 1 GB).
- **The three drop-ins** answer what a real machine did when it was tried (19 December 2026): `auditd.service.d/server-tools-work.conf` waits for `data-work.mount` and, where the disk is mounted a moment later, makes auditd **try again every two seconds without end** (it gave up after five tries in ten seconds, and the run's audit log was lost); `journald.conf.d/server-tools-keep.conf` keeps the journal; `systemd-journal-flush.service.d/server-tools-work.conf` says `RequiresMountsFor=/data/work` (systemd does not follow the link `/var/log/journal` when it orders mounts: the flush ran at 1.6 s, the disk was mounted at 2.6 s, and the boot's journal stayed in memory and was lost at the next restart).
- **Run again it changes nothing** (`nothing to do: the log is kept on /data/work already`); a machine done by an earlier version of this command, with an older drop-in, is mended by running it again. A step that fails (250) says so and what was done before it is kept: run it again.
- **It leaves neither log off** (29 December 2026): however it ends, auditd is started again and the journal is written on a disk again, and the last line says where one is not (a journal that is written in memory only is lost at the next restart). No stop cuts it off (Ctrl-C, a closed window). Only `kill -9` in its midst leaves auditd stopped: `sudo systemctl start auditd`, and run it again. Each file is moved whole or not at all, also from disk to disk. After a run that did not come to its end the next one goes on: what auditd or the journal wrote at the old place meanwhile goes beside
  what was moved before, under a name of its own (`audit.log.2`, say; `ausearch` and `journalctl` read all of them). `/data/work/log/.log-folders-begun` says so until it is done. journald lets go of its files before they are moved (`journalctl --relinquish-var`) and brings along what it wrote in memory meanwhile (`--flush`).
- `/data/work` must be in `/etc/fstab` (`nofail` is wise); **a machine whose disk is missing starts all the same** (tried: it reached `running`, ssh answered, a command ran, auditd went on trying), but systemd waits 90 seconds for the missing disk before it goes on, three minutes in the try; `x-systemd.device-timeout=10s` in the fstab line shortens that.
- **`--log-group GROUP`** (21 December 2026; qiang's Request 22): the command log may be read by that group. `/data/work/log/audit` is given the group (mode 0750), and `auditd.conf` gets
  `log_group = GROUP`, so auditd gives its log files the group too. The group must be on the machine (refused first, nothing changed, otherwise: make it with `server-setup service-account`).
  Run again with the same group it says `nothing to do`. The journal is not changed (`/data/work/log/journal` stays with the group `systemd-journal`): the login reads it through `service-account --read-journal`.
- Not done here: the log of a private session (kept on the open encrypted drive, none left on the box) is `cleanroom`'s.

On a throwaway Ubuntu machine (Lima) with a disk of its own for `/data/work` in `/etc/fstab`, the audit rule written by hand as `log on` writes it (`log on` asks the Mac's OK), 19 December 2026; then `read-only on`, and two restarts. A command (`/bin/echo lg-marker-N`) and a line to the journal (`logger -t lg-try lg-journal-N`) were made before the first restart and after each:

```
$ sudo ./server-setup log-folders --here --dry-run
server-setup: here: log-folders: would make /data/work/log/audit and /data/work/log/journal
server-setup: here: log-folders: would stop auditd
server-setup: here: log-folders: would move entries from /var/log/audit to /data/work/log/audit
server-setup: here: log-folders: would update /etc/audit/auditd.conf
server-setup: here: log-folders: would write /etc/systemd/system/auditd.service.d/server-tools-work.conf, /etc/systemd/journald.conf.d/server-tools-keep.conf and /etc/systemd/system/systemd-journal-flush.service.d/server-tools-work.conf
server-setup: here: log-folders: would reload daemon and start auditd
server-setup: here: log-folders: would move /var/log/journal to /data/work/log/journal and link it
server-setup: here: log-folders: would restart systemd-journald
server-setup: here: log-folders: --dry-run: nothing was changed
$ sudo ./server-setup log-folders --here
server-setup: here: log-folders: done: the log is kept on /data/work
$ sudo ./server-setup log-folders --here
server-setup: here: log-folders: nothing to do: the log is kept on /data/work already
```

After the second restart: all three marks in `/data/work/log/audit/audit.log`; `lg-journal-1 lg-journal-2 lg-journal-3` in the journal read from `/data/work/log/journal`; the boot's lines in memory and on the disk the same in number (1595 and 1595); auditd and journald active. With the same machine started with no `/data/work` disk at all: it reached `running`, ssh answered and a command ran; auditd tried again every two seconds. Without the first drop-in, auditd was `failed` after the first restart and recorded nothing; without the third (tried with the fstab line), the mark made after the first restart was not on the disk, only in memory.

#### log-folders status

```
server-setup log-folders status --here
```

A read-only look, at the machine, as root (`sudo`), that changes nothing: whether the log is kept as `log-folders` leaves it. It says, one line each: the audit log's place (`log_file` in auditd's settings); auditd's four settings for a full or failing disk (`ignore`); the audit log's ceiling (10 files of 200 MB, rotated: `log on`'s); the journal's place (a link to `/data/work/log/journal`); the three drop-ins (as written, none missing or changed); whether auditd and journald are running; whether the kernel holds `log on`'s rule, by which programs are written down (Ubuntu 26.04 loads the rules by a unit of their own, `audit-rules.service`: where that fails auditd runs and writes no program down; `sudo augenrules --load` loads them); whether `/data/work` is a disk of its own; and, to note, what is kept there (files and size of the audit log and of the journal). Exit 0 when nothing is not ok; **251** when something is not ok, or when it is not run as root. It takes no `--dry-run` and no `--work-on-the-system-disk` (2). Run it after `log-folders`, after each restart under the read-only root, and whenever the log is in doubt.

On the Lima machine of the try above (19 December 2026; `log on`'s ceiling had not been set there, so auditd still had Ubuntu's own 8 files of 50 MB: the one line that is not ok), after `log-folders` and `read-only on` and a restart:

```
$ sudo ./server-setup log-folders status --here
server-setup: here: log-folders status: ok: the audit log's place: /data/work/log/audit/audit.log (expected /data/work/log/audit/audit.log)
server-setup: here: log-folders status: ok: auditd on a full or failing disk: ignore (expected ignore)
server-setup: here: log-folders status: NOT OK: the audit log's ceiling: 8 files of 50 MB, ROTATE (expected 10 files of 200 MB, ROTATE)
server-setup: here: log-folders status: ok: the journal's place: a link to /data/work/log/journal (expected a link to /data/work/log/journal)
server-setup: here: log-folders status: ok: the drop-ins: all three as written (expected all three as written)
server-setup: here: log-folders status: ok: auditd and journald: both running (expected both running)
server-setup: here: log-folders status: ok: our rule, by which programs are written down: loaded (expected loaded)
server-setup: here: log-folders status: ok: /data/work: /dev/vdb1 (expected a disk of its own)
server-setup: here: log-folders status: to note: kept there: audit log 1 file, 19.1 MiB; journal 13 files, 144.0 MiB
server-setup: here: log-folders status: log-folders status NOT passed: 1 not ok, 7 ok, 1 to note
```

Before `log-folders` it said five not ok (the place, the settings, the journal as a folder on the system disk, the drop-ins missing, the ceiling); with the machine started without the `/data/work` disk it said `auditd is not running`, `/data/work: the system disk` and `kept there: nothing yet`.

### no-traces

```
server-setup no-traces on|off --here [--dry-run]
server-setup no-traces status --here
```

Keeps what is in a machine's memory off its disk: without it, Ubuntu can write memory to the disk by itself, as swap, in a sleep or as a crash dump, also under a read-only
system disk. At the machine itself, as root. Nothing is installed. **Run `on` before `read-only on`**: what it writes is on the system disk. All of it takes hold **at the next start**.

| What | How |
|---|---|
| no swap | `systemd.swap=0` on the kernel's command line: the swap lines of `/etc/fstab` are passed over |
| no sleep, no hibernation | `/etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf` |
| no core dumps | `/etc/sysctl.d/90-server-tools-no-traces.conf` hands every core dump to `/bin/false`; apport, which would set it back, is not started, and its switch for Python programs is off (our lines in `/etc/default/apport`, where that file is there) |
| no crash dump of the kernel | `kdump-tools` is not started: where it is installed, it writes memory to `/var/crash` when the kernel fails |
| no bash history, for anyone, ever | our lines at the end of `/etc/bash.bashrc` |
| `/var/tmp` in memory, up to half of it | a mount, `var-tmp.mount`; Ubuntu 26.04 has `/tmp` in memory already |

- **`on`** says each file as it is written. Run again, it writes only what is missing. **It looks first and changes nothing (252)** when it is not root, when the system disk is read-only
  now (`read-only off` and a restart come first), or when a file of the same name is there that is not ours. A step that fails (253) is said, and what was done before it is kept: run it
  again.
- **`status`** looks at what is so now (swap, sleep, core dumps, the kernel's crash dump, bash history, `/tmp` and `/var/tmp`) and at whether all of it is set for the next start. Exit 0 when
  all is well, 254 when not. Under the read-only system disk it looks at the real disk, which the next start uses.
- **`off`** takes our files and our lines away and leaves what is others'.
- **It deletes nothing from before**: an old swap file (`/swap.img`) or an old `~/.bash_history` stays as it was, with what it held. On a machine that has held anything private, delete them
  by hand.
- It is not a check that nothing was written: a program may still write what it likes to the disk, and other programs than bash keep histories of their own (`less`, `python3`, `vim`). Under
  `read-only on` all of that is in memory, and gone at the next start.

On a throwaway Ubuntu 26.04 machine given a swap file and `kdump-tools`, 20 December 2026:

```
$ sudo ./server-setup no-traces on --here
server-setup: here: no-traces on: wrote /etc/default/grub.d/80-server-tools-no-traces.cfg: swap stays off, whatever /etc/fstab says
server-setup: here: no-traces on: wrote /etc/systemd/sleep.conf.d/90-server-tools-no-traces.conf: no sleep and no hibernation
server-setup: here: no-traces on: wrote /etc/sysctl.d/90-server-tools-no-traces.conf: core dumps are thrown away
server-setup: here: no-traces on: wrote /etc/systemd/system/apport.service.d/90-server-tools-no-traces.conf: Ubuntu's crash reports (apport) are not started
server-setup: here: no-traces on: wrote /etc/systemd/system/kdump-tools.service.d/90-server-tools-no-traces.conf: the kernel's own crash dump (kdump-tools) is not started
server-setup: here: no-traces on: added to /etc/default/apport: no crash reports of Python programs
server-setup: here: no-traces on: wrote /etc/systemd/system/var-tmp.mount: /var/tmp is in memory
server-setup: here: no-traces on: wrote /etc/systemd/system/local-fs.target.wants/var-tmp.mount: and so from every start on
server-setup: here: no-traces on: added to /etc/bash.bashrc: bash keeps no history, and hands a mistyped word to no program
server-setup: here: no-traces on: made GRUB's settings anew
server-setup: here: no-traces on: restart now: sudo reboot; then: sudo /data/work/server-tools/current/server-setup no-traces status --here
$ sudo reboot
$ sudo ./server-setup no-traces status --here
server-setup: here: no-traces status: ok: swap: none (expected none)
server-setup: here: no-traces status: ok: sleep and hibernation: refused (expected refused)
server-setup: here: no-traces status: ok: core dumps: thrown away (expected thrown away)
server-setup: here: no-traces status: ok: the kernel's own crash dump: not loaded (expected not loaded)
server-setup: here: no-traces status: ok: bash history: not kept (expected not kept)
server-setup: here: no-traces status: ok: /tmp: in memory (expected in memory)
server-setup: here: no-traces status: ok: /var/tmp: in memory (expected in memory)
server-setup: here: no-traces status: ok: the next start: all of it set (expected all of it set)
server-setup: here: no-traces status: no-traces status passed: 8 ok, 0 to note
```

Before it, `status` said seven not ok, and a program that crashed left a 62 KB dump of its memory in `/var/crash`; after the restart the same crash left nothing, `systemctl suspend`
was refused and a shell kept no history. `status` said the same with `read-only on` over it, where `off` was refused; after `read-only off`, a restart and `off`, Ubuntu's two files were
byte for byte as before.

### service-account

```
server-setup service-account --here --user NAME --log-group NAME --login NAME --card PATH [--read-journal] [--any-command] [--home FOLDER] [--dry-run]
```

Makes the **service account** a machine's programs run as (card, llama-swap, the chat pages), the **group** that may read its logs, and the **sudoers rule** that lets one login
run card as the account: for Miao, `--user miao --log-group miao-logs --login squirrel --card /data/work/server-tools/current/card`. At the machine itself, as root, **before
`read-only on`** (it writes in `/etc`). Nothing is installed. The names and the path are arguments: nothing about one machine is in the code.

| What | How |
|---|---|
| the account | `useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin NAME`: no password (locked), no sign-in, no home |
| the group | `groupadd --system GROUP`, and the login put in it (`usermod --append --groups GROUP LOGIN`) |
| the rule | `/etc/sudoers.d/server-tools-service-account`, mode 0440: `LOGIN ALL=(NAME) NOPASSWD: CARD`, checked with `visudo -c -f` before it is put in place |
| with `--read-journal` | the login is also put in the group `systemd-journal` (`usermod --append --groups systemd-journal LOGIN`), so that it reads the journal; refused (229, nothing changed) when the machine has no such group; run again it says `in the group systemd-journal already` |
| with `--any-command` | the rule is `LOGIN ALL=(NAME) NOPASSWD: ALL` instead of naming card: the login may run **any** command as the account, with no password (still nothing as root). For `server-run --run-as` and `server-copy --run-as`, which run their commands on the server as the account. `--card` is still given and checked, and not used in the rule. Run again with or without it, the rule that says something else is replaced (said) |

- **What the rule allows, and what it does not:** the login runs the one program at that path as the account, with no password: `sudo -n -u miao /data/work/server-tools/current/card ...`.
  Any other program as the account, card as root and anything else as root is refused by sudo. Card can start a job (`card run -- COMMAND`), and that runs as the account too:
  the rule is as wide as card's own commands, which is what it is for.
- **The group is only the group.** The folders and files that hold logs must be given to it (group `GROUP`, mode 0640, a folder 0750): that is not done here. Each tool that keeps a log
  does it, when it is given the group: `server-boot add --log-group` (a program's log), `server-boot mount add --group` (a memory disk) and `server-setup log-folders --log-group` (the command log).
  The journal is read through `systemd-journal` instead: that is `--read-journal`. Card's own job logs (`output/N.log` in card's folder, 0600 in a folder only the account enters) stay private to the account
  on purpose, and card has no verb that prints one: the login reads them only as root, with his own sudo (tried 21 December 2026, round 1 of the account tests).
- **It looks first and changes nothing (229)** when it is not root, when a name is not a plain one (small letters, digits, `_` and `-`, starting with a letter), when the account and the
  login are the same or either is root, when the card path is not a whole path of plain characters (letters, digits, `_ . + -` and `/`), when the login has no account on the machine, or
  when the account is there already but is not a service account (it signs in, has a password, is number 0, is in a group as good as root, or has a home other than `/nonexistent`): such an account is **never changed**; and when another account than root could change the card, or a folder on the way to it (the line that mends it is given).
- **Run again** it makes only what is missing; a rule that says something else is replaced (said). A step that fails is said and what was made before is kept (230): run it again.
- **`--home FOLDER`** (21 December 2026; qiang's guidance, Squirrel: "do give miao a real home"; written by Miao, tasks 182 and 183): the account gets a real home, so that a program run as it finds `~/.NAME.conf` there (through `sudo -n -u miao` `HOME` and `SHELL` come from the account's passwd entry). The home is **root's and cannot be written by the account**: the folder is made first by `install -d -o root -g root -m 755 FOLDER`; an account made now gets it as its home (`useradd --home-dir FOLDER`); an account that is there with the home `/nonexistent` is changed by `usermod --home FOLDER`; an account with any other home is refused. A stray cache or history written there fails loudly instead of collecting. **Refused first, nothing changed (exit 229):** a path that is not a whole plain path (relative, spaces, `//`, `..`, a trailing `/`, `/nonexistent`, empty) or is `/`; a home folder that is there but is not root's or that others can write; **a home whose parent folder is not there, is not root's, or others than root can write without the sticky bit** (an account that owns the parent can rename a full root-owned child in it, sticky bit or not: tried on Lima, `kept-scripts/lima-sticky-rename-try.sh`; a root-owned 1777 parent like `/tmp` is accepted). The folder that cannot be made is exit 230 (`the home folder FOLDER could not be made (...): nothing else was done; run it again`). A rerun says `there already`. Tried on a throwaway clone of the Lima machine set up like virtual Miao (`kept-scripts/try-miao-home.sh`, 21 December 2026): with `/data/work` miao's the step was refused naming the owner; with `/data/work` root's it made the home and changed the account (`2 made, 3 there already`), the second run changed nothing, `sudo -n -u miao -- printenv HOME` read `/data/work/miao-home`, miao read a settings file there, could not write in the home or rename it, and still wrote in its own project folder; a fresh machine got the account made with the home.
- **`--dry-run`** says what would be made and changes nothing. The card path need not exist yet.

Tried on a throwaway Ubuntu 26.04 machine, 21 December 2026 (`kept-scripts/try-service-account.sh`): the real run made all four; the second said "nothing to do"; the login ran
card as the account with no password; another program as the account, card as root and `true` as root were each refused ("I'm afraid I can't do that"); `su miao` said "This account is
currently not available" and, as the login, asked for a password it cannot be given; an account with the shell `/bin/bash` was refused and left as it was.

### hold

`hold` keeps the server's NVIDIA driver, and the kernel it was built for, from being replaced unasked (by
unattended-upgrades, or an upgrade by hand), so that a reboot never leaves the card without its driver. What it holds:
every installed package whose name begins `nvidia`, `libnvidia` or `linux-modules-nvidia`, and the packages that pull
in the kernel the server boots next (on aws `linux-aws`, `linux-image-aws`, `linux-headers-aws`; on a plain Ubuntu
machine `linux-virtual` and the like).

- `hold status` reads only: each package held or not, and whether our own apt file is there as it should be. Exit 0
  when all are held, the file is right and (on a server with `snap`) snapd's automatic refreshes are held, else 206.
- `hold on` holds what is not yet held (`apt-mark hold`) and writes **our own** apt file,
  `/etc/apt/apt.conf.d/52server-tools-hold`, whose `Unattended-Upgrade::Package-Blacklist` keeps unattended-upgrades
  off the same packages. Ubuntu's own `50unattended-upgrades` is never touched: apt adds the two lists together.
- On a server with `snap`, `hold on` also runs `snap refresh --hold=forever` (snapd's automatic refreshes, which look up the Snap
  Store every 4 hours, stop; a refresh you ask for by name still works), `hold off` runs `snap refresh --unhold` (there is one such
  hold on a machine, so `off` lifts it whoever set it), and `hold status` says `snap refreshes: held` or `NOT held`. With no
  snapd nothing is said or run. Tried on virtual Miao on 16 December 2026: `snap refresh --time` then said `hold: forever`.
- `hold off` lets go only of what `hold on` holds, and removes only our file. It is how a deliberate update starts.
- `--dry-run` says what `on` or `off` would change, and changes nothing. With nothing to change, neither changes
  anything.
- After a change it reads the server again and says what it found. As root the change runs as is; as another user,
  through `sudo -n`, which must not ask for a password.

Tried on a throwaway Ubuntu 26.04 machine (logging in as a user, so through `sudo -n`), 12 December 2026:

```
$ server-setup hold on --dry-run
server-setup: setup-test: hold on: would hold 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold on: would write our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: --dry-run: nothing was changed
$ server-setup hold on
server-setup: setup-test: hold on: held 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold on: wrote our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: hold complete (4 of 4 held, and our file)
$ server-setup hold off
server-setup: setup-test: hold off: unheld 4: linux-headers-generic, linux-headers-virtual, linux-image-virtual, linux-virtual
server-setup: setup-test: hold off: removed our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: setup-test: hold off (none of 4 held, no file of ours)
```

And on virtual Miao (named vmiao in the settings), where the packages were held by hand, reading only:

```
$ server-setup hold on --dry-run
server-setup: vmiao: hold on: would hold 1: linux-aws
server-setup: vmiao: hold on: would write our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: vmiao: --dry-run: nothing was changed
```

### driver

`driver list` reads only: each NVIDIA driver Ubuntu offers the server for compute (`ubuntu-drivers list --gpgpu`),
its kernel modules package, which is installed and which is running, and which one `driver install` would choose.
`driver install` installs one, Ubuntu's own way: `ubuntu-drivers install --gpgpu nvidia:SUFFIX`, then `apt-get
install -y nvidia-utils-BRANCH-server` (or `nvidia-utils-BRANCH`).

- The driver: `--driver NAME`, one that `driver list` shows and an open one (the card needs the open kernel module).
  Without it, the open driver already installed, or else the newest `-server-open` offered.
- A driver counts as installed already only with its utilities (`nvidia-smi` is one) and the modules package that the list names. One that lacks any of them, as an install whose
  second half failed leaves it, is shown as `installed, but not NAME`, and is installed again.
- It refuses, changing nothing: while the hold is on (run `hold off` first, and `hold on` after); while any process
  uses the card; when the server has no `ubuntu-drivers`; and without your OK, given in a dialog on the Mac that names
  the driver and the server (Cancel is the default; nobody answering gives up after 5 minutes).
- `--dry-run` says what it would install, after the same checks, and opens no dialog.
- It never reboots and never holds: when it is done it says so, and what to do next (reboot, `server-setup check`,
  `server-setup hold on`). The install is given 30 minutes.
- **`--packages FOLDER`** (a folder that `packages fetch` made, by its whole path on the server: a drive plugged into it): the driver comes
  from that folder and from nowhere else, with no network. Three things differ from the above. (1) The read asks `ubuntu-drivers list` with the
  folder as apt's only source, so the drivers offered, and the one chosen, are the folder's: one that offers none, or not the driver named,
  is refused (exit 210) with what it does offer; it must hold the driver's own package `nvidia-driver-NAME` (see "packages"). (2) After the
  checks above and before the OK, one more call looks at the folder as root: it is checked against its own list (exit 188 when a file is not
  as listed, when apt cannot read its index, or when the look cannot be made) and apt is asked whether `nvidia-headless-no-dkms-NAME`, the
  modules package the list names and the utilities can each be installed from the folder alone (exit 189 names what cannot). (3) The install
  runs `ubuntu-drivers install --gpgpu` and the `apt-get install` of the utilities with the folder as their only source: a file of apt's
  options in a temporary folder on the server, named to them by `APT_CONFIG`, and removed at the end. The server's own package sources and
  lists are neither read nor changed, and the folder's path reaches the server only as an argument. `--dry-run` does the read and the look,
  says how many packages would come from the folder, and opens no dialog. `driver list` does not take the flag.

On virtual Miao, 12 December 2026 (reading only; the hold is on there):

```
$ server-setup driver list
server-setup: vmiao: driver: nvidia-driver-595-server-open (modules linux-modules-nvidia-595-server-open-aws): installed, running 595.112.07
server-setup: vmiao: driver: nvidia-driver-620-server-open (modules linux-modules-nvidia-620-server-open-aws)
server-setup: vmiao: driver: nvidia-driver-580-server-open (modules linux-modules-nvidia-580-server-open-aws)
server-setup: vmiao: driver: nvidia-driver-595-server (modules linux-modules-nvidia-595-server-aws): not open
…
server-setup: vmiao: driver install would choose nvidia-driver-595-server-open (installed already)
$ server-setup driver install --driver nvidia-driver-620-server-open --dry-run
server-setup: vmiao: the hold is on: run server-setup hold off first, and hold on after; nothing was installed
```

A real install has not yet been run by this command: it waits for a GPU server where the driver may change (see
"Known limitations").

### update

`update` brings the server's packages up to date deliberately, kernel and NVIDIA packages included, and reboots it,
so that the hold never has to be broken by hand. In order, stopping at the first thing wrong:

1. It reads the server once: what a full upgrade would change, the packages held that have a newer version offered,
   the kernel booted next and its NVIDIA module, the driver installed and running, and the hold.
2. It refuses while a process uses the card (212). With nothing to change and the newest kernel running it says so
   and stops. It looks then at what an update before it may have left: a hold that is off is put back (207 if that fails), and a next kernel without the driver's NVIDIA module is said (216: do not restart). Where packages are not set up whole (`dpkg-query`: unpacked, half configured), as an upgrade that failed or was cut off leaves them, it names them, says not to restart, and ends with 215:
   `sudo dpkg --configure -a` there (and where that says that a package is missing, `sudo apt-get -f install`, with `n` for an answer if it would remove the NVIDIA driver or a kernel, as it does where the missing one is nowhere to be had; or its .deb from the folder), then `update` again. With something to change too it says so first of all, before any other refusal and in a dry run, and goes on, as it is to finish them. The same where apt refuses beside them (its own advice, to fetch from the network, is not given), and for one that is only half installed it says to install it anew first.
3. `--dry-run` says how many packages would change (new, upgraded, removed), each held package with a newer version,
   and that the hold would be let go and put back and the server rebooted; it opens no dialog. (It counts from the
   package lists as last fetched; the update itself fetches them first.)
4. **As it restarts the server, it asks whose work that would cut off** (28 December 2026): a job that runs or waits, a `card hold` (your own too: end it first), a reservation, a run of `server-job`. With any of them it is
   refused (212) before anything is changed, in a dry run too. What cannot be told is said in the dialog.
   **So it is where the server is to go down by itself,** as nothing runs in those minutes and the power would go in the midst of the upgrade: a `shutdown` that was asked for (systemd's `/run/systemd/shutdown/scheduled`), or a stop that `card stop-after` planned. The message names `shutdown -c` or `card cancel-stop`. `driver install`, `first-boot` and `update --here` ask the same; where card cannot be asked for its plan these three say so in a note, and go on.
   Then it asks your OK in a dialog on the Mac, naming the server and how many packages change (213 without it).
5. It lets the hold go, fetches the package lists and makes the full upgrade (`apt-get update`, then `apt-get -y
   dist-upgrade`, keeping your own config files). It has no limit of its own, and says every five minutes that the upgrade still runs. If it fails, the hold is put back (215), and it says why, by dpkg's own lines (a full `/boot`, say), which packages are not set up whole now, and what is typed to have them so: the same upgrade again would fail in the same way.
   Ctrl-C or a closed window ends it here only: apt may go on there with the hold off, and it says so (130). **After any ending but "done": do not restart the server, run `update` again;** the message says it too.
6. It checks that the kernel booted next has the NVIDIA module of the installed driver, that the upgrade did not take that driver away, and that no package was left half set up; if not, it puts the hold back
   and does not reboot (216; 215 for the packages).
7. It puts the hold back (`hold on`), and asks about work there once more: what has begun meanwhile is not cut off, nor is the server restarted where that can no longer be told. It says then (212) that the upgrade is
   made, the hold on, and the restart yours to make once that work has ended. Else it reboots the server over ssh, and waits for it to come back with a new boot id,
   for at most 10 minutes (217).
8. It reads the server again: the kernel running must be the one it expected, the driver running the one installed,
   and the hold complete (218 if not). Then it says to run `server-setup check`.

**At a machine with no network: `update --here --packages FOLDER`** (23 December 2026). The closed machine cannot be reached from a Mac, so
its update is run at its own keyboard, as root (`sudo server-setup update --here --packages FOLDER`), from a folder that `packages fetch` made,
on a drive plugged into it. It needs no settings file and makes no ssh call. It is the update above with these differences:

- Every question apt is asked is asked with the folder as its only source: what a full upgrade would change, each held package's newer
  version, and the upgrade itself. The machine's own package sources and lists are neither read nor changed, and nothing is fetched.
- Before anything is changed, the folder is looked at (see "packages"): it must be as its own list says (188, also when apt cannot read its
  index).
- **Then it works out what the upgrade would leave, and refuses one that would leave the card without its driver** (184, nothing changed, in a dry
  run too; 23 December 2026). It simulates the full upgrade from the folder as it will really be made, the hold let go (against a copy of dpkg's
  record in its own temporary folder, in which `hold` is made `install`: apt 3.2 does not show held packages to `--ignore-hold`), and reads
  from it: the driver's version afterwards (the new version of `nvidia-headless-no-dkms-*` or `nvidia-driver-*`, else today's); the kernel
  booted next afterwards (the newest of today's and those it would newly install); and that kernel's NVIDIA module, which is the version its
  `linux-modules-nvidia-*` package needs of `nvidia-kernel-common-*`, or today's module where the kernel and its modules package stay, or
  none. When they agree it says so (`after the upgrade the kernel booted next would be KERNEL, with the NVIDIA module VERSION, as the
  driver`) and goes on to ask for the word. When they do not, it says which kernel, which module and which driver, and stops; likewise
  when the upgrade would remove the driver, or when this cannot be worked out. With no NVIDIA driver installed nothing is worked out.
  **Why it matters:** asked for a full upgrade, apt keeps the driver's packages back when upgrading them would mean removing an older kernel's
  modules package, and brings the new kernel all the same, which would then start without a module. Seen with apt 3.2.2 in a simulation on
  Ubuntu 26.04.1 (23 December 2026): from driver 595.58.03 with kernel 7.0.0-14, a full upgrade brings kernel 7.0.0-48 and keeps eight NVIDIA
  packages back. The check made after the upgrade (216) stays, for what a simulation cannot foresee. `update` over ssh has only that one.
  Not yet tried on a machine with a card.
- Your OK is a typed word, `update`, at the keyboard (213 without it), not a dialog.
- **It can take half an hour or more, has no limit of its own, and says every five minutes that it still runs. No stop cuts it off:** Ctrl-C, a closed window or a kill is heard once the upgrade has ended and the hold is back, and it says then that a
  stop was asked for (the exit code is the update's own). Never switch the machine off meanwhile.
- **It does not restart the machine.** When the upgrade is made, the next kernel's NVIDIA module matched (216) and the hold put back (207 if
  it is not complete afterwards), it says to restart, then to run `server-setup accept --here`.
- **Once the upgrade is made nothing asks for the folder:** its drive may be gone by then. Where the machine cannot be read again all the
  same, the hold is put back first, and it says not to restart: whether the next kernel has the driver's module is not known (207). Run
  it again then: with nothing left to change it looks at that module (216) and puts back a hold that is off, without asking for the word.
- It refuses, changing nothing: without root, or when the machine cannot be read (185); while a process uses the card, or the machine is to go down soon (212); and while the
  system disk is read-only under its layer (244), when it also says the order to follow: close the private drives; `read-only off --here` and
  restart; this update; restart; `accept --here`; `read-only on --here`.
- `--dry-run` reads and looks, says what would change, and asks nothing. `--here` and `--packages` go only together; `update` over ssh takes
  neither.

**Under `read-only on` it is refused** (244; `driver install` and `first-boot` too): what it installs would be in the memory layer and gone at the next start, while a new kernel would stay on
`/boot`, which is writable. The whole way:

1. At the machine: `sudo ./server-setup read-only off --here`, then restart.
2. From the Mac: `server-setup update` (it restarts the machine), then `server-setup check`.
3. At the machine: `sudo ./server-setup read-only on --here`, restart, then `read-only status --here` and `no-traces status --here`.

Tried so on a throwaway machine with a real kernel update in it, 20 December 2026: the new kernel ran, the hold was back on, and both `status` passed. **Never run `apt` by hand under `read-only
on`.** Tried too: the upgrade broke off, the new kernel stayed on `/boot`, and after `read-only off` the machine started it with only the boot image's few drivers, laid over
`/usr/lib/modules` in memory; a second upgrade then seemed to go well and was gone at the restart. The way out, with the disk writable: `sudo umount -l /usr/lib/modules`, then `sudo apt-get
install --reinstall` with the installed packages that have the running kernel's number in their names (`dpkg -l "linux-*$(uname -r | sed s/-generic//)*"`, the lines that start with `ii`),
then restart.

On the throwaway Ubuntu machine, 13 December 2026, after an update the night before:

```
$ server-setup --settings lima/servers.conf update --dry-run
server-setup: setup-test: update: nothing to update, and the server runs its newest kernel: nothing was changed
```

On virtual Miao, 13 December 2026, with the card emptied first (the list of packages held cut short here):

```
$ server-setup update --dry-run
server-setup: vmiao: update: would change 12 packages (2 new, 10 upgraded, 0 removed)
server-setup: vmiao: update: then the hold put back, and a reboot (running kernel 7.0.0-1018-aws now)
server-setup: vmiao: update: from the package lists as last fetched; the update fetches them first
server-setup: vmiao: --dry-run: nothing was changed
$ server-setup update
server-setup: vmiao: update: upgraded
server-setup: vmiao: update: the kernel booted next, 7.0.0-1021-aws, has the NVIDIA module 595.112.07, as the driver
server-setup: vmiao: hold on: held 14: libnvidia-cfg1-595-server, libnvidia-compute-595-server, linux-aws, …
server-setup: vmiao: hold on: wrote our file /etc/apt/apt.conf.d/52server-tools-hold
server-setup: vmiao: hold complete (14 of 14 held, and our file)
server-setup: vmiao: update: rebooting vmiao (boot 8f0b40c2-b7e7-4344-a077-f84b6949a72a)
server-setup: vmiao: update: waiting for vmiao to come back (at most 10 minutes)
server-setup: vmiao: update: back: running kernel 7.0.0-1021-aws, driver 595.112.07
server-setup: vmiao: update: done: the new kernel runs and the hold is on; now run server-setup check
```

From the start, the dialog included, to `done`: 76 seconds. The card must be empty: a service card left loaded after a job
counts as in use (212). A short card job that uses no service makes card stop it.

### log

`log` keeps a record on the server itself of what is done there, beside server-run's log on the Mac, with two tools
from Ubuntu's archive: **tlog** records what a person at a terminal sees (typed input is not kept, so no password is),
and **auditd** records every program started, by anyone, with its whole command line, its time, the account it ran as
and the account that logged in behind it, through sudo too.

- `log status` reads only, and says nine things: tlog and auditd installed; our four files there as `log on` writes
  them (the session wrapper `/usr/local/sbin/server-tools-session`, the ssh setting
  `/etc/ssh/sshd_config.d/60-server-tools-log.conf`, the line that makes `/run/utmp` at every boot
  `/etc/tmpfiles.d/server-tools-utmp.conf`, and the audit rule `/etc/audit/rules.d/60-server-tools.rules`); tlog able
  to record; auditd running with our rule; the audit log's ceiling ours; and Ubuntu's message of the day off for ssh
  sessions. Exit 0 when all nine are, else 219.
- `log on` asks your OK in a dialog on the Mac, then installs what is missing and sets up the rest in one go. Every ssh
  session of the settings file's user then goes through our wrapper: a session that sends a command (every tool here)
  runs it exactly as before, its output, errors and exit code unchanged; a person at a terminal is recorded by tlog, or,
  if tlog cannot record, still gets a shell, told the session is not recorded. The audit log is kept to 10 files of
  200 MB (about a day on vmiao), the oldest dropped. Ubuntu's message of the day is turned off for every ssh session:
  it ran about 50 programs at every tool call; people lose its banner (`run-parts /etc/update-motd.d` shows it).
- **The ssh setting is made safely**: before sshd is reloaded, a timer is set to take the setting out again in two
  minutes, and only a new ssh call that comes through the wrapper stops it. If that call fails, `log on` says so (222)
  and the setting goes by itself, so nobody is shut out.
- `log off` takes away exactly what `log on` set up, with no dialog: our four files, the setuid, the audit log's
  ceiling (back to the values `log on` found) and the message of the day (back on). tlog and auditd stay installed. Refused under `read-only on` (244), where the next start would undo it.
- `--dry-run`, with `on` or `off`, says what it would change, and changes nothing.
- **`log on --packages FOLDER`** takes tlog and auditd from a folder of packages on the server (a drive plugged into it; `server-setup
  packages fetch` made the folder) and from nowhere else, so the step needs no network. FOLDER is the folder's path on the server and begins
  with `/`; it goes there as an argument, never as text in a script, so it may hold spaces and quotes. After the read, and before your OK is
  asked, one more ssh call **looks at the folder**: `packages check`'s own code is run there by the server's `python3` (a wrong checksum, a
  missing file or a file too many refuses with **exit 188** and the check's own lines), then apt is asked, with the folder as its only
  source, whether it could install each missing package from it; one it could not is named, **exit 189**. Nothing is installed or changed
  in either case, and the OK is not asked. The change then gives apt that folder alone: through a link in a temporary folder, with lists
  and a cache of its own, so the server's own sources and package lists are neither read nor changed; the temporary folder is removed.
  When both packages are installed already it says so and does not look at the folder. `--dry-run` does the look and says how many
  packages would come from the folder. Without the flag, `log on` is as before (apt over the network).

With the flag, on the Lima machine `setup-test` (where both packages are installed already), 23 December 2026:

```
$ ./server-setup --server setup-test log on --packages "/tmp/pkg-try/drive it's \$HOME/packages" --dry-run
server-setup: setup-test: log on: tlog and auditd are installed: nothing is taken from /tmp/pkg-try/drive it's $HOME/packages
server-setup: setup-test: log on: would write /usr/local/sbin/server-tools-session
...
server-setup: setup-test: --dry-run: nothing was changed
```

The look itself, tried there the same day with a folder fetched for another small package: as listed, `5 packages as listed (resolute
arm64, made 2026-12-23T10:16:50Z)`; a package not in the folder, `not in ... on the server, or something it needs is not: cowsay`
(189); one byte of a package changed, `is not the file listed: its SHA-256 is different` (188); and the install from the folder alone
worked, leaving no temporary folder. It has not yet been run on a server where tlog and auditd are missing.

**Reading the logs**, on the server, through `server-run SERVER 'COMMAND'` or at a terminal there:

```
journalctl -t tlog-rec-session -o cat -n 5                    # the newest recorded pieces, one JSON line each
sudo ausearch --input-logs -k server-tools-exec -i -ts today   # every program started today, by whom
sudo aureport --input-logs -x --summary -ts today              # the programs started today, counted
```

Each recorded piece names its session (`rec`), the user, and what was shown (`out_txt`); what was typed is not kept.
Give `ausearch` and `aureport` `--input-logs`: through server-run they would otherwise read their standard input and
find nothing. Playing a session back with `tlog-play` needs a terminal of its own and has not yet been tried here.

On the throwaway Ubuntu machine, 13 December 2026, with the OK given in the dialog (`log status`'s nine lines, which
follow, cut short here):

```
$ server-setup --settings lima/servers.conf log on
server-setup: setup-test: log on: the change was made; our ssh setting is taken out again by itself in two minutes unless a new ssh call proves it
server-setup: setup-test: log on: a new ssh call came through our wrapper: our ssh setting is kept
…
server-setup: setup-test: log complete (9 of 9)
$ server-setup --settings lima/servers.conf log off
server-setup: setup-test: log off: the change was made
server-setup: setup-test: log off: done: none of our files, Ubuntu's message of the day on again; tlog and auditd stay installed
```

### The offline kit: block, names, memlog and freeze

For a test of a program that should need no internet (a model served offline, Open WebUI): stop the server's outgoing
connections for a while and see what tried to get out and who asked for names, then record exactly what the server has,
so another can be set up the same. Each verb is one or two ssh calls as the settings file's user, as root by `sudo -n`
where it must be (as `log` is). Nothing here is kept on the server past a reboot.

- **`block on [--minutes N]`** asks your OK in a dialog on the Mac (it stops every project's outgoing connections on
  the server, the card's jobs included), then sets an nft table that drops and logs, with the user id behind it, every
  new outgoing connection (the loopback and answers to connections made to the server, such as our ssh, still pass,
  and so does the renewal of the server's own address by DHCP, udp from port 68 to port 67: without it a long block
  could lose the address, and ssh with it),
  and two audit rules that record the program behind each connect. A timer takes all of it away by itself after N
  minutes (default 90). Then a new ssh call proves we still get in; if it does not, `block on` says so (226) and the
  block still goes at its time. Already on: nothing changes. `--dry-run` says what it would do, with no dialog.
- **`block keep`** cancels the timer: the block stays until `block off` or a reboot (224 when it is not on). It says `kept` once it has looked: where the timer
  still runs, or the block goes at that very moment, it ends 225 with why. **`block
  off`** takes the table, the rules and the timer away (`--dry-run` says what it would end). **`block status`**: on or
  off, since when, and when it goes by itself.
- **`block report [--out FOLDER]`** reads only, and works after `block off`: every attempt the last block stopped,
  counted by place (address, port, protocol), most first, with the user behind it and the programs that called
  connect() there. A packet sent with no connect() (systemd-resolved's own lookups do this) has its user only. **Where nobody could
  see the programs** (auditd does not run, its rules are not loaded, its log cannot be read) it says that they are not known, and why, and ends 225. Last, who
  asked systemd-resolved for names (the connects to 127.0.0.53 port 53), which the name watch cannot tell. With
  `--out`, the same lines go to a new file `block-report-SINCE.txt` in FOLDER (made if missing), never over another.
- **`names start [--minutes N]`** watches every name looked up through systemd-resolved (`resolvectl monitor`, in a
  service of its own) and stops by itself after N minutes (default 90); `names stop` stops it sooner; **`names report
  [--out FOLDER]`** counts the names asked since it began, by name and type, and with `--out` writes them to a new file
  `names-report-SINCE.txt`. **"No name was looked up" is said only of a watch that ran** until its time was over or `names stop`; of one that ended by itself (systemd-resolved went away, say) or did not begin it says that it is not known, and why, and what
  was seen until then (228). `names start` looks after a second whether the watch still runs.
- **`memlog start [--minutes N]`** records, every 5 seconds, the main memory in use (total less what is available), the
  swap in use and the card's memory in use (`nvidia-smi`; none where there is no card), in a service of its own
  (`server-tools-memlog`) that writes `/run/server-tools-memlog.csv` (gone at a reboot) and stops by itself after N
  minutes (1 to 1440, default 90); already sampling: nothing changes. `memlog stop` stops it sooner. **`memlog report
  [--out FOLDER]`** reads only: how many samples, the peak of each with the time it was first seen, and any program the
  kernel killed for lack of memory (`journalctl -k`); with `--out` it writes, on the Mac, new files
  `memlog-report-SINCE.txt` and `memlog-SINCE.csv` in FOLDER, never over another. Whether a peak is too high is yours to
  judge: the tool only records. `--dry-run` is refused for `memlog`.
- **`freeze --out FOLDER [--models PATH]... [--checksums]`** reads only and writes **on the Mac**, in FOLDER (made if
  missing), two new files: `freeze-YYYY-MM-DDTHHMMZ.txt`, the system and kernel, the card and driver, every Debian
  package with its version, and every Python environment under the server's `projects` folder with its packages (read from its files by the system's Python, as the account that could change them: no program
  of the environment is run, and no pip is needed); and `models-YYYY-MM-DDTHHMMZ.tsv`, each file under each `--models PATH` with its
  size and time, and with `--checksums` its SHA-256 (slow: up to 6 hours is allowed; run it in the background). If
  either name is taken, both take `-2`, `-3` and on. A `--models` path not on the server is said, the rest written, and
  the exit is 230. `--models` must be given from `/`.

On the throwaway Ubuntu machine, 13 December 2026, its block of 12:01Z ended; scratch paths shortened to `…`:

```
$ server-setup --settings lima/servers.conf block status
server-setup: setup-test: block: off (the last block ran from 2026-12-13T12:01:48Z to 2026-12-13T12:02:30Z)
$ server-setup --settings lima/servers.conf block on --minutes 15 --dry-run
server-setup: setup-test: block on: would block and log every new outgoing connection from setup-test for 15 minutes, with the program behind it; nothing was changed
$ server-setup --settings lima/servers.conf block keep
server-setup: setup-test: block keep: the block is not on
$ server-setup --settings lima/servers.conf block report
server-setup: setup-test: block report: since 2026-12-13T12:01:48Z, until 2026-12-13T12:02:30Z: 41 packets blocked, to 3 places
server-setup: setup-test: block report:  28  192.168.5.2 port 53 (tcp), from systemd-resolve (no connect was seen: it sent without one)
server-setup: setup-test: block report:  11  192.168.5.2 port 53 (udp), from systemd-resolve (no connect was seen: it sent without one)
server-setup: setup-test: block report:   2  93.184.215.14 port 443 (tcp), from claude-test: /usr/bin/python3.14
server-setup: setup-test: block report: names were asked of systemd-resolved by: /usr/bin/getent (4)
$ server-setup --settings lima/servers.conf names start --minutes 5
server-setup: setup-test: names start: watching every name looked up through systemd-resolved on setup-test, for 5 minutes; then it stops by itself (names stop to stop it, names report to see them)
$ server-setup --settings lima/servers.conf names report --out …/names
server-setup: setup-test: names report: since 2026-12-13T13:28:52Z, still watching: 2 lookups of 2 names
server-setup: setup-test: names report:    1  example.org AAAA
server-setup: setup-test: names report:    1  example.net AAAA
server-setup: setup-test: names report: written to …/names/names-report-2026-12-13T132852Z.txt
$ server-setup --settings lima/servers.conf names stop
server-setup: setup-test: names stop: stopped (names report to see what was looked up)
$ server-setup --settings lima/servers.conf freeze --out …/freeze --models /usr/share/doc/adduser --models /data/nowhere
server-setup: setup-test: freeze: written …/freeze/freeze-2026-12-13T1328Z.txt: Ubuntu 26.04.1 LTS, kernel 7.0.0-48-generic, no NVIDIA card; 687 Debian packages; no Python environment
server-setup: setup-test: freeze: written …/freeze/models-2026-12-13T1328Z.tsv: 17 model files, 0.0 GB, without checksums
server-setup: setup-test: freeze: /data/nowhere is not on setup-test: nothing was recorded for it
```

`block on` itself has not yet been run through server-setup (it waits for your OK in the dialog); its server side was
tried by hand on the same machine (on, a new ssh call through, a lookup and https blocked, keep, off, and a block of one
minute ending by itself).

