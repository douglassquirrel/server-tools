"""vmiao-server: start, stop and look at a server on AWS, with Squirrel's OK for each start or stop.

PLAN.md, "vmiao-server", says what it does.
"""
import argparse
import base64
import binascii
import hashlib
import hmac
import ipaddress
import json
import os
import re
import stat
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from servertools import drivemarks, serverjobruns, serverpower, servers
from servertools.cardhold import going_on
from servertools.cardstate import after_jobs, held_words
from servertools.cardstopwaits import waits_for
from servertools.serverpower import Answer, NoAnswer, Record, Refused, say, utc

QUERY = ("Reservations[0].Instances[0].{State:State.Name,PublicIpAddress:PublicIpAddress,"
         "LaunchTime:LaunchTime}")
OWN_CODES = {120: 170, 121: 171, 122: 171}
UNREACHED = {121: "it has no line in known_hosts that can be read", 122: "its ssh key cannot be read"}   # by servers.check_reach's codes
EXIT_CODES = """exit codes:
  0    done, or nothing to do
  2    bad arguments
  130  stopped by Ctrl-C or the window closing: what was asked of AWS may go on
  170  the settings file is missing or wrong, or the server has no aws_instance, aws_region,
       aws_secret and hourly_cost, or names several servers and --server names none
  171  the server is refused: not in the settings file, or not in known_hosts
  172  AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY or TOTP_SEED missing or wrong in the environment
  173  not approved: cancelled, the dialog gave up or could not be shown, a wrong or used code
  174  AWS refused or did not answer, or aws is not installed; after a start or a stop the last line says
       what is not known
  175  AWS has no capacity for the server now
  176  the server is in a state this cannot act on, or did not reach the state in time
  177  THE SERVER'S HOST KEY IS NOT THE ONE KNOWN: nothing was written; do not connect
  178  the started server does not answer on its ssh port
  179  the settings file, known_hosts, the record or the code file cannot be written
  180  stop-after: card on the server refused it, or could not be asked
  181  stop --unattended: card has work on the server or a run of server-job goes, or that cannot be told; the OK is kept, but used if it began while the stop was asked again
  182  firewall: the server's firewall keeps this Mac out
  183  let-me-in: the Mac's address is not one public IPv4 address
  184  the command itself failed after a start or a stop was asked for: the last line says what is not known"""

NO_ROOM_CODE = "InsufficientInstanceCapacity"
FAULTS = ("InternalError", "InternalFailure", "ServerInternal", "ServiceUnavailable", "Unavailable", "RequestTimeout")          # AWS's own trouble (EC2's list of server errors): it does not say whether what was asked was taken. So too a code of digits alone, the HTTP status of a front that answered with none
PASSING = ("RequestLimitExceeded", "Throttling", "ThrottlingException", "RequestThrottled", "RequestThrottledException", "EC2ThrottledException")          # asked too often: not taken, and may be asked again
CODE = re.compile(r"[0-9]{6}")
INSTANCE = re.compile(r"i-[0-9a-f]{8,32}")
REGION = re.compile(r"[a-z]{2}(-[a-z0-9]+)+")
SECRET_SET = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
COST = re.compile(r"([0-9]+(?:\.[0-9]+)?) ([A-Z]{3})")
ADDRESS = re.compile(r"[0-9a-fA-F][0-9a-fA-F.:]*")
ADDRESS_LINE = re.compile(r"(\s*address\s*[=:]\s*)(\S*)(\s*)$")
AWS_ERROR = re.compile(r"An error occurred \(([^)]+)\)(?: when calling the \S+ operation)?"
                       r"(?: \(reached max retries: [0-9]+\))?: (.*)")
STATES = ("pending", "running", "stopping", "stopped", "shutting-down", "terminated")
AWS_FORMS = {
    "aws_instance": (INSTANCE, "an instance id: it is i- and hex digits, such as i-0123456789abcdef0"),
    "aws_region": (REGION, "a region: it is letters, digits and '-', such as eu-north-1"),
    "aws_secret": (SECRET_SET, "a secret set's name: it is letters, digits, '.', '_' and '-'"),
    "hourly_cost": (COST, "a cost: write a number and a currency, such as 6.94 EUR"),
}
STEP = 30           # seconds a phone code lasts
CODE_BACK = 60      # a code this old is still taken: one sent in chat takes time to arrive
CODE_AHEAD = 30     # and one this far ahead, for a phone whose clock is a little fast


def aws_settings(server, name, path):
    """The server's instance, region, secret set and hourly rate, from its section of the settings."""
    where = f"vmiao-server: {path}: [server {name}]"
    if all(server[key] is None for key in AWS_FORMS):
        raise Refused(f"{where} has no aws_instance, aws_region, aws_secret and hourly_cost: vmiao-server "
                      "needs all four (see the README)", 170)
    for key, (form, what) in AWS_FORMS.items():
        value = server[key] if server[key] is not None else ""
        if not form.fullmatch(value):
            raise Refused(f"{where} {key} '{value}' is not {what}", 170)
    rate, currency = COST.fullmatch(server["hourly_cost"]).groups()
    return {"instance": server["aws_instance"], "region": server["aws_region"],
            "secret": server["aws_secret"], "rate": Decimal(rate), "currency": currency}


def read_instance(text):
    """The state, public address and last start time from aws's answer to QUERY."""
    try:
        answer = json.loads(text)
        state, address = answer["State"], answer["PublicIpAddress"]
        since = datetime.fromisoformat(answer["LaunchTime"].replace("Z", "+00:00")).astimezone(timezone.utc)
        if state not in STATES or not (address is None or ADDRESS.fullmatch(address)):
            raise ValueError(state)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Refused("vmiao-server: AWS's answer about the server is not in the form vmiao-server knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return {"state": state, "address": address, "since": since}


def running_time(info, now, rate):
    """Minutes since the last start and their cost, for a running server; else (None, None)."""
    if info["state"] != "running":
        return None, None
    minutes = max(0, int(now - info["since"].timestamp()) // 60)
    return minutes, (rate * minutes / 60).quantize(Decimal("0.01"), ROUND_HALF_UP)


def span(minutes):
    """7 h 36 min, or 25 min under an hour."""
    return f"{minutes // 60} h {minutes % 60} min" if minutes >= 60 else f"{minutes} min"


def state_line(name, info, now, rate, currency):
    """The one line `state` prints."""
    minutes, cost = running_time(info, now, rate)
    if minutes is not None:
        return (f"{name}: running at {info['address']} since {info['since']:%Y-%m-%dT%H:%MZ} ({span(minutes)}, "
                f"about {cost} {currency} at {rate} {currency} an hour)")
    words = "pending (starting)" if info["state"] == "pending" else info["state"]
    return f"{name}: {words}" + (f" at {info['address']}" if info["address"] and info["state"] == "pending"
                                 else "")


def state_json(name, info, now, rate, currency):
    """What `state --json` prints."""
    minutes, cost = running_time(info, now, rate)
    return json.dumps({
        "server": name, "state": info["state"], "address": info["address"],
        "since": None if minutes is None else f"{info['since']:%Y-%m-%dT%H:%M:%SZ}",
        "minutes": minutes, "cost": None if cost is None else float(cost), "currency": currency})


def aws_error(err):
    """AWS's error code and words from what aws wrote on stderr; (None, its last line) if not in that form."""
    found = AWS_ERROR.search(err)
    if found:
        return found.group(1), found.group(2).strip()
    lines = [line.strip() for line in err.splitlines() if line.strip()]
    return None, lines[-1] if lines else "(it said nothing)"


def with_address(text, name, address, prog="vmiao-server"):
    """The settings text with the server's address line, and nothing else, given the new address."""
    lines = text.splitlines(keepends=True)
    inside, found = False, []
    for number, line in enumerate(lines):
        if line.lstrip().startswith("["):
            inside = line.strip() == f"[server {name}]"
        elif inside and ADDRESS_LINE.match(line):
            found.append(number)
    if len(found) != 1:
        raise Refused(f"{prog}: the settings file has no one address line in [server {name}] to write the new "
                      f"address in: write it there by hand, address = {address}", 179)
    match = ADDRESS_LINE.match(lines[found[0]])
    lines[found[0]] = match.group(1) + address + match.group(3)
    return "".join(lines)


def known_keys(text, address, port):
    """The (type, key) pairs known_hosts holds for this address and port."""
    host = address if port == 22 else f"[{address}]:{port}"
    keys = set()
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0][0] not in "#|@" and host in fields[0].split(","):
            keys.add((fields[1], fields[2]))
    return keys


def scanned_keys(text):
    """The (type, key) pairs in what ssh-keyscan printed, past its comment lines."""
    return [(fields[1], fields[2]) for fields in (line.split() for line in text.splitlines())
            if len(fields) >= 3 and not fields[0].startswith("#")]


def totp(key, step):
    """The 6-digit code for this 30-second step (RFC 6238 with SHA-1, as phone apps make it)."""
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 1_000_000:06d}"


def read_seed(text, secret_set="SET", prog="vmiao-server"):
    """The key in a base32 seed, as the phone took it: spaces and case do not matter."""
    letters = "".join(text.split()).upper()
    try:
        key = base64.b32decode(letters + "=" * (-len(letters) % 8))
    except (binascii.Error, ValueError):
        key = b""
    if len(key) < 10:   # 80 bits at least (RFC 4226); a seed made as the README says has 160
        raise Refused(f"{prog}: TOTP_SEED in the environment is not a base32 seed: put the seed shown "
                      f"when it was made into the secret set again with  secrets set {secret_set} TOTP_SEED",
                      172)
    return key


def accept_code(code, key, now, last_step, prog="vmiao-server"):
    """The step of a code from the phone, if it is current and later than the last one taken."""
    if not CODE.fullmatch(code):
        raise Refused(f"{prog}: a code is the 6 digits the phone's authenticator app shows for "
                      f"{prog}; nothing was done", 173, "not six digits")
    for step in range(int(now - CODE_BACK) // STEP, int(now + CODE_AHEAD) // STEP + 1):
        if hmac.compare_digest(totp(key, step), code):
            if step <= last_step:
                raise Refused(f"{prog}: that code has been taken already: send the next one the "
                              "phone shows; nothing was done", 173, "taken already")
            return step
    raise Refused(f"{prog}: that code is not the phone's current one: send the code the phone shows "
                  "now (if it keeps happening, check the phone's clock); nothing was done", 173,
                  "not the current one")


class Clock:
    """The real clock; the tests give main one of their own."""

    def now(self):
        return time.time()

    def sleep(self, seconds):
        time.sleep(seconds)


def minutes(text):
    """--retry-minutes: a whole number of minutes, 0 or more."""
    if not text.isdigit():
        raise argparse.ArgumentTypeError(f"'{text}' is not a whole number of minutes")
    return int(text)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="vmiao-server", allow_abbrev=False,
        description="Start, stop and look at a server on AWS named in the settings file. A start or a stop "
                    "needs an OK for that one action: a dialog on this Mac, or --code with the code the "
                    "phone's authenticator app shows. Run it through the secret set that holds the AWS key, "
                    "as  secrets run SET -- vmiao-server VERB.\n\n"
                    "  vmiao-server [--settings FILE] [--server NAME] state [--json]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] start [--retry-minutes N] [--code CODE] "
                    "[--dry-run]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] stop [--code CODE | --unattended] [--dry-run]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] allow-stop [--within DURATION] [--reason TEXT] "
                    "[--code CODE]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] stop-after JOB [--within DURATION] [--code CODE] "
                    "[--dry-run]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] firewall [--json]\n"
                    "  vmiao-server [--settings FILE] [--server NAME] let-me-in [--keep RANGE]... [--code CODE] "
                    "[--dry-run]",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, else "
                                           "servers.conf here)")
    parser.add_argument("--server", metavar="NAME", help="the server (default: the only one in the settings)")
    verbs = parser.add_subparsers(dest="verb", metavar="VERB", required=True)
    state = verbs.add_parser("state", allow_abbrev=False, help="say whether the server runs, where, since when and at what cost")
    state.add_argument("--json", action="store_true", help="say it as JSON")
    for verb, words in (("start", "start the server, with an OK"), ("stop", "stop the server, with an OK"),
                        ("allow-stop", "give the OK ahead for one stop without asking (stop --unattended)"),
                        ("stop-after", "with an OK, have the server stop itself after a job on its card")):
        sub = verbs.add_parser(verb, allow_abbrev=False, help=words)
        sub.set_defaults(unattended=False)
        if verb == "start":
            sub.add_argument("--retry-minutes", type=minutes, default=0, metavar="N",
                             help="while AWS has no capacity, ask again every 3 minutes for up to N minutes")
        if verb == "stop-after":
            sub.add_argument("job", type=int, metavar="JOB", help="the job's number on the server's card")
        if verb in ("allow-stop", "stop-after"):
            sub.add_argument("--within", type=within, default=12 * 3600, metavar="DURATION",
                             help="how long the OK lasts: a number and m or h, at most 24h (default 12h)")
        if verb == "allow-stop":
            sub.add_argument("--reason", default="", help="a few words on why, shown in the dialog and kept")
            sub.set_defaults(dry_run=False)
        ok = sub.add_mutually_exclusive_group()
        ok.add_argument("--code", help="the OK: the 6 digits the phone's authenticator app shows now")
        if verb == "stop":
            ok.add_argument("--unattended", action="store_true",
                            help="stop on an OK given ahead with allow-stop, using it up; never asks")
        if verb != "allow-stop":
            sub.add_argument("--dry-run", action="store_true",
                             help="check everything, ask AWS whether it would, and change nothing")
    wall = verbs.add_parser("firewall", allow_abbrev=False, help="whether the server's firewall lets this Mac in on its ssh port; "
                                              "reads only")
    wall.add_argument("--json", action="store_true", help="say it as JSON")
    door = verbs.add_parser("let-me-in", allow_abbrev=False, help="with an OK, let this Mac in on the server's ssh port and remove "
                                              "the rules let-me-in added before")
    door.add_argument("--keep", type=address_range, action="append", default=[], metavar="RANGE",
                      help="an address range whose rule let-me-in added is kept, not taken off (again for more)")
    door.add_argument("--code", help="the OK: the 6 digits the phone's authenticator app shows now")
    door.add_argument("--dry-run", action="store_true",
                      help="say what it would change, ask AWS whether it would, and change nothing")
    return parser


def address_range(text):
    """An address range as AWS writes it (198.51.100.0/24, 203.0.113.5/32), for --keep."""
    try:
        return str(ipaddress.ip_network(text, strict=False))
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not an address range, such as 203.0.113.5/32") from None


class Run:
    """One run: its arguments, clock, settings and server, checked before AWS is asked anything. The words that name
    the command, its files and the machine are the run's, so that ning-server's runs share the steps that use them."""

    prog = "vmiao-server"      # the command, at the head of each message
    files = "aws-server"       # the start of its files' names: the record, the code file, the OK given ahead
    machine = "virtual Miao"   # what a dialog calls the server
    provider = "AWS"           # whom the command asks
    no_room = "no capacity"    # and what it says when it cannot start the server now
    unreached = None           # for stop: why nothing may connect to the server, in words, if so
    at_first = None, None      # an unattended stop's first look: since when the server ran, and who was logged in
    asked = taken = record = None          # what was asked for (start, stop), whether it was taken, and the day's record: serverpower's

    @property
    def secret(self):
        return self.aws["secret"]

    def __init__(self, args, clock):
        self.args, self.clock = args, clock
        self.take_server()
        self.aws = aws_settings(self.server, self.name, self.path)
        self.keep_failed = False   # the state file could not be written: said once
        for variable in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
            self.need(variable)

    def take_server(self):
        """The settings and the server that the arguments name, checked. For stop, which asks the provider and never needs the server itself, what only other steps need is said and not refused."""
        self.path = servers.settings_path(self.args.settings)
        try:
            self.settings = servers.read_settings(self.path, self.prog)
            self.name = servers.pick_server(self.settings, self.args.server, self.prog, Refused, 170)
            if self.args.verb != "stop":
                self.server = servers.check_server(self.settings, self.name, self.prog)
                return
            self.server = servers.named_server(self.settings, self.name, self.prog)
        except servers.ServerError as error:
            raise Refused(error.message, OWN_CODES[error.code]) from None
        self.say_not_needed()

    def say_not_needed(self):
        """For stop: each line the server lacks that some other step needs, and why ssh may not reach it, said on
        stderr (Settled 88 (C), 350). The provider's lines are refused where they are read."""
        for key in servers.missing_lines(self.server):
            if key in ("card", "projects"):
                print(f"{self.prog}: {self.path}: [server {self.name}] has no {key} line (not needed to stop the "
                      "server): add one", file=sys.stderr)
        try:
            servers.check_reach(self.settings, self.name, self.prog)
        except servers.ServerError as error:
            print(f"{error.message} (not needed to stop the server: going on)", file=sys.stderr)
            self.unreached = UNREACHED[error.code]

    def need(self, variable):
        """A secret's value from the environment, or a refusal naming it (never its value)."""
        value = os.environ.get(variable, "")
        if not value:
            raise Refused(f"vmiao-server: {variable} is not set: run vmiao-server through its secret set, as  "
                          f"secrets run {self.aws['secret']} -- vmiao-server {self.args.verb}", 172)
        return value

    def aws_call(self, verb, *extra):
        """aws ec2 VERB for this one instance; its finished process."""
        return self.aws_run(verb, "--instance-ids", self.aws["instance"], "--output", "json", "--no-cli-pager",
                            *extra)

    def aws_run(self, verb, *words):
        """aws ec2 VERB in the server's region, with these words; its finished process."""
        argv = ["aws", "ec2", verb, "--region", self.aws["region"], *words]
        try:
            return subprocess.run(argv, capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                                  check=False, timeout=300, env=dict(os.environ, AWS_PAGER=""))
        except FileNotFoundError:
            raise Refused("vmiao-server: the AWS command-line tool, aws, is not installed: install it with  "
                          "brew install awscli", 174) from None
        except subprocess.TimeoutExpired:
            raise NoAnswer(f"vmiao-server: AWS did not answer {verb} in 5 minutes: try again later", 174, "no answer in 5 minutes") from None

    def ask_power(self, verb):
        """What came of asking AWS to start or to stop the server: serverpower's Answer."""
        try:
            done = self.aws_call(f"{verb}-instances")
        except NoAnswer as lost:
            return Answer(serverpower.LOST, lost.reason)
        if done.returncode == 0:
            return Answer(serverpower.TAKEN)
        code, words = aws_error(done.stderr)
        if verb == "start" and code == NO_ROOM_CODE:
            return Answer(serverpower.NO_ROOM, words, Refused(
                f"vmiao-server: AWS has no capacity for {self.name} now ({words}): try again later, or give "
                "--retry-minutes N to keep asking every 3 minutes", 175))
        if code is None or code in FAULTS or code.isdigit():
            return Answer(serverpower.LOST, words if code is None else f"{code}: {words}")
        return Answer(serverpower.PASSES if code in PASSING else serverpower.REFUSED, f"({code}): {words}",
                      aws_refusal(f"{verb} the server", done.stderr))

    def would_cut_off(self, info):
        """For an unattended stop that is asked again: whether it can be told what runs there, and what a stop would cut off, in words: a start of the server or a login that was not there at the first asking too."""
        since, logins = self.at_first
        if info["since"] != since:
            return True, "a new start of the server"
        card, now = self.ask_before_a_stop(info), self.ask_logins()
        new = sorted((now or set()) - (logins or set()))
        who = f"{'a login' if len(new) == 1 else 'logins'} ({', '.join(' '.join(line.split()[:2]) for line in new)})" if new else ""
        return not cannot_tell(card) and now is not None, " and ".join(filter(None, [cut_off(card), who]))

    def ask_there(self, words):
        """A question to the server itself, over the checked ssh, after card's answer; its finished process, None if there is no answer."""
        try:
            return servers.run_ssh(servers.ssh_argv(self.settings, self.server, servers.remote(words)), 60, stdin=subprocess.DEVNULL)
        except servers.SshNotStarted:
            return None

    def ask_logins(self):
        """The lines of `who` on the server, None if they cannot be told. The whole line, as each login of one account counts."""
        done = self.ask_there(["who"])
        return set(filter(str.strip, done.stdout.splitlines())) if done and done.returncode == 0 else None

    def ask_before_a_stop(self, info):
        """ask_card's answer (a "problem" where the server has no card line), with the runs of server-job that go ("runs", None if that is not known): card knows nothing of them. A server that has just not answered is not asked again."""
        card = self.ask_card(info) or no_card(self)
        reached = not self.unreached and info["address"] == self.server["address"] and not card.get("silent")
        done = self.ask_there(serverjobruns.question()) if reached else None
        card["runs"] = serverjobruns.told(done.returncode, done.stdout) if done else None
        return card

    def let_go(self):
        """What a run holds and must not leave behind: nothing here."""

    def describe(self):
        done = self.aws_call("describe-instances", "--query", QUERY)
        if done.returncode != 0:
            raise aws_refusal("describe the server", done.stderr)
        info = read_instance(done.stdout)
        self.keep(info)
        return info

    def keep(self, info):
        """The last known state, beside the settings file, for anyone to read (PLAN.md, "the last known state")."""
        if getattr(self.args, "dry_run", False):
            return
        now = self.clock.now()
        kept = json.loads(state_json(self.name, info, now, self.aws["rate"], self.aws["currency"]))
        del kept["address"]
        kept["read"] = utc(now, "%Y-%m-%dT%H:%M:%SZ")
        path = self.path.parent / f"aws-server-state-{self.name}.json"
        try:
            write_whole(path, json.dumps(kept) + "\n", "the state file")
            os.chmod(path, 0o644)
        except Refused as refused:
            if not self.keep_failed:
                print(f"{refused.message}: going on without it", file=sys.stderr)
            self.keep_failed = True

    def ask_card(self, info):
        """What card says is on the running server's card, over the checked ssh; None if there is no card to ask.
        A failure is said in the answer ("problem"), never raised: it must not fail a state or stop a stop."""
        if self.server["card"] is None or info["state"] != "running":
            return None
        if self.unreached:
            return {"problem": self.unreached}
        if info["address"] != self.server["address"]:
            return {"problem": f"the settings do not have the server's address yet: {self.prog} start brings them up "
                               "to it"}
        command = servers.remote(self.server["card"] + ["status", "--json"])
        try:
            done = subprocess.run(servers.ssh_argv(self.settings, self.server, command), capture_output=True,
                                  encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, check=False, timeout=60)
        except subprocess.TimeoutExpired:
            return {"problem": "no answer in 60 s", "silent": True}
        except OSError as error:
            return {"problem": f"ssh could not be started: {error.strerror or error}", "silent": True}
        if done.returncode == 255:
            return {"problem": "cannot reach the server: ssh exit 255", "silent": True}
        if done.returncode == servers.NOT_FIRST:
            return {"problem": drivemarks.refusal(done.stderr) or "nothing is shown of it now"}
        if done.returncode != 0:
            return {"problem": f"card status exit {done.returncode}"}
        try:
            return read_card(done.stdout, info["since"].timestamp() if info["since"] else None, self.prog)
        except ValueError as error:
            return {"problem": str(error)}


def aws_refusal(what, err):
    """AWS's refusal in its own words; where it gave no code of its own, it was not AWS that refused."""
    code, words = aws_error(err)
    if code is None:
        return NoAnswer(f"vmiao-server: AWS did not answer when it was asked to {what} ({words})", 174, words)
    return Refused(f"vmiao-server: AWS refused to {what} ({code}): {words}", 174, f"{code}: {words}")


def state(run):
    info = run.describe()
    card, now = run.ask_card(info), run.clock.now()
    if run.args.json:
        answer = json.loads(state_json(run.name, info, now, run.aws["rate"], run.aws["currency"]))
        answer["card"] = None if card is None else card_json(card, now)
        print(json.dumps(answer))
        return 0
    print(state_line(run.name, info, now, run.aws["rate"], run.aws["currency"]))
    if card is not None:
        print(card_line(card, now))
        if card.get("stop_line"):
            print(card["stop_line"])
    return 0


DIALOG = ['on run argv',
          ('display dialog (item 1 of argv) buttons {"Cancel", (item 2 of argv)} default button "Cancel" '
          'cancel button "Cancel" with icon caution giving up after 300'),
          'end run']


def approve(run, record, words):
    """Squirrel's OK for this one start or stop, by a code from the phone or a dialog; else a refusal."""
    if run.args.code is not None:
        take_code(run, record)
        if run.args.dry_run:
            print("dry run: the code is the phone's current one")
        return
    if run.args.dry_run:
        say(record, "dry run: no dialog opened", f"dry run: no dialog opened (a real {run.args.verb} asks for the OK)")
        return
    record.line("asked for the OK in a dialog")
    button = {"start": "Start", "stop": "Stop"}.get(run.args.verb, "Allow")
    script = [part for line in DIALOG for part in ("-e", line)]
    try:
        done = subprocess.run(["osascript", *script, "--", words, button], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, check=False)
        out, err, code = done.stdout.strip(), done.stderr.strip(), done.returncode
    except OSError as error:
        out, err, code = "", str(error), 1
    if code == 0 and out == f"button returned:{button}, gave up:false":
        record.line(f"the dialog's answer: {button}")
        return
    if code == 0 and "gave up:true" in out:
        record.line("the dialog's answer: none (it gave up)")
        raise Refused(f"{run.prog}: not approved: nobody answered the dialog in 5 minutes; nothing was done", 173)
    if code != 0 and "(-128)" in err:
        record.line("the dialog's answer: Cancel")
        raise Refused(f"{run.prog}: not approved: the dialog was cancelled; nothing was done", 173)
    if code != 0:
        record.line(f"the dialog could not be shown: {err}")
        raise Refused(f"{run.prog}: not approved: the dialog could not be shown ({err}): give --code with the code "
                      "the phone shows; nothing was done", 173)
    record.line(f"the dialog's answer: {out!r}")
    raise Refused(f"{run.prog}: not approved: the dialog's answer was not {button}; nothing was done", 173)


def take_code(run, record):
    """Take the phone's code once: checked against the seed, and its step kept so it is never taken again."""
    record.line("asked for the OK by a code from the phone")
    key = read_seed(run.need("TOTP_SEED"), run.secret, run.prog)
    path = run.settings["log"] / f"{run.files}-last-code"
    try:
        text = path.read_text(encoding="utf-8") if path.exists() else "0\n"
    except OSError as error:
        raise Refused(f"{run.prog}: {path} cannot be read ({error.strerror}); nothing was done", 179) from None
    if not text.strip().isdigit():
        raise Refused(f"{run.prog}: {path} does not hold a step number: look at it, and remove it only if no code "
                      "has been taken in the last two minutes; nothing was done", 179)
    try:
        step = accept_code(run.args.code, key, run.clock.now(), int(text), run.prog)
    except Refused as refused:
        record.line(f"the code was refused: {refused.reason}")
        raise
    write_whole(path, f"{step}\n", "the code file", run.prog)
    record.line("the code was taken")


def write_whole(path, text, what, prog="vmiao-server"):
    """Write a file whole: to a new file beside it, given its mode, then moved into its place."""
    real = Path(os.path.realpath(path))
    new = real.with_name(f".{real.name}.aws-server-new")
    try:
        new.write_text(text, encoding="utf-8")
        if real.exists():
            os.chmod(new, stat.S_IMODE(os.stat(real).st_mode))
        os.replace(new, real)
    except OSError as error:
        new.unlink(missing_ok=True)
        raise Refused(f"{prog}: {what} {path} cannot be written ({error.strerror or error})", 179) from None


def dry_ask(run, record, verb):
    """AWS's own dry run of starting or stopping: it checks the permission and changes nothing."""
    done = run.aws_call(f"{verb}-instances", "--dry-run")
    code, words = aws_error(done.stderr)
    if done.returncode != 0 and code == "DryRunOperation":
        say(record, f"dry run: AWS says it would {verb} it",
            f"dry run: AWS says it would {verb} {run.name}; nothing was {verb}{'ped' if verb == 'stop' else 'ed'}")
        return 0
    record.line(f"dry run: AWS refused ({code}): {words}" if code else f"dry run: no answer from AWS ({words})")
    raise aws_refusal(f"{verb} the server", done.stderr if done.returncode != 0 else "(no DryRunOperation)")


def catch_up(run, record, address):
    """Bring the settings and known_hosts up to the running server's address, once its host key is checked."""
    old, port = run.server["address"], run.server["port"]
    if address == old:
        print("the settings already have that address")
        return
    if run.args.dry_run:
        print(f"dry run: the settings would be brought up to the address {address}, after checking its host key")
        return
    known_hosts = run.settings["known_hosts"]
    try:
        held = known_hosts.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{run.prog}: {known_hosts} cannot be read ({error})", 179) from None
    known = known_keys(held, old, port)
    for attempt in range(20):
        if attempt:
            run.clock.sleep(6)
        try:
            scan = subprocess.run(["ssh-keyscan", "-T", "8", "-p", str(port), address], capture_output=True,
                                  text=True, stdin=subprocess.DEVNULL, check=False, timeout=60).stdout
        except (OSError, subprocess.TimeoutExpired):
            scan = ""
        keys = scanned_keys(scan)
        if keys:
            break
    else:
        record.line(f"no answer on the ssh port at {address} after 20 tries")
        raise Refused(f"{run.prog}: {run.name} is running at {address} but does not answer on its ssh port after 20 "
                      f"tries: try {run.prog} start again in a few minutes (it asks no OK for a running server). It "
                      "costs money while it runs; nothing was written.", 178, told=True)
    good = [key for key in keys if key in known]
    if not good:
        record.line(f"THE HOST KEY AT {address} IS NOT THE ONE KNOWN")
        raise Refused(f"{run.prog}: THE HOST KEY AT {address} IS NOT THE ONE KNOWN FOR {run.name}: do not connect to "
                      "it, and tell Squirrel. The server is running (it costs money); nothing was written.", 177, told=True)
    say(record, f"the host key at {address} is the one known", f"the host key at {address} is the one known for "
                                                                f"{run.name}")
    host = address if port == 22 else f"[{address}]:{port}"
    new_lines = [f"{host} {kind} {blob}\n" for kind, blob in good if (kind, blob) not in known_keys(held, address, port)]
    if new_lines:
        write_whole(known_hosts, held + ("" if held.endswith("\n") or not held else "\n") + "".join(new_lines),
                    "known_hosts", run.prog)
        say(record, f"added the host key line for {address} to {known_hosts}")
    try:
        text = run.path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{run.prog}: {run.path} cannot be read ({error})", 179) from None
    write_whole(run.path, with_address(text, run.name, address, run.prog), "the settings file", run.prog)
    say(record, f"wrote the address {address} into {run.path}")


def start(run):
    record = Record(run)
    record.line(f"run from {os.getcwd()}")
    info = run.describe()
    record.line(f"the server is {info['state']}")
    if info["state"] == "stopped":
        approve(run, record, f"Start virtual Miao {run.name}? It costs about {run.aws['rate']} "
                             f"{run.aws['currency']} an hour while it runs.")
        if run.args.dry_run:
            return dry_ask(run, record, "start")
        serverpower.ask_start(run, record)
        info = serverpower.wait_for(run, record, "start")
    elif info["state"] == "pending":
        info = serverpower.wait_for(run, record, "start")
    elif info["state"] != "running":
        raise Refused(f"vmiao-server: {run.name} is {info['state']}: it cannot be started now"
                      + (": start it once it has stopped" if info["state"] == "stopping" else "; tell Squirrel"), 176)
    say(record, f"running at {info['address']}", f"{run.name} is running at {info['address']}")
    catch_up(run, record, info["address"])
    if not run.args.dry_run:
        print(state_line(run.name, info, run.clock.now(), run.aws["rate"], run.aws["currency"]))
    return 0


def ok_ahead_words(allowance, reason=True):
    """How an OK given ahead was given, until when, and (unless reason=False) why, in a few words."""
    return (f"{allowance['how']}, until {utc(allowance['until'], '%Y-%m-%dT%H:%MZ')}"
            + (f": {allowance['reason']}" if reason and allowance["reason"] else ""))


def allow_stop(run):
    """Squirrel's OK, now, for one stop without asking later; kept signed with the seed, for stop --unattended."""
    record = Record(run)
    record.line(f"run from {os.getcwd()}")
    key = read_seed(run.need("TOTP_SEED"), run.secret, run.prog)
    now = run.clock.now()
    allowance = {"server": run.name, "given": now, "until": now + run.args.within, "reason": run.args.reason,
                 "how": "code" if run.args.code is not None else "dialog"}
    until = utc(allowance["until"], "%H:%MZ")
    approve(run, record, f"Allow {run.machine} {run.name} to be stopped once, without asking, until {until}?"
                         + (f" ({run.args.reason})" if run.args.reason else ""))
    path = run.settings["log"] / f"{run.files}-stop-allowed.json"
    if path.exists():
        try:
            old = check_allowance(path.read_text(encoding="utf-8"), key, run.name, now, run.prog)
            record.line(f"replaced the OK given ahead until {utc(old['until'], '%Y-%m-%dT%H:%MZ')}, not used")
        except (Refused, OSError, UnicodeDecodeError):
            record.line("replaced an OK given ahead that could not be used")
    write_whole(path, json.dumps(signed(allowance, key)) + "\n", "the OK given ahead", run.prog)
    until = utc(allowance["until"], "%Y-%m-%dT%H:%MZ")
    say(record, f"one stop allowed without asking, until {until}"
        + (f" ({run.args.reason})" if run.args.reason else ""),
        f"{run.name}: one stop allowed without asking, until {until}")
    return 0


def ok_given_ahead(run, record, key):
    """The OK given ahead for this server, checked; a refusal if there is none that may be used."""
    path = run.settings["log"] / f"{run.files}-stop-allowed.json"
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        record.line("no OK given ahead")
        raise Refused(f"{run.prog}: not approved: no OK has been given ahead for an unattended stop of {run.name} "
                      f"({run.prog} allow-stop gives one); nothing was done", 173) from None
    except (OSError, UnicodeDecodeError) as error:
        raise Refused(f"{run.prog}: {path} cannot be read ({error}); nothing was done", 179) from None
    try:
        return check_allowance(text, key, run.name, run.clock.now(), run.prog)
    except Refused as refused:
        record.line(f"the OK given ahead was refused: {refused.reason}")
        raise Refused(f"{run.prog}: not approved: the OK given ahead cannot be used: {refused.reason}; nothing was "
                      "done", 173) from None


def no_card(run):
    """In place of card's answer, of a server without a card line."""
    return {"problem": f"the settings have no card line for {run.name}"}


def not_told(card):
    """What ask_before_a_stop could not learn, each in words; empty if it learned all."""
    return ([f"what is on the card ({card['problem']})"] if "problem" in card else []) + (["whether a run of server-job goes"] if card["runs"] is None else [])


def cannot_tell(card):
    """The same, in one."""
    return " and ".join(not_told(card))


def cut_off(card):
    """What a stop now would cut off, by ask_before_a_stop's answer, in words; empty if nothing that is known."""
    return " and ".join(([] if "problem" in card or card_is_idle(card) else [f"work on the card ({card_parts(card)})"])
                        + ([f"work that is going on ({going_on(card['holds'])})"] if card.get("holds") else [])
                        +([f"{'a run' if len(card['runs']) == 1 else 'runs'} of server-job ({', '.join(card['runs'])})"] if card["runs"] else []))


def unattended(run, record, info, key):
    """The OK for an unattended stop: one given ahead, and nothing on the card it would cut off; used up unless a
    dry run."""
    allowance = ok_given_ahead(run, record, key)
    card = run.ask_before_a_stop(info)
    say(record, card_line(card, run.clock.now()))
    if cannot_tell(card) or cut_off(card):
        what = f"would cut off {cut_off(card)}" if cut_off(card) else f"cannot tell {cannot_tell(card)}"
        record.line(f"refused: the stop {what}; the OK given ahead is kept")
        raise Refused(f"{run.prog}: an unattended stop {what}: not stopped; the OK given ahead is kept", 181)
    if run.args.dry_run:
        print(f"dry run: the OK given ahead would be used ({ok_ahead_words(allowance, reason=False)})")
        return
    run.at_first = info["since"], run.ask_logins()
    path = run.settings["log"] / f"{run.files}-stop-allowed.json"
    try:
        os.replace(path, path.with_name(path.name + ".used"))
    except FileNotFoundError:
        raise Refused(f"{run.prog}: not approved: the OK given ahead for {run.name} was used meanwhile; nothing was "
                      "done", 173) from None
    except OSError as error:
        raise Refused(f"{run.prog}: the OK given ahead {path} cannot be used up ({error.strerror}); nothing was "
                      "done", 179) from None
    say(record, f"used the OK given ahead ({ok_ahead_words(allowance)})",
        f"using the OK given ahead ({ok_ahead_words(allowance)})")


def stop(run):
    record = Record(run)
    record.line(f"run from {os.getcwd()}")
    key = read_seed(run.need("TOTP_SEED"), run.aws["secret"]) if run.args.unattended else None
    info = run.describe()
    record.line(f"the server is {info['state']}")
    if info["state"] == "stopped":
        print(f"{run.name}: stopped (nothing to do)")
        return 0
    if info["state"] == "running" and run.args.unattended:
        unattended(run, record, info, key)
        if run.args.dry_run:
            return dry_ask(run, record, "stop")
    elif info["state"] == "running":
        now = run.clock.now()
        minutes, cost = running_time(info, now, run.aws["rate"])
        card = run.ask_before_a_stop(info)
        if card is not None:
            say(record, card_line(card, now))
            if card.get("stop_line"):
                say(record, card["stop_line"])
        approve(run, record, f"Stop virtual Miao {run.name}? It has been running {span(minutes)}, about {cost} "
                             f"{run.aws['currency']} so far." + ("" if card is None else " " + card_sentence(card, now)))
        if run.args.dry_run:
            return dry_ask(run, record, "stop")
    if info["state"] == "running":
        serverpower.ask_stop(run, record)
    elif info["state"] != "stopping":
        words = "pending (starting)" if info["state"] == "pending" else info["state"]
        raise Refused(f"vmiao-server: {run.name} is {words}: it cannot be stopped now"
                      + (": stop it once it runs" if info["state"] == "pending" else "; tell Squirrel"), 176)
    serverpower.wait_for(run, record, "stop")
    say(record, "stopped", f"{run.name}: stopped")
    return 0


CARD_REFUSES = (2, 121, 125, 126, 131, 134)          # the exits by which card stop-after says that it planned nothing


def _before_the_plan(card, until):
    """What is known of the plan before its OK is asked, with a space before it: what the stop will have to wait for, and whether the card there would tell of a stop that fails."""
    if "problem" in card:
        return f" What it may have to wait for is not known: {card['problem']}.{run_sentence(card) if card['runs'] else ''}"
    older = "" if card.get("tells_of_stops") else (
        " The card there is of an older release: it does not try a stop again that fails, nor tell of it: look afterwards that the server has stopped.")
    runs = run_sentence(card) + (" The planned stop waits for its end, but a card older than 28 December 2026 does not." if card["runs"] else "")
    return waits_for(until, card.get("holds", []), card["reserved"]) + runs + older


def stop_after(run):
    """Squirrel's OK, now, for the server to stop itself after a job on its card; then card on the server plans it."""
    record = Record(run)
    record.line(f"run from {os.getcwd()}")
    if run.server["card"] is None:
        raise Refused(f"vmiao-server: {run.path}: [server {run.name}] has no card line: stop-after asks the server's "
                      "card", 170)
    info = run.describe()
    record.line(f"the server is {info['state']}")
    if info["state"] != "running":
        words = "pending (starting)" if info["state"] == "pending" else info["state"]
        raise Refused(f"vmiao-server: {run.name} is {words}: a stop after a job needs it running", 176)
    if info["address"] != run.server["address"]:
        raise Refused("vmiao-server: the settings do not have the server's address yet: vmiao-server start brings them "
                      "up to it", 176)
    until = run.clock.now() + run.args.within
    known = "" if run.args.dry_run else _before_the_plan(run.ask_before_a_stop(info), until)         # a dry run has card itself say it
    if known:
        record.line(f"said with the question:{known}")
    approve(run, record, f"Let virtual Miao {run.name} stop itself after job {run.args.job} ends and the card is "
                         f"empty, until {utc(until, '%H:%MZ')}?{known}")
    words = ["stop-after", str(run.args.job), "--within", f"{run.args.within // 60}m", "--who",
             os.path.basename(os.getcwd())] + (["--dry-run"] if run.args.dry_run else [])
    command = servers.remote(run.server["card"] + words)
    try:
        done = subprocess.run(servers.ssh_argv(run.settings, run.server, command), capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, check=False, timeout=120)
        sys.stdout.write(done.stdout)
        sys.stderr.write(done.stderr)
        lost = "cannot reach the server: ssh exit 255" if done.returncode == 255 else f"ssh was ended by signal {-done.returncode}" if done.returncode < 0 else None
    except subprocess.TimeoutExpired:
        lost = "no answer in 2 minutes"
    except KeyboardInterrupt:
        lost = "ended by Ctrl-C here"
    except OSError as error:
        problem = f"ssh could not be started: {error.strerror or error}"
        record.line(f"card could not be asked: {problem}")
        raise Refused(f"vmiao-server: card on the server could not be asked ({problem}): nothing is planned", 180) from None
    not_known = ("nothing is planned" if run.args.dry_run else
                 "it is not known whether the stop is planned: look with server-card status; server-card cancel-stop calls it off")
    if lost:                             # card may have written the plan before its answer was lost
        record.line(f"card did not answer: {lost}")
        raise Refused(f"vmiao-server: card on the server did not answer ({lost}): {not_known}", 180)
    if done.returncode not in (0, servers.NOT_FIRST, *CARD_REFUSES):          # a fault after the plan was written, a full disk say
        record.line(f"card ended with exit {done.returncode}: not known whether the stop is planned")
        raise Refused(f"vmiao-server: card on the server ended with exit {done.returncode}, which is no refusal of the plan: {not_known}", 180)
    if done.returncode != 0:
        record.line(f"card refused the stop-after (exit {done.returncode})")
        raise Refused(f"vmiao-server: card on the server refused the stop-after (exit {done.returncode}): nothing is "
                      "planned", 180)
    if not run.args.dry_run:
        record.line(f"card planned the stop after job {run.args.job}, until {utc(until, '%Y-%m-%dT%H:%MZ')}")
    return 0


CHECKIP = "https://checkip.amazonaws.com"
GROUPS_QUERY = "Reservations[0].Instances[0].SecurityGroups[].GroupId"


def mac_address(prog="vmiao-server"):
    """This Mac's public address over IPv4, as AWS's checkip page sees it (ssh to the server goes out over IPv4, and a
    mobile network can give IPv6 another address); a refusal if it cannot be found."""
    try:
        done = subprocess.run(["curl", "-4", "-sS", "-m", "20", CHECKIP], capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, check=False, timeout=60)
        if done.returncode != 0:
            why = f"curl exit {done.returncode}"
        else:
            return str(ipaddress.ip_address(done.stdout.strip()))
    except subprocess.TimeoutExpired:
        why = "no answer in a minute"
    except OSError as error:
        why = f"curl could not be started: {error.strerror or error}"
    except ValueError:
        why = f"it answered {done.stdout.strip()[:40]!r}"
    raise Refused(f"{prog}: the Mac's public address could not be found ({why}, from {CHECKIP}): check the "
                  "network", 174)


def server_groups(run):
    """The ids of the server's security groups, in the order AWS gives them."""
    done = run.aws_call("describe-instances", "--query", GROUPS_QUERY)
    if done.returncode != 0:
        raise aws_refusal("describe the server", done.stderr)
    try:
        groups = json.loads(done.stdout)
        if not (isinstance(groups, list) and groups and all(isinstance(group, str) for group in groups)):
            raise ValueError(groups)
    except ValueError:
        raise Refused("vmiao-server: AWS's answer about the server's security groups is not in the form vmiao-server "
                      f"knows: {done.stdout.strip()[:200]!r}", 174) from None
    return groups


def read_groups(run, groups, query):
    """describe-security-groups for these groups, with this query; AWS's answer as text."""
    done = run.aws_run("describe-security-groups", "--group-ids", *groups, "--output", "json", "--no-cli-pager",
                       "--query", query)
    if done.returncode != 0:
        raise change_refusal("read the server's firewall", done.stderr, "read", "ec2:DescribeSecurityGroups")
    return done.stdout


def change_refusal(what, err, how, permission, tail=""):
    """AWS's refusal of a firewall action, naming the permission the key lacks when AWS says it lacks one."""
    code, words = aws_error(err)
    lacks = (f" The key may not {how} security groups until its owner allows {permission}."
             if code == "UnauthorizedOperation" else "")
    return Refused(f"vmiao-server: AWS refused to {what}" + (f" ({code})" if code else "") + f": {words}{lacks}{tail}",
                   174)


def firewall(run):
    """Whether the server's security groups let this Mac in on its ssh port, and the rules for that port."""
    port, mac = run.server["port"], mac_address()
    rules = firewall_rules(read_groups(run, server_groups(run), "SecurityGroups[].IpPermissions[]"), port)
    by = letting_in(rules, mac)
    if run.args.json:
        print(json.dumps({"server": run.name, "mac_address": mac, "port": port, "let_in": by is not None, "by": by,
                          "rules": [{"range": cidr, "description": words} for cidr, words in rules]}))
        return 0 if by else 182
    print(f"the Mac's address now: {mac}")
    if by:
        words = dict(rules)[by]
        print(f"{run.name}: the firewall lets this Mac in on ssh (port {port}), by {by}"
              + (f" ({words})" if words else ""))
    else:
        whole = f"{mac}/32" if ipaddress.ip_address(mac).version == 4 else f"{mac}/128"
        print(f"{run.name}: the firewall keeps this Mac out on ssh (port {port}): run  vmiao-server let-me-in  (with "
              f"an OK), or add {whole} in AWS's console")
    print(f"rules for ssh (port {port}):" + ("" if rules else " none"))
    for cidr, words in rules:
        print(f"  {cidr}  {words or '(no description)'}")
    return 0 if by else 182


OWN_MARK = "vmiao-server let-me-in "
OLD_MARK = "aws-server let-me-in "
RULES_QUERY = "SecurityGroups[].{GroupId:GroupId,IpPermissions:IpPermissions}"
# IPv4 blocks no public address is in: this, private, shared (carriers'), loopback, link-local, multicast, reserved.
# The documentation blocks are left out on purpose: no network gives them, and the tests' invented addresses are there.
NOT_PUBLIC = ("0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
              "192.168.0.0/16", "224.0.0.0/4", "240.0.0.0/4")


def public_ipv4(mac, prog="vmiao-server"):
    """A refusal unless the Mac's address is one public IPv4 address."""
    where = ipaddress.ip_address(mac)
    if where.version != 4 or any(where in ipaddress.ip_network(block) for block in NOT_PUBLIC):
        raise Refused(f"{prog}: the Mac's address now, {mac}, is not one public IPv4 address, so no rule is "
                      "added for it: nothing was done", 183)


def group_rules(text, port):
    """(group, address range, description) of each rule letting TCP in on port, from AWS's answer by group."""
    try:
        groups = json.loads(text)
        pairs = [(group["GroupId"], json.dumps(group["IpPermissions"])) for group in groups]
        if not all(isinstance(group, str) for group, _permissions in pairs):
            raise TypeError(groups)
    except (ValueError, TypeError, KeyError):
        raise Refused("vmiao-server: AWS's answer about the firewall is not in the form vmiao-server knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return [(group, cidr, words) for group, permissions in pairs for cidr, words in firewall_rules(permissions, port)]


def rule_call(run, verb, group, cidr, description=None, dry=False):
    """aws ec2 VERB-security-group-ingress for one TCP rule on the server's ssh port; its finished process."""
    entry = {"CidrIp": cidr, **({"Description": description} if description else {})}
    port = run.server["port"]
    permissions = [{"IpProtocol": "tcp", "FromPort": port, "ToPort": port, "IpRanges": [entry]}]
    return run.aws_run(f"{verb}-security-group-ingress", "--group-id", group, "--ip-permissions",
                       json.dumps(permissions), *(["--dry-run"] if dry else []), "--output", "json", "--no-cli-pager")


def let_me_in_plan(run, mac):
    """What let-me-in would change: (group, range) to add or None, and its own old rules to remove."""
    groups = server_groups(run)
    rules = group_rules(read_groups(run, groups, RULES_QUERY), run.server["port"])
    by = letting_in([(cidr, words) for _group, cidr, words in rules], mac)
    keep = {f"{mac}/32", *run.args.keep}
    old = [(group, cidr, words) for group, cidr, words in rules
           if words.startswith((OWN_MARK, OLD_MARK)) and str(ipaddress.ip_network(cidr, strict=False)) not in keep]
    return (None if by else (groups[0], f"{mac}/32")), old, by, rules


MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")


def added_when(words, now):
    """When let-me-in added a rule, from its description ("today at 07:10 UTC"); None if it cannot be read."""
    prefix = OWN_MARK if words.startswith(OWN_MARK) else (OLD_MARK if words.startswith(OLD_MARK) else None)
    if prefix is None:
        return None
    try:
        when = datetime.strptime(words[len(prefix):], "%Y-%m-%dT%H:%MZ")
    except ValueError:
        return None
    today = datetime.fromtimestamp(now, timezone.utc).date()
    day = {0: "today", 1: "yesterday"}.get((today - when.date()).days)
    if day is None:
        day = f"{when.day} {MONTHS[when.month - 1]}" + (f" {when.year}" if when.year != today.year else "")
    return f"{day} at {when:%H:%M} UTC"


def old_rule_words(cidr, words, now, by=""):
    """An old rule as the dialog names it: its address (no /32) and when it was added."""
    where = cidr.removesuffix("/32")
    when = added_when(words, now)
    return f"{where}, added by let-me-in, when not known" if when is None else f"{where}, added {by}{when}"


def let_me_in_words(run, mac, add, old):
    """The dialog's question for this change (Settled 69)."""
    now = run.clock.now()
    if len(old) == 1:
        rule = old_rule_words(old[0][1], old[0][2], now, "" if add else "by let-me-in ")
        removal = f"the firewall rule on virtual Miao {run.name} that lets in {rule}"
        removal = f"the old firewall rule that lets in {rule}" if add else removal
    else:
        named = [old_rule_words(cidr, words, now) for _group, cidr, words in old]
        listed = ", ".join(named[:-1]) + ", and " + named[-1] if named else ""
        removal = f"{len(old)} old firewall rules" + ("" if add else f" on virtual Miao {run.name}") + f": {listed}"
    if not add:
        return f"Remove {removal}?"
    return (f"Let this Mac ({mac}) in to virtual Miao {run.name} on ssh (port {run.server['port']})"
            + (f", and remove {removal}" if old else "") + "?")


def let_me_in_dry(run, record, add, old):
    """AWS's own dry run of each change: it checks the permissions and changes nothing."""
    for verb, group, cidr, what, how, permission in (
            [("authorize", *add, "add the rule", "change", "ec2:AuthorizeSecurityGroupIngress")] if add else []) + [
            ("revoke", group, cidr, f"remove {cidr}", "change", "ec2:RevokeSecurityGroupIngress")
            for group, cidr, _words in old]:
        done = rule_call(run, verb, group, cidr, dry=True)
        if not (done.returncode != 0 and aws_error(done.stderr)[0] == "DryRunOperation"):
            record.line(f"dry run: AWS refused to {what}: {aws_error(done.stderr)[1]}")
            raise change_refusal(what, done.stderr if done.returncode != 0 else "(no DryRunOperation)", how,
                                 permission)
    parts = ([f"add {add[1]}"] if add else []) + (
        [f"remove {', '.join(cidr for _group, cidr, _words in old)}"] if old else [])
    say(record, f"dry run: AWS says it would {' and '.join(parts)}; nothing was changed")
    return 0


def let_me_in_change(run, record, add, old):
    """Add the rule, then remove each old one, saying and recording each step."""
    if add:
        group, cidr = add
        done = rule_call(run, "authorize", group, cidr, f"{OWN_MARK}{utc(run.clock.now(), '%Y-%m-%dT%H:%MZ')}")
        if done.returncode != 0:
            record.line(f"AWS refused to add {cidr} ({aws_error(done.stderr)[0]}): {aws_error(done.stderr)[1]}")
            raise change_refusal("add the rule", done.stderr, "change", "ec2:AuthorizeSecurityGroupIngress")
        say(record, f"added {cidr} to {group}")
    for group, cidr, _words in old:
        done = rule_call(run, "revoke", group, cidr)
        if done.returncode != 0:
            record.line(f"AWS refused to remove {cidr} ({aws_error(done.stderr)[0]}): {aws_error(done.stderr)[1]}")
            raise change_refusal(f"remove {cidr}", done.stderr, "change", "ec2:RevokeSecurityGroupIngress",
                                 " This Mac is let in; the old rule is left.")
        say(record, f"removed {cidr} from {group}")


def let_me_in(run):
    """Let this Mac in on the server's ssh port and remove this command's old rules, with Squirrel's OK."""
    port, mac = run.server["port"], mac_address()
    public_ipv4(mac)
    add, old, by, rules = let_me_in_plan(run, mac)
    print(f"the Mac's address now: {mac}")
    if not add and not old:
        words = next(words for _group, cidr, words in rules if cidr == by)
        print(f"{run.name}: the firewall lets this Mac in on ssh (port {port}), by {by}"
              + (f" ({words})" if words else "") + ": nothing to do")
        return 0
    record = Record(run)
    if add:
        say(record, f"to add {add[1]} to {add[0]}", f"to add: {add[1]} to {add[0]}, for ssh (port {port})")
    for group, cidr, words in old:
        say(record, f"to remove {cidr} from {group}", f"to remove: {cidr} from {group} ({words})")
    if run.args.dry_run:
        return let_me_in_dry(run, record, add, old)
    approve(run, record, let_me_in_words(run, mac, add, old))
    let_me_in_change(run, record, add, old)
    print(f"{run.name}: this Mac ({mac}) is let in on ssh (port {port})")
    return 0


VERBS = {"state": state, "start": start, "stop": stop, "allow-stop": allow_stop, "stop-after": stop_after,
         "firewall": firewall, "let-me-in": let_me_in}


def main(argv, clock=None):
    """Run vmiao-server with these arguments; returns the exit code."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop_here:
        return 0 if stop_here.code == 0 else 2
    return serverpower.carry_out("vmiao-server", "AWS", VERBS, args, lambda: Run(args, clock or Clock()))


def read_card(text, started, prog="vmiao-server"):
    """What runs, waits and holds the card, from `card status --json`; if nothing, since when it has been idle (the
    later of the last job's end and the server's start). A ValueError if the answer is not in card's form."""
    try:
        answer = json.loads(text)
        running, held, waiting = answer["running"], answer["reservation"], answer["waiting"]
        ended = [float(entry["ended"]) for entry in answer["ended"]]
        jobs = [] if running is None else [{"id": int(job["id"]), "who": str(job["who"])} for job in [running, *answer.get("running_beside", [])]]
        card = {"running": jobs[0] if jobs else None, **({"running_beside": jobs[1:]} if len(jobs) > 1 else {}),
                "waiting": len(waiting),
                "reserved": None if held is None else _reserved(held)}
        holds = [{"id": int(hold["id"]), "who": str(hold["who"]), "what": str(hold["what"]), "since": float(hold["since"]), "until": float(hold["until"])}
                 for hold in answer.get("holds", [])]          # an older card has none
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError(f"card's answer is not in the form {prog} knows") from None
    idle = card["running"] is None and not card["waiting"] and card["reserved"] is None
    known = [moment for moment in (started, *ended) if moment is not None]
    if idle and not known:
        card["idle_unknown"] = True   # idle, but since when is not known (a start ning-server did not make)
    card["idle_since"] = max(known) if idle and known else None
    if holds:
        card["holds"] = holds
    if "stop_over" in answer:             # a card that keeps a stop that failed, and tells of it
        card["tells_of_stops"] = True
    if answer.get("stop_line"):           # card's own words: only on the server can it be told whether the plan's helper lives
        card["stop_line"] = str(answer["stop_line"])
    return card


def card_is_idle(card):
    """Whether nothing runs or waits on the card, and nobody has it reserved. A hold is another matter: it says that work goes on though the card is idle."""
    return card["idle_since"] is not None or bool(card.get("idle_unknown"))


def _reserved(held):
    """A reservation as card gives it; one that waits for jobs to end has no time yet, and names them."""
    if held["until"] is None:
        return {"who": str(held["who"]), "until": None, "after_jobs": [int(number) for number in after_jobs(held)]}
    return {"who": str(held["who"]), "until": float(held["until"])}


def card_parts(card):
    """What is on a card that is not idle, in a few words."""
    parts = []
    if card["running"]:
        parts += [f"job {job['id']} running for {job['who']}" for job in (card["running"], *card.get("running_beside", []))]
    if card["waiting"]:
        parts.append(f"{card['waiting']} waiting")
    if card["reserved"]:
        parts.append(f"reserved {held_words(card['reserved'])}")
    return "; ".join(parts)


def card_line(card, now):
    """The line `state` and `stop` print about the card, and the work that goes on (`card hold`)."""
    runs = serverjobruns.in_words(card.get("runs", []))
    runs = f"; {runs}" if runs else ""
    if "problem" in card:
        return f"card: could not be asked ({card['problem']}){runs}"
    holds = (f"; work going on: {going_on(card['holds'])}" if card.get("holds") else "") + runs
    if card["idle_since"] is not None:
        idle = span(max(0, int(now - card["idle_since"]) // 60))
        return f"card: idle since {utc(card['idle_since'], '%Y-%m-%dT%H:%MZ')} ({idle}){holds}"
    if card.get("idle_unknown"):
        return f"card: idle (since when, not known){holds}"
    return f"card: {card_parts(card)}{holds}"


def card_sentence(card, now):
    """The stop dialog's words about the card, the work that goes on (`card hold`) and a planned stop."""
    words = _on_the_card(card, now)
    if card.get("holds"):
        words += f" {'But work is going on' if card_is_idle(card) else 'Work is going on too'}: {going_on(card['holds'])}."
    words += run_sentence(card) + (f" A stop cuts {'it' if len(card['runs']) == 1 else 'them'} off." if card.get("runs") else "")
    return f"{words} {card['stop_line']}" if card.get("stop_line") else words


def run_sentence(card):
    """A dialog's sentence about the runs of server-job, with a space before it; "" if none goes, or nobody asked."""
    words = serverjobruns.in_words(card.get("runs", []))
    return f" {words[0].upper()}{words[1:]}." if words else ""


def _on_the_card(card, now):
    """The stop dialog's sentence about what runs, waits and reserves."""
    if "problem" in card:
        return "What is on the card could not be asked."
    if card["idle_since"] is not None:
        idle = f" ({span(max(0, int(now - card['idle_since']) // 60))})"
        return f"The card has been idle since {utc(card['idle_since'], '%H:%MZ')}{idle}."
    if card.get("idle_unknown"):
        return "The card is idle."
    return f"On the card: {card_parts(card)}. A stop cuts that off."


def card_json(card, now):
    """The card as `state --json` gives it."""
    if "problem" in card:
        return {"problem": card["problem"]}
    idle = card["idle_since"]
    return {"running": card["running"], **({"running_beside": card["running_beside"]} if "running_beside" in card else {}), "waiting": card["waiting"],
            "reserved": None if card["reserved"] is None else {
                **card["reserved"], "until": None if card["reserved"]["until"] is None else utc(card["reserved"]["until"], "%Y-%m-%dT%H:%M:%SZ")},
            "idle_since": None if idle is None else utc(idle, "%Y-%m-%dT%H:%M:%SZ"),
            "idle_minutes": None if idle is None else max(0, int(now - idle) // 60),
            **({"holds": [{**hold, "since": utc(hold["since"], "%Y-%m-%dT%H:%M:%SZ"), "until": utc(hold["until"], "%Y-%m-%dT%H:%M:%SZ")}
                          for hold in card["holds"]]} if card.get("holds") else {}),
            **({"stop_line": card["stop_line"]} if card.get("stop_line") else {})}


WITHIN = re.compile(r"([1-9][0-9]*)([mh])")
ALLOWANCE_FIELDS = ("server", "given", "until", "reason", "how")


def within(text):
    """--within: a time up to 24 hours, as a number and m or h; its seconds."""
    found = WITHIN.fullmatch(text)
    seconds = int(found.group(1)) * (60 if found.group(2) == "m" else 3600) if found else 0
    if not 0 < seconds <= 86400:
        raise argparse.ArgumentTypeError(f"'{text}' is not a time up to 24 hours: give a number and m or h, "
                                         "such as 90m or 12h")
    return seconds


def signature(allowance, key):
    """The signature of an OK given ahead: HMAC-SHA256 with the seed over its fields, in a fixed order."""
    body = json.dumps([allowance[field] for field in ALLOWANCE_FIELDS], separators=(",", ":"))
    return hmac.new(key, body.encode("utf-8"), hashlib.sha256).hexdigest()


def signed(allowance, key):
    """The OK given ahead as it is kept: its fields and their signature."""
    return {**{field: allowance[field] for field in ALLOWANCE_FIELDS}, "signature": signature(allowance, key)}


def check_allowance(text, key, name, now, prog="vmiao-server"):
    """The OK given ahead in `text`, if vmiao-server signed it, for this server, and it is not past its time."""
    unsigned = Refused("", 173, f"not signed by {prog}")
    try:
        record = json.loads(text)
        allowance = {field: record[field] for field in ALLOWANCE_FIELDS}
        good = hmac.compare_digest(str(record["signature"]), signature(allowance, key))
    except (ValueError, TypeError, KeyError):
        raise unsigned from None
    if not good:
        raise unsigned
    if allowance["server"] != name:
        raise Refused("", 173, f"given for server {allowance['server']}")
    if now >= allowance["until"]:
        raise Refused("", 173, f"past its time, {utc(allowance['until'], '%Y-%m-%dT%H:%MZ')}")
    return allowance


def firewall_rules(text, port):
    """The (address range, description) of each rule in the security groups' permissions that lets TCP in on port."""
    try:
        permissions = json.loads(text)
        if not isinstance(permissions, list):
            raise TypeError(permissions)
        rules = []
        for permission in permissions:
            protocol = permission["IpProtocol"]
            if protocol != "-1" and not (protocol == "tcp" and permission["FromPort"] <= port <= permission["ToPort"]):
                continue
            rules += [(entry["CidrIp"], entry.get("Description", "")) for entry in permission.get("IpRanges", [])]
            rules += [(entry["CidrIpv6"], entry.get("Description", ""))
                      for entry in permission.get("Ipv6Ranges", [])]
        for cidr, _description in rules:
            ipaddress.ip_network(cidr, strict=False)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Refused("vmiao-server: AWS's answer about the firewall is not in the form vmiao-server knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return rules


def letting_in(rules, address):
    """The first rule's address range that holds this address; None if no rule does."""
    where = ipaddress.ip_address(address)
    for cidr, _description in rules:
        network = ipaddress.ip_network(cidr, strict=False)
        if network.version == where.version and where in network:
            return cidr
    return None
