# leak-check

```
leak-check search [--not-in FOLDER]... [--raw DEVICE]... [--since TIME]
leak-check written [--not-in FOLDER]...
leak-check watch --only-in FOLDER [--only-in FOLDER]... -- COMMAND [ARGUMENT]...
```

Run at a machine itself, as root, after a private session. Nothing is installed, and only Python and the machine's own `logger` and `journalctl` are used.

**`search`: is a word anywhere on this machine?** For tests: a made-up marker word is put in a session's documents, and afterwards it must be nowhere.

- **The words are never arguments.** `sudo` and the command log write every command down, and the search would then find its own command. Type one at the prompt, which shows nothing, or give
  a file of them, one a line: `sudo ./leak-check search < FILE` (that file itself is not counted). A word is 8 to 64 letters, digits, `-` and `_`: take one that occurs nowhere else.
- **It looks in** every disk that is mounted, the real disk and the layer in memory under `read-only on`, every folder in memory (`/tmp`, `/run`, `/dev/shm`), swap on a partition, and the
  journal as `journalctl` reads it. At names, at where links lead, and in files: as it is, as UTF-16, as hex (so the command log writes an argument with a space in it), and unpacked from gz, xz,
  bz2, zst and zip (a Word document is a zip).
- **It proves itself each time.** It puts a random word of its own in each of those places and forms, and takes it away again. If it does not find them all, the search is *not complete* (3).
  One line with that random word stays in the journal.
- **A damaged journal is `cannot be read`, and the search *not complete* (3).** `journalctl` passes over what is damaged, says nothing and ends with 0 (seen with systemd 259 on 27 December 2026: 256 KB
  of noise in a journal of 16 MB, and 229 of its 10,649 entries came), so each journal is looked through by `journalctl --verify` too, up to five times, as one that is being written can fail a look. It reads
  about 20 MB a second. What was found before the damage is still said. If nobody needs that log, take the file away (`sudo rm`) and search again: until then what it holds is not known.
  The line gives the last words of `--verify`: it fails for want of room in `/var/tmp` too. **So is a file named `….journal` or `….journal~` that does not begin as a journal** (its beginning was lost, at a power cut
  say) **or is not root's:** it is searched as a plain file, but its longer lines are packed, and `journalctl` cannot read it, or is not given it. An empty one holds nothing.
- **The word is never printed**: a path that has it in its name says `[word 1]`, since a recording of the terminal would keep it.
- **`--raw DEVICE`** also reads a whole disk from end to end, for what deleted files left. It cannot unpack what it reads that
  way, and on an encrypted drive it finds nothing, rightly. It takes as long as the disk takes to read.
- **`--not-in FOLDER`** leaves a folder out, and says so: the open private drive, where the word belongs, or the models, which are large and never change.
- **`--since TIME`** (`2026-12-26T13:00:00Z`, UTC with its Z, or without seconds) spares the reading of old plain files: for a word made up at that time, as at the start of a trial, it saves reading what has not changed (on a test machine 30 seconds became 3). **Take TIME on the machine itself, with `date -u +%Y-%m-%dT%H:%M:%SZ`, before the word is made up;** a TIME later than the machine's clock is refused (4), with that clock's time. Only the reading of a plain file is spared, and only on ext4, whose change time (ctime) a program cannot set back as it can the modification time, and only where that ctime is more than ten minutes before TIME: a margin for a clock that is behind and for a page written out late. **Always looked at, whatever its age:** every name and link, all that is in memory (`/dev/shm`, `/tmp`, `/run`: a map written through keeps the ctime of its first write), disks of other kinds (FAT, as `/boot/efi`, keeps no ctime at all), a swap file (the kernel writes into it and leaves its ctime), swap partitions and `--raw`. **What is spared is always said** (`to note: not read, as asked: N files on ext4 whose ctime is before TIME less ten minutes ...: this search says nothing of what is in them`), the check's own line adds that its files were made just now, and the last line is `search of what changed since TIME passed`, never `search passed`: it is no word on anything older. A clock that was put back by more than ten minutes defeats it. **Where private material is searched for, `--since` is used only on a machine without a swap file, with TIME taken on that machine** (gardener, 26 December 2026, on 60c231f). **Turn no swap off before the search:** a swap file that is off is no longer known as one, and is spared as any old file, with what was written into it after TIME.

**`written`: what was written since the machine started to the disks that are kept?** For real sessions, which have no marker word. Under `read-only on` that is `/data/work` and `/boot`; a disk that is read-only by now is looked at too, for what was written there before;
each file is listed with its time. `/boot/grub/grubenv` is there after every start: GRUB writes it.
**Each folder too, with a `/` at its end,** in which something was made, renamed or taken away since: a file that was made and deleted again leaves only that, and is not gone from an unencrypted disk. A file whose facts cannot be read is `NOT OK`. On a disk with FAT (`/boot/efi`) only the files' own dates can be looked at, as FAT keeps no time of a change: that is said each time.
**A place that is no disk of this machine** as far as can be told (ZFS, a network folder, one that a virtual machine's host shares) is not looked at, and is named: `NOT OK: NOT looked at: /mnt/models (zfs, no disk of this machine), which can be written: what was written there is not known`, exit 1; one that cannot be written is only noted.
**What it cannot see:** a file that never had a name (a program can ask the kernel for one), what was written straight to a disk below its filesystem, and a disk that was mounted, written to and unmounted again before the look. `cleanroom close` makes this same look, from the moment at which the drive was opened.

On a throwaway Ubuntu 26.04 machine with the command log on, 20 December 2026, the word left by real programs in every way we could think of:

```
$ sudo ./leak-check search
The word to look for (nothing is shown as you type):
leak-check: looking in /, /boot, /boot/efi, /data/work, /dev/shm, /mnt/lima-cidata, /run, /run/user/501, /tmp, and 6 places under /run/credentials
leak-check: NOT OK: word 1: /var/log/old.gzip, unpacked
leak-check: NOT OK: word 1: /var/log/old.xz, unpacked
leak-check: NOT OK: word 1: /var/log/old.zstd, unpacked
leak-check: NOT OK: word 1: /var/log/syslog
leak-check: NOT OK: word 1: /var/log/audit/audit.log, as it is and as hex
leak-check: NOT OK: word 1: /var/log/journal/2a0fc5a6ab9c49efbedbec6cbc15217f/system.journal
leak-check: NOT OK: word 1: /var/tmp/last, in its name
leak-check: NOT OK: word 1: /data/work/chats.db
leak-check: NOT OK: word 1: /data/work/for [word 1], in its name
leak-check: NOT OK: word 1: /data/work/plain.txt
leak-check: NOT OK: word 1: /data/work/report.docx, unpacked
leak-check: NOT OK: word 1: /data/work/wide.txt, as UTF-16
leak-check: NOT OK: word 1: /dev/shm/cache
leak-check: NOT OK: word 1: /tmp/[word 1].txt, in its name
leak-check: to note: 1 packed file could not be unpacked, and was looked at as it is: /var/lib/fwupd/metadata/lvfs/firmware.xml.zst.jcat
leak-check: ok: the check itself: it found its own word in all 12 places and forms it had put it in
leak-check: search NOT passed: 14 places hold a word
```

Then `no-traces on`, `read-only on`, a restart, and a session that wrote the word to `/etc`, `/home`, `/var/tmp` and the journal (found in all of them); and after one more restart:

```
$ sudo ./leak-check search
leak-check: looking in /boot, /boot/efi, /data/work, /dev/shm, /mnt/lima-cidata, /run, /run/rootfsbase, /run/user/501, /tmp, /var/tmp, and 4 places under /run/credentials
leak-check: to note: 1 packed file could not be unpacked, and was looked at as it is: /run/rootfsbase/var/lib/fwupd/metadata/lvfs/firmware.xml.zst.jcat
leak-check: ok: the check itself: it found its own word in all 12 places and forms it had put it in
leak-check: search passed: the word is nowhere in the 133711 files and 5.4 GiB looked at
$ sudo ./leak-check written
leak-check: written since the start, 2026-12-20T11:07:22Z, and kept: 1 file on /boot, /boot/efi, /data/work
leak-check: 2026-12-20T11:07:25Z /boot/grub/grubenv
```

That took 26 seconds for 5.4 GiB. After the files were deleted on a plain disk, `search` passed, and `search --raw /dev/vdb1` still found the word twice: **a deleted file is not gone from an
unencrypted disk.** Under `read-only on` nothing but `/data/work` can hold such remains.

**`watch`: does a command write only where it may?** `search` cannot see what a command wrote and deleted again; `watch` can. It runs the command under Ubuntu's own `strace`, and names every path that the command, or a program it started, wrote, made or renamed to outside the folders given, whether or not it is still there. The command keeps its own input and output. Watch each command once, with made-up material, before it meets private material.

On a throwaway Ubuntu 26.04 machine, 24 December 2026:

```
$ sudo ./leak-check watch --only-in /mnt/client/c07 -- sh -c 'echo a > /tmp/words; rm /tmp/words'
leak-check: NOT OK: /tmp/words: in memory
leak-check: watch NOT passed: the command wrote 1 path that is not in /mnt/client/c07
```

- **While `cleanroom` has a drive open,** what is written under `/data/work` lands on the drive: give `--only-in /data/work` too.
- **Not every path named is a leak:** a program's own lock or mark may be harmless. Read the list, and look at what is in the file.
- **`chroot` is not followed:** what a program writes after it is named as if it had not moved. Look with `search` as well.
- **What it cannot see:** what a service does for the command (`card`, a page, the journal), and what is written through a file that was open before. Look with `search` as well.
- **A sandbox** (bubblewrap) has folders of its own under any name. What is written in one outside the folders given is `NOT KNOWN`, exit 3; a path inside them is taken at its word.
- **A name with no folder** (`mkdir clips`) is taken from the folder that the program was in. Where that cannot be told, the name is `NOT KNOWN`, exit 3.
- **`io_uring`** is a way to write files that `strace` does not see. A command that used it is never said to have passed: exit 3. The line names each ring that was set up, with its size and flags (`2 rings of 256 entries, flags IORING_SETUP_NO_SQARRAY; a ring of 64 entries, flags IORING_SETUP_SQPOLL`), a hint of which program made a ring (libuv, under vLLM and Open WebUI, sets up a ring of 256 for its own list of events), never of what went through it: any ring can carry writes of files. It stays exit 3 all the same. A command that ends with an error has its rings named too.
- **In `/dev`,** a plain file lies in memory and what is written to a whole disk stays there: both are named. The other devices (`/dev/null`, the card's) are passed over.
- `strace`'s record goes through a pipe in memory and is kept nowhere.

**What `search` cannot see:** a file made in `/dev` itself (`/dev/shm` is looked at); a word split in two (a terminal recording may break a line anywhere), packed inside a packed file, or written in another way (a picture, base64); files under a folder
that something else is mounted over; other machines' disks (said as `not looked at`).

| Code | Meaning |
|---|---|
| 0 | `search`: the word is nowhere (with `--since`: in what was read, and the last line says so); `written`: nothing was written; `watch`: the command wrote only in the folders given |
| 1 | `search`: a word was found; `written`: something was written, or a place that can be written was not looked at; `watch`: the command wrote elsewhere |
| 2 | bad arguments |
| 3 | `search`: not complete: something could not be looked at, the check did not find its own word, or it was stopped by hand; `watch`: the command failed, wrote in a sandbox, used `io_uring`, or left no record |
| 4 | refused: nothing was looked at |
