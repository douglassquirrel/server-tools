"""server-setup block: the outgoing block on a server, for offline tests: on, keep, off and status. PLAN.md,
"server-setup: the offline kit", says what it does.
"""
import subprocess
import sys

from servertools import serverdriver, servers

TIME_LIMIT = 120
MINUTES = 90
PROVE = "nft list table inet server-tools-block >/dev/null && echo @@through@@"

ON = """\
set -eu
minutes=$1
if nft list table inet server-tools-block >/dev/null 2>&1; then echo @@already@@; exit 0; fi
cat > /run/server-tools-block-off.sh <<'OFF'
nft list tables >/dev/null 2>&1 || exit 1
nft delete table inet server-tools-block 2>/dev/null || true
if nft list table inet server-tools-block >/dev/null 2>&1; then exit 1; fi          # still there: it is not ended, and nothing says so
auditctl -l 2>/dev/null | grep -c 'key=server-tools-connect' > /run/server-tools-block.rules          # a restart of auditd takes them away
auditctl -d always,exit -F arch=b64 -S connect -F a2=16 -F key=server-tools-connect >/dev/null 2>&1 || true
auditctl -d always,exit -F arch=b64 -S connect -F a2=28 -F key=server-tools-connect >/dev/null 2>&1 || true
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.ended
rm -f /run/server-tools-block.until
OFF
systemctl stop server-tools-block-off.timer 2>/dev/null || true
systemctl reset-failed server-tools-block-off.timer server-tools-block-off.service 2>/dev/null || true
systemd-run --quiet --unit server-tools-block-off --on-active="${minutes}m" --timer-property=AccuracySec=1s /bin/sh /run/server-tools-block-off.sh
date -u -d "+$minutes minutes" +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.until
date -u +%Y-%m-%dT%H:%M:%SZ > /run/server-tools-block.since
rm -f /run/server-tools-block.ended /run/server-tools-block.rules
nft -f - <<'NFT'
table inet server-tools-block {
  chain out {
    type filter hook output priority 0; policy accept;
    oif "lo" accept
    ct state established,related accept
    udp sport 68 udp dport 67 accept
    limit rate 20/second burst 100 packets log prefix "SERVER-TOOLS-BLOCKED " flags skuid
    drop
  }
}
NFT
auditctl -a always,exit -F arch=b64 -S connect -F a2=16 -F key=server-tools-connect >/dev/null
auditctl -a always,exit -F arch=b64 -S connect -F a2=28 -F key=server-tools-connect >/dev/null
echo @@on@@
"""

TABLE = "nft list table inet server-tools-block >/dev/null 2>&1"
ASKED = 'nft list tables >/dev/null 2>&1 || { echo "nft cannot be asked: whether the block is on is not known" >&2; exit 1; }'

OFF = f"""\
set -eu
{ASKED}
if {TABLE}; then echo @@was-on@@; else echo @@was-off@@; fi
if [ -e /run/server-tools-block-off.sh ]; then /bin/sh /run/server-tools-block-off.sh || true; elif {TABLE}; then nft delete table inet server-tools-block || true; fi
if {TABLE}; then echo "the block is still on: nft did not take it away" >&2; exit 1; fi
systemctl stop server-tools-block-off.timer 2>/dev/null || true
echo @@off@@
"""

KEEP = f"""\
set -eu
{ASKED}
if ! {TABLE}; then echo @@not-on@@; exit 0; fi
systemctl stop server-tools-block-off.timer 2>/dev/null || true
case "$(systemctl is-active server-tools-block-off.timer 2>/dev/null)" in inactive|failed|unknown) ;; *) echo "its timer still runs, so the block goes at its time" >&2; exit 1 ;; esac
case "$(systemctl is-active server-tools-block-off.service 2>/dev/null)" in inactive|failed|unknown) ;; *) echo "the block is being ended just now, at its time" >&2; exit 1 ;; esac
if ! {TABLE}; then echo "the block went just now, at its time" >&2; exit 1; fi
rm -f /run/server-tools-block.until
echo @@kept@@
"""

STATUS = f"""\
{ASKED}
if {TABLE}; then echo "@@on@@ yes"; else echo "@@on@@ no"; fi
for part in since until ended; do echo "@@$part@@ $(cat /run/server-tools-block.$part 2>/dev/null)"; done
echo "@@rules@@ $(auditctl -l 2>/dev/null | grep -c 'key=server-tools-connect')"
"""

def _print_out(name, msg):
    print(f"server-setup: {name}: {msg}")

def _print_err(name, msg):
    print(f"server-setup: {name}: {msg}", file=sys.stderr)

def _last_line(text):
    for line in reversed(text.splitlines()):
        if line.strip():
            return line.strip()
    return "it said nothing"

def _ask_ok(name, words):
    argv = ["osascript"]
    for line in serverdriver.DIALOG:
        argv.extend(["-e", line])
    argv.extend(["--", words, "Block"])
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False)
    except OSError as e:
        return False, f"the dialog could not be shown ({e})"

    out = done.stdout.strip()
    err = done.stderr.strip()

    if done.returncode == 0:
        if out == "button returned:Block, gave up:false":
            return True, ""
        if "gave up:true" in out:
            return False, "nobody answered the dialog in 5 minutes"
        return False, "the dialog's answer was not Block"

    if "(-128)" in err:
        return False, "the dialog was cancelled"
    return False, f"the dialog could not be shown ({err})"

def read_status(text):
    facts = {"on": False, "since": "", "until": "", "ended": "", "rules": 0}
    for line in text.splitlines():
        if line.startswith("@@on@@"):
            val = line[len("@@on@@"):].strip()
            facts["on"] = (val == "yes")
        elif line.startswith("@@since@@"):
            facts["since"] = line[len("@@since@@"):].strip()
        elif line.startswith("@@until@@"):
            facts["until"] = line[len("@@until@@"):].strip()
        elif line.startswith("@@ended@@"):
            facts["ended"] = line[len("@@ended@@"):].strip()
        elif line.startswith("@@rules@@"):
            val = line[len("@@rules@@"):].strip()
            if val.isascii() and val.isdigit():
                facts["rules"] = int(val)
    return facts

def _read(settings, server, name):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    done = servers.run_ssh(argv, TIME_LIMIT, input=STATUS)
    if done is None:
        print(f"server-setup: {name} did not answer within {TIME_LIMIT:g} seconds: nothing was read.", file=sys.stderr)
        return None, 203

    if done.returncode == 255:
        msg = (f"server-setup: {name} is not answering over ssh: it may be stopped, starting, "
               "or unreachable from here; nothing was read.")
        print(msg, file=sys.stderr)
        return None, 203

    if done.returncode != 0:
        last = _last_line(done.stderr)
        _print_err(name, f"block: the read failed on the server (exit {done.returncode}): {last}")
        return None, 225

    return read_status(done.stdout), 0

def status(settings, server, name):
    facts, code = _read(settings, server, name)
    if code != 0:
        return code

    if facts["on"]:
        if facts["until"]:
            _print_out(name, f"block: on since {facts['since']}; it goes by itself at {facts['until']}")
        else:
            _print_out(name, f"block: on since {facts['since']}, kept: it goes only with block off or a reboot")

        if facts["rules"] != 2:
            _print_out(name, ("block: but the audit rules that name the program behind each attempt are not "
                              f"loaded ({facts['rules']} of 2)"))
    else:
        if facts["since"] and facts["ended"]:
            _print_out(name, f"block: off (the last block ran from {facts['since']} to {facts['ended']})")
        else:
            _print_out(name, "block: off")

    return 0


def _ask_block(name, minutes):
    words = (f"Block every new outgoing connection from {name} for {minutes} minutes? "
             "Every project's jobs there lose the internet meanwhile; answers to connections made to it "
             "(our ssh) still pass. It goes by itself after {minutes} minutes.".format(minutes=minutes))
    approved, why = _ask_ok(name, words)
    if not approved:
        _print_err(name, f"not approved: {why}; nothing was changed")
        return False
    return True

def _do_change(settings, server, name, minutes):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    full_cmd = f"{cmd} {minutes}"
    argv = servers.ssh_argv(settings, server, full_cmd)
    done = servers.run_ssh(argv, TIME_LIMIT, input=ON)
    if done is None or done.returncode == 255:
        msg = (f"block on: the server stopped answering during the change: the block may or may not be on; "
               f"if it is, it goes by itself within {minutes} minutes; see server-setup block status")
        _print_err(name, msg)
        return 203, False

    lines = done.stdout.splitlines()
    if "@@already@@" in lines:
        _print_out(name, "block on: already on: nothing changed")
        return 0, False

    if done.returncode != 0 or "@@on@@" not in lines:
        last = _last_line(done.stderr)
        msg = (f"block on: the change failed on the server (exit {done.returncode}): {last}; "
               "see server-setup block status")
        _print_err(name, msg)
        return 225, False

    return 0, True

def _prove_ssh(settings, server, name, minutes):
    prove_cmd = PROVE if server["user"] == "root" else f"sudo -n {PROVE}"
    argv = servers.ssh_argv(settings, server, prove_cmd)
    done, why = None, "it did not answer"
    try:
        done = servers.run_ssh(argv, TIME_LIMIT, stdin=subprocess.DEVNULL)
    except servers.SshNotStarted as failed:
        why = str(failed)

    if done is not None and done.returncode == 0 and "@@through@@" in done.stdout.splitlines():
        _print_out(name, "block on: a new ssh call still comes through")
        return 0

    if done is not None and done.returncode != 255:
        why = f"exit {done.returncode}: {_last_line(done.stderr)}"

    msg = (f"block on: a new ssh call did not come through ({why}): "
           f"the block goes by itself within {minutes} minutes")
    _print_err(name, msg)
    return 226

def block_on(settings, server, name, minutes=MINUTES, dry_run=False):
    facts, code = _read(settings, server, name)
    if code != 0:
        return code

    if facts["on"]:
        _print_out(name, f"block on: already on since {facts['since']}: nothing changed")
        return 0

    if dry_run:
        msg = (f"block on: would block and log every new outgoing connection from {name} for {minutes} minutes, "
               "with the program behind it; nothing was changed")
        _print_out(name, msg)
        return 0

    if not _ask_block(name, minutes):
        return 227

    code, made = _do_change(settings, server, name, minutes)
    if code != 0:
        return code
    if not made:
        return 0

    msg = (f"block on: every new outgoing connection from {name} is blocked and logged, with the program behind it, "
           f"for {minutes} minutes; then it goes by itself (block keep to keep it, block off to end it)")
    _print_out(name, msg)

    return _prove_ssh(settings, server, name, minutes)

def block_keep(settings, server, name):
    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, servers.unasked(server), cmd)          # it only tightens: refused beside a private drive, the block's timer would end it in the midst of the session
    done = servers.run_ssh(argv, TIME_LIMIT, input=KEEP)
    if done is None or done.returncode == 255:
        _print_err(name, "block keep: the server did not answer: see server-setup block status")
        return 203

    if done.returncode != 0:
        last = _last_line(done.stderr)
        _print_err(name, (f"block keep: the change failed on the server (exit {done.returncode}): {last}; "
                          "see server-setup block status"))
        return 225

    if "@@kept@@" in done.stdout.splitlines():
        _print_out(name, "block keep: kept: it goes only with block off or a reboot")
        return 0

    _print_err(name, "block keep: the block is not on")
    return 224

def _off_dry_run(settings, server, name):
    facts, code = _read(settings, server, name)
    if code != 0:
        return code
    if facts["on"]:
        _print_out(name, f"block off: would end the block (on since {facts['since']}); nothing was changed")
    else:
        _print_out(name, "block off: the block is not on: nothing to do")
    return 0

def block_off(settings, server, name, dry_run=False):
    if dry_run:
        return _off_dry_run(settings, server, name)

    cmd = "sh -s" if server["user"] == "root" else "sudo -n sh -s"
    argv = servers.ssh_argv(settings, server, cmd)
    done = servers.run_ssh(argv, TIME_LIMIT, input=OFF)
    if done is None or done.returncode == 255:
        _print_err(name, "block off: the server did not answer: see server-setup block status")
        return 203

    if done.returncode != 0:
        last = _last_line(done.stderr)
        msg = (f"block off: the change failed on the server (exit {done.returncode}): {last}; "
               "see server-setup block status")
        _print_err(name, msg)
        return 225

    if "@@was-on@@" in done.stdout.splitlines():
        _print_out(name, "block off: done: new outgoing connections pass again")
    else:
        _print_out(name, "block off: the block was not on: nothing changed")

    return 0
