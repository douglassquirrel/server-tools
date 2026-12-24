# work-backup

```
sudo ./work-backup --drive CODE [--new-drive] [--allow-deletions] [--dry-run]
```

For a machine with no network whose work is on one disk, `/data/work`. Once a month it copies the work worth keeping onto one encrypted drive: what is new or changed since the last run. It asks for the drive's passphrase, unlocks it, copies, checks,
and **locks it again however the run ends** (Ctrl-C, Ctrl-\, a closed window and a kill included; a second Ctrl-C does not cut the locking off). Ctrl-Z does nothing: a paused run would leave the drive open. **Unplug the drive only after "is locked: you can unplug it"**, which is said only when this run has locked it; "NOT locked" means restart the machine first. It runs at the machine itself, as root, at a terminal. The machine's own files are only read.

**The drive** is made once by hand: encrypted, with a label of its own kind, `b` and two or three digits, and ext4 inside. **This erases it:**

```
sudo cryptsetup luksFormat --type luks2 --label b01 /dev/disk/by-id/usb-...
sudo cryptsetup open /dev/disk/by-id/usb-... b01
sudo mkfs.ext4 -q -m 0 /dev/mapper/b01
sudo cryptsetup close b01
```

The command finds it by that label and wants nothing else on it. The first run needs `--new-drive`; any other run refuses a drive that has no backup of ours on it, so that a wrong drive is not written on.

**What is copied:**

- What each project names in **`backup.list`**, at the top of its current release (`/data/work/NAME/current/backup.list`): a path a line, inside `/data/work/NAME`, `#` for a comment. Refused: a whole path, `..`, and `releases`, `current`, `cache`, `envs` and
  `models`. A wrong line leaves that project out, NOT OK, and the others are copied.
- What **`/etc/work-backup.conf`** names besides, `ALSO=PATH`. The file is needed, with at least one `NEVER=PATH`: **what is never copied, whatever a list says.** Paths are from `/data/work`:

  ```
  NEVER=chat-page/data
  NEVER=pictures/likenesses
  ALSO=card-queue/usage.log
  ```

**Why nothing private gets there.** It refuses (3) while a private drive is open, or when one has been opened since the machine was started: restart first. `/data/work` must be one plain disk, with nothing laid over it. That disk is opened once, and all is
reached from that opening, never through a link or onto another disk. The drive must be encrypted, with a `b` label, and on none of the machine's own disks. **What this cannot see is something private that a project itself wrote into a folder on its list.**

**How it copies.** Each file is written beside its place, read back from the drive, compared, and only then put in its place, so a drive pulled out half way still holds the last good copy of every file, and the next run goes on. A file that changes while it is
copied is NOT OK and is not kept. At the end every other file on the drive is read and compared too; one that is damaged is copied afresh at the next run. Links are not followed. Room is looked at before anything is written.

**What is no longer copied stays on the drive** and is listed: as gone from the machine, or only as not among what is copied now (taken out of a list, say). `--allow-deletions` shows it, says how much of it is gone from the machine, asks for `yes`, and takes it off. That comes before the look at the room, so it can clear a full drive.

On a throwaway Ubuntu machine with a pretend USB drive, 24 December 2026 (some lines left out):

```
$ sudo ./work-backup --drive b01 --new-drive
work-backup: ok: private drives since the start: none (expected none)
work-backup: ok: /data/work: one plain disk, /dev/vdb1 (expected one plain disk)
work-backup: ok: the backup drive: b01, encrypted, PSSD T7, S5TXNS0T22222A (expected one, encrypted, and none of the machine's own disks)
work-backup: type the passphrase of b01: nothing is shown as you type
Enter passphrase for /dev/sda:
work-backup: b01 is unlocked
work-backup: ok: the list of wb-film: 1 path (expected a list that can be used)
work-backup: to note: never copied, by /etc/work-backup.conf: wb-chat/data
work-backup: to copy: 4 new, 0 changed, 20.0 MiB; 0 as they were; the drive has 152.5 MiB free
work-backup:   new: wb-film/clips/one.mp4
work-backup: ok: copied and read back: 4 files, 20.0 MiB (expected 4 files)
work-backup: ok: the files that were on the drive already: 0 read and compared (expected as they were written)
work-backup: on the drive now: 4 files, 20.0 MiB; 132.4 MiB free
work-backup: work-backup passed: 6 ok, 4 to note
work-backup: the record of this run is on the drive, in work-backup/runs/2026-12-24T134229Z.txt
work-backup: b01 is locked: you can unplug it
```

**If the machine is dead,** any Linux machine opens the drive, with nothing of ours: one started from an Ubuntu USB stick will do. A Mac cannot. The files are in ordinary folders, by project, readable by root:

```
sudo cryptsetup open /dev/disk/by-label/b01 b01
sudo mkdir -p /mnt/b01
sudo mount -o ro,nosuid,nodev /dev/mapper/b01 /mnt/b01
sudo ls /mnt/b01/work-backup/files
```

`work-backup/CONTENTS` beside them has a line for each file, with its SHA-256. **Without the passphrase the drive is lost for good:** keep it on paper, away from the drive and the machine.

| Code | Meaning | What to do |
|---|---|---|
| 0 | all is well (or `--dry-run`: nothing stands in the way) | unplug the drive |
| 1 | finished, but something is NOT OK | read its line |
| 2 | wrong arguments | `--help` |
| 3 | refused: nothing was changed | the line that is NOT OK says why |
| 4 | stopped half way: the drive full or gone, or stopped by hand; or the drive could not be locked | put it right and run it again; not locked: restart the machine first |
