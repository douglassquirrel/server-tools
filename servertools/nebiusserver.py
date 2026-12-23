"""ning-server: start, stop and look at a server on Nebius, with Squirrel's OK for each start or stop.

PLAN.md, "ning-server", says what it does. It shares vmiao-server's steps (the OK, the code from the phone, the record,
the OK given ahead, the card, the host key check) and has its own for Nebius: the key's private folder, the calls to
Nebius's command-line tool `nebius`, its states and its firewall of named rules.
"""
import argparse
import base64
import binascii
import ipaddress
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from servertools import awsserver as aws
from servertools import servers
from servertools.awsserver import Refused, say, span, utc

PROG = "ning-server"
OWN_CODES = {120: 170, 121: 171, 122: 171}
EXIT_CODES = """exit codes:
  0    done, or nothing to do
  2    bad arguments
  130  stopped by Ctrl-C or the window closing: what was asked of Nebius may go on; the key's folder is removed
  170  the settings file is missing or wrong; the server has no nebius_instance, nebius_project, nebius_secret and
       hourly_cost, or is on AWS; several servers, no default, and --server names none; let-me-in: only the network's
       default security group is on the machine
  171  the server is refused: not in the settings file, or not in known_hosts
  172  NEBIUS_SERVICE_ACCOUNT_ID, NEBIUS_PUBLIC_KEY_ID, NEBIUS_PRIVATE_KEY or TOTP_SEED missing or wrong in the
       environment
  173  not approved: cancelled, the dialog gave up or could not be shown, a wrong or used code
  174  Nebius refused or did not answer, or nebius is not installed
  175  Nebius has not enough resources to start the server now
  176  the server is in a state this cannot act on, or did not reach the state in time
  177  THE SERVER'S HOST KEY IS NOT THE ONE KNOWN: nothing was written; do not connect
  178  the started server does not answer on its ssh port
  179  the settings file, known_hosts, the record or the code file cannot be written
  181  stop --unattended: card has work on the server, or cannot be asked; the OK is kept
  182  firewall: the server's firewall keeps this Mac out
  183  let-me-in: the Mac's address is not one public IPv4 address"""

INSTANCE = re.compile(r"computeinstance-[a-z0-9]+")
PROJECT = re.compile(r"project-[a-z0-9]+")
NEBIUS_FORMS = {
    "nebius_instance": (INSTANCE, ("an instance id: it is computeinstance- and lower-case letters and digits, such "
                                   "as computeinstance-e05vmfpsxjxcphzxbm")),
    "nebius_project": (PROJECT, ("a project id: it is project- and lower-case letters and digits, such as "
                                 "project-e00a1b2c3d4e5f")),
    "nebius_secret": (aws.SECRET_SET, "a secret set's name: it is letters, digits, '.', '_' and '-'"),
    "hourly_cost": (aws.COST, "a cost: write a number and a currency, such as 1.80 USD"),
}
KEY_VALUES = ("NEBIUS_SERVICE_ACCOUNT_ID", "NEBIUS_PUBLIC_KEY_ID", "NEBIUS_PRIVATE_KEY")
# Nebius's instance states (compute v1 InstanceStatus.InstanceState); ning-server says them in lower case.
STATES = ("UNSPECIFIED", "CREATING", "UPDATING", "STARTING", "RUNNING", "STOPPING", "STOPPED", "DELETING", "ERROR")
PROFILE = "ning-server"
ENDPOINT = "api.nebius.cloud"
# The command-line tool's exit codes (docs.nebius.com/cli/exit-codes) that ning-server says in its own words.
SIGN_IN, PERMISSION, NO_RESOURCES = 7, 15, 25
POWER_ROLE = "the key's service account needs the role compute.instance-power-operator on the machine"
RULES_ROLE = ("the firewall needs a key whose service account may see and change that group's rules (Nebius's editor "
              "role on it)")
OWN_RULE = "ning-server-let-me-in-"
OWN_RULE_TIME = re.compile(r"ning-server-let-me-in-([0-9]{8}t[0-9]{4}z)")


def nebius_settings(server, name, path):
    """The server's instance, project, secret set and hourly rate, from its section of the settings."""
    where = f"{PROG}: {path}: [server {name}]"
    on_aws = [key for key in ("aws_instance", "aws_region", "aws_secret") if server.get(key)]
    if on_aws:
        raise Refused(f"{where} is on AWS (its {on_aws[0]} line), not on Nebius: vmiao-server is the command for it",
                      170)
    if all(server.get(key) is None for key in NEBIUS_FORMS):
        raise Refused(f"{where} has no nebius_instance, nebius_project, nebius_secret and hourly_cost: {PROG} needs "
                      "all four (see the README)", 170)
    for key, (form, what) in NEBIUS_FORMS.items():
        value = server.get(key) or ""
        if not form.fullmatch(value):
            raise Refused(f"{where} {key} '{value}' is not {what}", 170)
    rate, currency = aws.COST.fullmatch(server["hourly_cost"]).groups()
    return {"instance": server["nebius_instance"], "project": server["nebius_project"],
            "secret": server["nebius_secret"], "rate": Decimal(rate), "currency": currency}


def read_instance(text):
    """The state, public address and security groups from Nebius's answer to `compute instance get`."""
    try:
        answer = json.loads(text)
        state = answer["status"]["state"]
        if not isinstance(state, str) or state not in STATES:
            raise ValueError(state)
        cards = answer["status"].get("network_interfaces") or []
        card = cards[0] if cards else {}
        public = (card.get("public_ip_address") or {}).get("address")
        address = None if not public else str(ipaddress.ip_address(public.split("/")[0]))
        groups = [group["id"] for group in card.get("security_groups") or []]
        if not all(isinstance(group, str) and group for group in groups):
            raise ValueError(groups)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        raise Refused(f"{PROG}: Nebius's answer about the server is not in the form {PROG} knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return {"state": state.lower(), "address": address, "groups": groups, "since": None}


def running_time(info, now, rate):
    """Minutes since ning-server's own start and their cost, for a running server whose start it made; else None."""
    if info["state"] != "running" or info["since"] is None:
        return None, None
    minutes = max(0, int(now - info["since"].timestamp()) // 60)
    return minutes, (rate * minutes / 60).quantize(Decimal("0.01"), ROUND_HALF_UP)


def state_line(name, info, now, rate, currency):
    """The one line `state` prints."""
    if info["state"] != "running":
        return f"{name}: {info['state']}"
    where = f"at {info['address']}" if info["address"] else "with no public address"
    minutes, cost = running_time(info, now, rate)
    if minutes is None:
        return f"{name}: running {where} (started outside {PROG}: since when, not known)"
    return (f"{name}: running {where} since {info['since']:%Y-%m-%dT%H:%MZ} ({span(minutes)}, about {cost} {currency} "
            f"at {rate} {currency} an hour)")


def state_json(name, info, now, rate, currency):
    """What `state --json` prints, without the card."""
    minutes, cost = running_time(info, now, rate)
    return {"server": name, "state": info["state"], "address": info["address"],
            "since": None if minutes is None else f"{info['since']:%Y-%m-%dT%H:%M:%SZ}",
            "minutes": minutes, "cost": None if cost is None else float(cost), "currency": currency}


def nebius_words(err):
    """What nebius said went wrong: its `Error:` line without that word, never its trace or request ids."""
    lines = [line.strip() for line in err.splitlines() if line.strip()]
    for line in lines:
        if line.startswith("Error:"):
            return line[len("Error:"):].strip() or "(it said nothing more)"
    return lines[-1][:300] if lines else "(it said nothing)"


def nebius_refusal(run, what, done, role):
    """Nebius's refusal, in ning-server's words: a sign-in refused, a permission refused, or nebius's own line."""
    if done.returncode == SIGN_IN:
        return Refused(f"{PROG}: Nebius refused the sign-in with the key from the secret set {run.secret}: check its "
                       "NEBIUS_SERVICE_ACCOUNT_ID, NEBIUS_PUBLIC_KEY_ID and NEBIUS_PRIVATE_KEY", 174)
    if done.returncode == PERMISSION:
        return Refused(f"{PROG}: Nebius refused to {what}: permission denied; {role}", 174)
    return Refused(f"{PROG}: Nebius refused to {what}: {nebius_words(done.stderr)}", 174)


def private_key(value, secret):
    """The key's PEM text, from NEBIUS_PRIVATE_KEY: the PEM text itself, or the key file in base64 on one line (a secret
    set holds no value with a line break: open question 133); a refusal for anything else, never naming the value."""
    text = value
    if "PRIVATE KEY-----" not in text:
        try:
            text = base64.b64decode("".join(value.split()), validate=True).decode("utf-8")
        except (binascii.Error, ValueError, UnicodeDecodeError):
            text = ""
    if "PRIVATE KEY-----" not in text:
        raise Refused(f"{PROG}: NEBIUS_PRIVATE_KEY in the environment is neither a private key in PEM form nor one in "
                      f"base64 on one line: put it into the secret set again, as  base64 < KEY.pem | tr -d '\\n' | "
                      f"secrets set --stdin {secret} NEBIUS_PRIVATE_KEY", 172)
    return text if text.endswith("\n") else text + "\n"


def choose_server(settings, name, path):
    """The server's name: the one given, else the only one in the settings file, else the file's default."""
    chosen = servers.chosen_server(settings, name)
    if chosen is not None:
        return chosen
    names = sorted(settings["servers"])
    raise Refused(f"{PROG}: the settings file has more than one server: name one with --server ({', '.join(names)})"
                  if names else f"{PROG}: {path} names no server", 170)


def build_parser():
    parser = argparse.ArgumentParser(
        prog=PROG, allow_abbrev=False,
        description="Start, stop and look at a server on Nebius named in the settings file. A start or a stop needs an "
                    "OK for that one action: a dialog on this Mac, or --code with the code the phone's authenticator "
                    "app shows. Run it through the secret set that holds the Nebius key, as  secrets run SET -- "
                    "ning-server VERB. A stop is asked of Nebius, never made by shutting the server down from "
                    "inside.\n\n"
                    "  ning-server [--settings FILE] [--server NAME] state [--json]\n"
                    "  ning-server [--settings FILE] [--server NAME] start [--retry-minutes N] [--code CODE] "
                    "[--dry-run]\n"
                    "  ning-server [--settings FILE] [--server NAME] stop [--code CODE | --unattended] [--dry-run]\n"
                    "  ning-server [--settings FILE] [--server NAME] allow-stop [--within DURATION] [--reason TEXT] "
                    "[--code CODE]\n"
                    "  ning-server [--settings FILE] [--server NAME] firewall [--json]\n"
                    "  ning-server [--settings FILE] [--server NAME] let-me-in [--keep RANGE]... [--code CODE] "
                    "[--dry-run]",
        epilog=EXIT_CODES, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--settings", help="the settings file (default: SERVER_TOOLS_SETTINGS, else servers.conf here)")
    parser.add_argument("--server", metavar="NAME", help="the server (default: the only one in the settings, else the "
                                                         "file's default)")
    verbs = parser.add_subparsers(dest="verb", metavar="VERB", required=True)
    state = verbs.add_parser("state", allow_abbrev=False,
                             help="say whether the server runs, where, since when and at what cost")
    state.add_argument("--json", action="store_true", help="say it as JSON")
    for verb, words in (("start", "start the server, with an OK"), ("stop", "stop the server, with an OK"),
                        ("allow-stop", "give the OK ahead for one stop without asking (stop --unattended)")):
        sub = verbs.add_parser(verb, allow_abbrev=False, help=words)
        sub.set_defaults(unattended=False)
        if verb == "start":
            sub.add_argument("--retry-minutes", type=aws.minutes, default=0, metavar="N",
                             help="while Nebius has not enough resources, ask again every 3 minutes for up to N "
                                  "minutes")
        if verb == "allow-stop":
            sub.add_argument("--within", type=aws.within, default=12 * 3600, metavar="DURATION",
                             help="how long the OK lasts: a number and m or h, at most 24h (default 12h)")
            sub.add_argument("--reason", default="", help="a few words on why, shown in the dialog and kept")
            sub.set_defaults(dry_run=False)
        ok = sub.add_mutually_exclusive_group()
        ok.add_argument("--code", help="the OK: the 6 digits the phone's authenticator app shows now")
        if verb == "stop":
            ok.add_argument("--unattended", action="store_true",
                            help="stop on an OK given ahead with allow-stop, using it up; never asks")
        if verb != "allow-stop":
            sub.add_argument("--dry-run", action="store_true",
                             help="check everything and say what it would do; Nebius has no dry run, so nothing is "
                                  "asked of it but a look")
    wall = verbs.add_parser("firewall", allow_abbrev=False,
                            help="whether the server's firewall lets this Mac in on its ssh port; reads only")
    wall.add_argument("--json", action="store_true", help="say it as JSON")
    door = verbs.add_parser("let-me-in", allow_abbrev=False,
                            help="with an OK, let this Mac in on the server's ssh port and delete the rules let-me-in "
                                 "added before")
    door.add_argument("--keep", type=aws.address_range, action="append", default=[], metavar="RANGE",
                      help="an address range whose rule let-me-in added is kept, not deleted (again for more)")
    door.add_argument("--code", help="the OK: the 6 digits the phone's authenticator app shows now")
    door.add_argument("--dry-run", action="store_true", help="say what it would change, and change nothing")
    return parser


class Run(aws.Run):
    """One run of ning-server: its arguments, clock, settings and server, checked before Nebius is asked anything, and
    the private folder that holds the key while nebius runs. It shares vmiao-server's steps through aws.Run's words."""

    prog = PROG
    files = "ning-server"
    machine = "Ning"

    @property
    def secret(self):
        return self.nebius["secret"]

    def __init__(self, args, clock):   # not super().__init__, which is AWS's: ning-server reads its own lines
        self.args, self.clock = args, clock
        self.path = servers.settings_path(args.settings)
        try:
            self.settings = servers.read_settings(self.path, PROG)
            self.name = choose_server(self.settings, args.server, self.path)
            self.server = servers.check_server(self.settings, self.name, PROG, need_all=args.verb != "stop")
        except servers.ServerError as error:
            raise Refused(error.message, OWN_CODES[error.code]) from None
        if args.verb == "stop":
            self.say_not_needed()
        self.nebius = nebius_settings(self.server, self.name, self.path)
        self.aws = self.nebius   # the shared steps read the rate and currency from here
        self.keep_failed = False
        for variable in KEY_VALUES:
            self.need(variable)
        self.key_text = private_key(os.environ["NEBIUS_PRIVATE_KEY"], self.secret)
        self.folder = None      # the key's private folder, made at the first call to nebius
        self.since = None       # when ning-server's own last start was asked for, from the state file
        self.since_read = False

    def need(self, variable):
        """A secret's value from the environment, or a refusal naming it (never its value)."""
        value = os.environ.get(variable, "")
        if not value:
            raise Refused(f"{PROG}: {variable} is not set: run {PROG} through its secret set, as  secrets run "
                          f"{self.nebius['secret']} -- {PROG} {self.args.verb}", 172)
        return value

    def config(self):
        """nebius's settings file for this run, in a folder of its own that only this user can open, with the key;
        made at the first call to nebius (PLAN.md "ning-server", item 2)."""
        if self.folder is not None:
            return os.path.join(self.folder, "config.yaml")
        self.folder = tempfile.mkdtemp(prefix="ning-server-")   # mode 700
        os.chmod(self.folder, 0o700)
        key = os.path.join(self.folder, "key.pem")
        handle = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as written:
            os.fchmod(written.fileno(), 0o600)
            written.write(self.key_text)
        config = os.path.join(self.folder, "config.yaml")
        done = self.nebius_run(["-c", config, "profile", "create", PROFILE, "--endpoint", ENDPOINT,
                                "--service-account-id", os.environ["NEBIUS_SERVICE_ACCOUNT_ID"],
                                "--public-key-id", os.environ["NEBIUS_PUBLIC_KEY_ID"],
                                "--private-key-file-path", key, "--parent-id", self.nebius["project"], "--skip-auth"],
                               "take the key")
        if done.returncode != 0:
            raise Refused(f"{PROG}: nebius could not take the key from the secret set {self.secret}: "
                          f"{nebius_words(done.stderr)}", 174)
        return config

    def remove_folder(self):
        """The key's private folder deleted, whatever happened."""
        if self.folder is not None:
            shutil.rmtree(self.folder, ignore_errors=True)
            self.folder = None

    def nebius_run(self, argv, what):
        """nebius with these arguments; its finished process. Its home is the private folder, so that it reads and
        writes nothing of the user's own (~/.nebius), and the key and the seed are not in its environment."""
        env = {key: value for key, value in os.environ.items() if key not in ("NEBIUS_PRIVATE_KEY", "TOTP_SEED")}
        if self.folder is not None:
            env["HOME"] = self.folder
        try:
            return subprocess.run(["nebius", *argv], capture_output=True, text=True, stdin=subprocess.DEVNULL,
                                  check=False, timeout=300, env=env)
        except FileNotFoundError:
            raise Refused(f"{PROG}: Nebius's command-line tool, nebius, is not installed: install it with  brew install "
                          "--cask nebius", 174) from None
        except subprocess.TimeoutExpired:
            raise Refused(f"{PROG}: Nebius did not answer in 5 minutes when asked to {what}: try again later",
                          174) from None

    def call(self, words, what):
        """nebius WORDS --format json with this run's settings and profile; its finished process."""
        config = self.config()
        return self.nebius_run(["-c", config, "-p", PROFILE, *words, "--format", "json"], what)

    def ask(self, words, what, role):
        """A call that must succeed: its output, else Nebius's refusal."""
        done = self.call(words, what)
        if done.returncode != 0:
            raise nebius_refusal(self, what, done, role)
        return done.stdout

    def describe(self):
        info = read_instance(self.ask(["compute", "instance", "get", "--id", self.nebius["instance"]],
                                      f"look at {self.name}", POWER_ROLE))
        if not self.since_read:
            self.since, self.since_read = self.kept_since(), True
        if info["state"] not in ("running", "starting"):
            self.since = None
        info["since"] = self.since
        self.keep(info)
        return info

    def state_path(self):
        return self.path.parent / f"ning-server-state-{self.name}.json"

    def kept_since(self):
        """When ning-server last started the server, from the state file it keeps; None if it is not known."""
        try:
            kept = json.loads(self.state_path().read_text(encoding="utf-8"))
            if kept.get("server") != self.name or kept.get("state") not in ("running", "starting"):
                return None
            return datetime.strptime(kept["since"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        except (OSError, UnicodeDecodeError, ValueError, TypeError, KeyError, AttributeError):
            return None

    def keep(self, info):
        """The last known state, beside the settings file, for anyone to read; it is also where `since` is kept."""
        if getattr(self.args, "dry_run", False):
            return
        now = self.clock.now()
        kept = state_json(self.name, info, now, self.nebius["rate"], self.nebius["currency"])
        if info["state"] == "starting" and info["since"] is not None:
            kept["since"] = f"{info['since']:%Y-%m-%dT%H:%M:%SZ}"
        del kept["address"]
        kept["read"] = utc(now, "%Y-%m-%dT%H:%M:%SZ")
        path = self.state_path()
        try:
            aws.write_whole(path, json.dumps(kept) + "\n", "the state file", PROG)
            os.chmod(path, 0o644)
        except (Refused, OSError) as refused:
            if not self.keep_failed:
                print(f"{getattr(refused, 'message', refused)}: going on without it", file=sys.stderr)
            self.keep_failed = True


def state(run):
    info = run.describe()
    card, now = run.ask_card(info), run.clock.now()
    if run.args.json:
        answer = state_json(run.name, info, now, run.nebius["rate"], run.nebius["currency"])
        answer["card"] = None if card is None else aws.card_json(card, now)
        print(json.dumps(answer))
        return 0
    print(state_line(run.name, info, now, run.nebius["rate"], run.nebius["currency"]))
    if card is not None:
        print(aws.card_line(card, now))
    return 0


def wait_for(run, record, want, passing, verb):
    """Ask Nebius every 6 s, for up to 10 minutes, until the server is `want` (with an address, if running)."""
    end = run.clock.now() + 600
    while True:
        run.clock.sleep(6)
        info = run.describe()
        if info["state"] == want and (want != "running" or info["address"]):
            return info
        if info["state"] not in (want, passing):
            record.line(f"the server went {info['state']}")
            raise Refused(f"{PROG}: {run.name} is {info['state']}, which was not expected: nothing further was done; "
                          "tell Squirrel", 176)
        if run.clock.now() >= end:
            record.line(f"still {info['state']} after 10 minutes")
            raise Refused(f"{PROG}: {run.name} is not {want} 10 minutes after the {verb} was asked for (it is "
                          f"{info['state']}): look with  {PROG} state", 176)


def dry_words(run, verb, ok=True):
    """What a dry run says it would do: Nebius has no dry run, so it was asked nothing but a look."""
    asked = "ask for the OK, then ask" if ok else "ask"
    return (f"dry run: {run.name} is {'stopped' if verb == 'start' else 'running'}; {PROG} would {asked} Nebius to "
            f"{verb} it (Nebius has no dry run: nothing was asked of it)")


def dry_ok(run, record):
    """In a dry run, a code given is checked (and taken) as in a real one; no dialog is opened."""
    if run.args.code is not None:
        aws.approve(run, record, "")


def ask_start(run, record):
    """Ask Nebius to start the server; while it has not enough resources, again every 3 minutes until
    --retry-minutes."""
    end = run.clock.now() + 60 * run.args.retry_minutes
    while True:
        asked = run.clock.now()
        done = run.call(["compute", "instance", "start", "--id", run.nebius["instance"], "--async"],
                        f"start {run.name}")
        if done.returncode == 0:
            run.since = datetime.fromtimestamp(asked, timezone.utc)
            say(record, "asked Nebius to start it: done", f"asked Nebius to start {run.name}")
            return
        if done.returncode != NO_RESOURCES:
            record.line(f"asked Nebius to start it: refused (exit {done.returncode}): {nebius_words(done.stderr)}")
            raise nebius_refusal(run, f"start {run.name}", done, POWER_ROLE)
        record.line(f"asked Nebius to start it: not enough resources ({nebius_words(done.stderr)})")
        if run.clock.now() + 180 > end:
            raise Refused(f"{PROG}: Nebius has not enough resources to start {run.name} now: try again later, or with "
                          "--retry-minutes N", 175)
        print(f"{utc(run.clock.now(), '%H:%MZ')} Nebius has not enough resources for {run.name} yet: asking again in "
              "3 minutes", flush=True)
        run.clock.sleep(180)


def running_at(run, record, info, words):
    """A running server: it must have a public address for ssh; then the settings are brought up to it."""
    if not info["address"]:
        record.line("running with no public address")
        raise Refused(f"{PROG}: {run.name} is running with no public address, so it cannot be reached over ssh: look "
                      "at its network card in Nebius's console; tell Squirrel", 176)
    say(record, f"running at {info['address']}", words)
    aws.catch_up(run, record, info["address"])


def start(run):
    record = aws.Record(run)
    record.line(f"run from {os.getcwd()}")
    info = run.describe()
    record.line(f"the server is {info['state']}")
    if info["state"] == "running":
        running_at(run, record, info, f"{run.name}: running at {info['address']} (nothing to do)")
        return 0
    if info["state"] == "stopped":
        if run.args.dry_run:
            dry_ok(run, record)
            say(record, dry_words(run, "start"))
            return 0
        aws.approve(run, record, f"Start Ning {run.name}? It costs about {run.nebius['rate']} {run.nebius['currency']} "
                                 "an hour while it runs.")
        ask_start(run, record)
    elif info["state"] == "starting":
        if run.args.dry_run:
            say(record, f"dry run: {run.name} is starting; {PROG} would wait for it to run")
            return 0
    else:
        raise Refused(f"{PROG}: {run.name} is {info['state']}: it cannot be started now"
                      + (": start it once it has stopped" if info["state"] == "stopping" else "; tell Squirrel"), 176)
    info = wait_for(run, record, "running", "starting", "start")
    running_at(run, record, info, f"{run.name} is running at {info['address']}")
    if not run.args.dry_run:
        print(state_line(run.name, info, run.clock.now(), run.nebius["rate"], run.nebius["currency"]))
    return 0


def stop_question(run, info, card, now):
    """The stop dialog's words: how long it has run and what it has cost, if ning-server started it, and the card."""
    minutes, cost = running_time(info, now, run.nebius["rate"])
    ran = (f"It has been running {span(minutes)}, about {cost} {run.nebius['currency']} so far." if minutes is not None
           else f"It was started outside {PROG}: how long it has run is not known.")
    return f"Stop Ning {run.name}? {ran}" + ("" if card is None else " " + aws.card_sentence(card, now))


def stop(run):
    """Stop the server by asking Nebius: never by shutting it down from inside, which would leave it billed (PLAN.md
    "ning-server", item 6)."""
    record = aws.Record(run)
    record.line(f"run from {os.getcwd()}")
    key = aws.read_seed(run.need("TOTP_SEED"), run.secret, PROG) if run.args.unattended else None
    info = run.describe()
    record.line(f"the server is {info['state']}")
    if info["state"] == "stopped":
        print(f"{run.name}: stopped (nothing to do)")
        return 0
    if info["state"] == "running" and run.args.unattended:
        aws.unattended(run, record, info, key)
        if run.args.dry_run:
            say(record, dry_words(run, "stop", ok=False))
            return 0
    elif info["state"] == "running":
        now = run.clock.now()
        card = run.ask_card(info)
        if card is not None:
            say(record, aws.card_line(card, now))
        if run.args.dry_run:
            dry_ok(run, record)
            say(record, dry_words(run, "stop"))
            return 0
        aws.approve(run, record, stop_question(run, info, card, now))
    if info["state"] == "running":
        done = run.call(["compute", "instance", "stop", "--id", run.nebius["instance"], "--async"], f"stop {run.name}")
        if done.returncode != 0:
            record.line(f"asked Nebius to stop it: refused (exit {done.returncode}): {nebius_words(done.stderr)}")
            raise nebius_refusal(run, f"stop {run.name}", done, POWER_ROLE)
        say(record, "asked Nebius to stop it: done", f"asked Nebius to stop {run.name}")
    elif info["state"] != "stopping":
        raise Refused(f"{PROG}: {run.name} is {info['state']}: it cannot be stopped now"
                      + (": stop it once it runs" if info["state"] == "starting" else "; tell Squirrel"), 176)
    elif run.args.dry_run:
        say(record, f"dry run: {run.name} is stopping; {PROG} would wait for it to stop")
        return 0
    wait_for(run, record, "stopped", "stopping", "stop")
    say(record, "stopped", f"{run.name}: stopped")
    return 0


def allow_stop(run):
    return aws.allow_stop(run)


# The firewall: the security groups on the machine's network card, and their rules, each named; a rule cannot be
# changed, only made or deleted (PLAN.md "ning-server", item 7).

def read_group(run, group):
    """Whether a security group is its network's default one (which lets everything in, and cannot be changed)."""
    text = run.ask(["vpc", "security-group", "get", "--id", group], f"look at {group}", RULES_ROLE)
    try:
        answer = json.loads(text)
        default = (answer.get("status") or {}).get("default", False)
        if not isinstance(default, bool):
            raise TypeError(default)
    except (ValueError, TypeError, AttributeError):
        raise Refused(f"{PROG}: Nebius's answer about the security group {group} is not in the form {PROG} knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return default


def read_rules(run, group, port):
    """The ingress rules of a group that cover TCP on this port: (rule id, name, address ranges, allow)."""
    text = run.ask(["vpc", "security-rule", "list", "--parent-id", group, "--all"], f"list the rules of {group}",
                   RULES_ROLE)
    try:
        items = json.loads(text).get("items") or []
        rules = []
        for item in items:
            spec, status = item["spec"], item.get("status") or {}
            ingress = spec.get("ingress")
            if ingress is None or status.get("direction", "INGRESS") != "INGRESS":
                continue
            ports = ingress.get("destination_ports") or []
            if spec.get("protocol") not in ("TCP", "ANY") or (ports and port not in ports):
                continue
            cidrs = [str(ipaddress.ip_network(cidr, strict=False)) for cidr in ingress.get("source_cidrs") or []]
            rules.append({"id": item["metadata"]["id"], "name": item["metadata"].get("name") or "", "cidrs": cidrs,
                          "allow": spec.get("access") == "ALLOW", "group": group})
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Refused(f"{PROG}: Nebius's answer about the firewall is not in the form {PROG} knows: "
                      f"{text.strip()[:200]!r}", 174) from None
    return rules


def firewall_plan(run):
    """The machine's groups (id, default) and the ssh port's rules in the groups that are not a default one."""
    info = run.describe()
    if not info["groups"]:
        raise Refused(f"{PROG}: Nebius names no security group on {run.name}'s network card: look in Nebius's console",
                      174)
    groups = [(group, read_group(run, group)) for group in info["groups"]]
    defaults = [group for group, default in groups if default]
    rules = [] if defaults else [rule for group, _ in groups for rule in read_rules(run, group, run.server["port"])]
    return groups, defaults, rules


def let_in_by(rules, mac):
    """The first allowing range that holds the Mac's address; None if none does, or a deny rule covers it."""
    where = ipaddress.ip_address(mac)

    def holds(cidr):
        network = ipaddress.ip_network(cidr)
        return network.version == where.version and where in network
    if any(not rule["allow"] and any(holds(cidr) for cidr in rule["cidrs"]) for rule in rules):
        return None
    for rule in rules:
        for cidr in rule["cidrs"]:
            if rule["allow"] and holds(cidr):
                return cidr, rule
    return None


def default_words(run, defaults):
    return (f"{run.name}: the network's default security group ({', '.join(defaults)}) is on the machine: it lets "
            "everything in")


def firewall(run):
    """Whether the server's firewall lets this Mac in on its ssh port, and the rules for that port. Reads only."""
    port, mac = run.server["port"], aws.mac_address(PROG)
    _groups, defaults, rules = firewall_plan(run)
    listed = [(cidr, rule["name"]) for rule in rules if rule["allow"] for cidr in rule["cidrs"]]
    by = None if defaults else let_in_by(rules, mac)
    if run.args.json:
        print(json.dumps({"server": run.name, "mac_address": mac, "port": port, "let_in": bool(defaults or by),
                          "by": "default security group" if defaults else (by[0] if by else None),
                          "rules": [{"range": cidr, "name": name} for cidr, name in listed]}))
        return 0 if defaults or by else 182
    print(f"the Mac's address now: {mac}")
    if defaults:
        print(default_words(run, defaults))
        return 0
    if by:
        print(f"{run.name}: the firewall lets this Mac in on ssh (port {port}), by {by[0]} (rule {by[1]['name']})")
    else:
        print(f"{run.name}: the firewall keeps this Mac out on ssh (port {port}): run  {PROG} let-me-in  (with an OK), or "
              f"add {mac}/32 in Nebius's console")
    print(f"rules for ssh (port {port}):" + ("" if listed else " none"))
    for cidr, name in listed:
        print(f"  {cidr}  {name or '(no name)'}")
    return 0 if by else 182


def rule_time(name):
    """When let-me-in made a rule, from its name (ning-server-let-me-in-20270114t1930z); None if not its own."""
    found = OWN_RULE_TIME.fullmatch(name)
    if not found:
        return None
    try:
        return datetime.strptime(found.group(1).upper(), "%Y%m%dT%H%MZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def rule_words(rule):
    """An own rule as the plan lines name it: ning-server let-me-in and when, or its name."""
    when = rule_time(rule["name"])
    return f"ning-server let-me-in {when:%Y-%m-%dT%H:%MZ}" if when else rule["name"]


def old_words(rule, now):
    """An old rule as the dialog names it: its addresses (no /32) and when it was added."""
    where = ", ".join(cidr.removesuffix("/32") for cidr in rule["cidrs"])
    when = rule_time(rule["name"])
    if when is None:
        return f"{where}, added by let-me-in, when not known"
    return f"{where}, added {aws.added_when(aws.OWN_MARK + f'{when:%Y-%m-%dT%H:%MZ}', now)}"


def let_me_in_question(run, mac, add, old):
    """The dialog's question for this change."""
    now = run.clock.now()
    listed = [old_words(rule, now) for rule in old]
    removal = (f"{len(old)} old firewall rule{'s' if len(old) > 1 else ''}"
               + ("" if add else f" on Ning {run.name}") + ": "
               + (", ".join(listed[:-1]) + ", and " + listed[-1] if len(listed) > 1 else "".join(listed)))
    if not add:
        return f"Delete {removal}?"
    return (f"Let this Mac ({mac}) in to Ning {run.name} on ssh (port {run.server['port']})"
            + (f", and remove {removal}" if old else "") + "?")


def let_me_in(run):
    """Let this Mac in on the server's ssh port by a rule of its own, and delete its own older rules, with an OK."""
    port, mac = run.server["port"], aws.mac_address(PROG)
    aws.public_ipv4(mac, PROG)
    groups, defaults, rules = firewall_plan(run)
    own = [group for group, default in groups if not default]
    if not own:
        raise Refused(f"{PROG}: only the network's default security group ({', '.join(defaults)}) is on {run.name}, and "
                      "it cannot be changed: put the machine in a group of its own first (see the README)", 170)
    print(f"the Mac's address now: {mac}")
    if defaults:
        print(default_words(run, defaults) + ": nothing to do")
        return 0
    by = let_in_by(rules, mac)
    keep = {f"{mac}/32", *run.args.keep}
    old = [rule for rule in rules if rule["name"].startswith(OWN_RULE) and not keep.intersection(rule["cidrs"])]
    add = None if by else (own[0], f"{mac}/32")
    if not add and not old:
        print(f"{run.name}: this Mac ({mac}) is let in on ssh (port {port}), by {by[0]}: nothing to do")
        return 0
    record = aws.Record(run)
    if add:
        say(record, f"to add {add[1]} to {add[0]}", f"to add: {add[1]} to {add[0]}, for ssh (port {port})")
    for rule in old:
        cidrs = ", ".join(rule["cidrs"])
        say(record, f"to remove {cidrs} from {rule['group']} ({rule['id']})",
            f"to remove: {cidrs} from {rule['group']} ({rule_words(rule)})")
    if run.args.dry_run:
        dry_ok(run, record)
        say(record, "dry run: nothing was added or removed")
        return 0
    aws.approve(run, record, let_me_in_question(run, mac, add, old))
    if add:
        group, cidr = add
        name = OWN_RULE + utc(run.clock.now(), "%Y%m%dT%H%MZ").lower()
        done = run.call(["vpc", "security-rule", "create", "--parent-id", group, "--name", name, "--access", "allow",
                         "--protocol", "tcp", "--ingress-source-cidrs", cidr, "--ingress-destination-ports", str(port)],
                        f"add the rule for {cidr}")
        if done.returncode != 0:
            record.line(f"Nebius refused to add {cidr} (exit {done.returncode}): {nebius_words(done.stderr)}")
            raise nebius_refusal(run, f"add the rule for {cidr} to {group}", done, RULES_ROLE)
        say(record, f"added {cidr} to {group} as {name}", f"added {cidr} to {group}")
    for rule in old:
        cidrs = ", ".join(rule["cidrs"])
        done = run.call(["vpc", "security-rule", "delete", "--id", rule["id"]], f"delete the rule {rule['name']}")
        if done.returncode != 0:
            record.line(f"Nebius refused to delete {rule['id']} (exit {done.returncode}): {nebius_words(done.stderr)}")
            refused = nebius_refusal(run, f"delete the rule {rule['name']} ({cidrs})", done, RULES_ROLE)
            refused.message += " This Mac is let in; the old rule is left." if add or by else ""
            raise refused
        say(record, f"removed {cidrs} from {rule['group']} ({rule['id']})", f"removed {cidrs} from {rule['group']}")
    print(f"{run.name}: this Mac ({mac}) is let in on ssh (port {port})")
    return 0


VERBS = {"state": state, "start": start, "stop": stop, "allow-stop": allow_stop, "firewall": firewall,
         "let-me-in": let_me_in}


def interrupted(_signal, _frame):
    raise KeyboardInterrupt


def main(argv, clock=None):
    """Run ning-server with these arguments; returns the exit code. The key's private folder is deleted however the
    run ends: done, refused, Ctrl-C, or the Terminal window closed (SIGHUP) or the process told to end (SIGTERM)."""
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as stop_here:
        return 0 if stop_here.code == 0 else 2
    run = None
    before = {number: signal.signal(number, interrupted) for number in (signal.SIGHUP, signal.SIGTERM)}
    try:
        run = Run(args, clock or aws.Clock())
        return VERBS[args.verb](run)
    except Refused as refused:
        print(refused.message, file=sys.stderr)
        return refused.code
    except KeyboardInterrupt:
        print(f"{PROG}: stopped before the end: what was asked of Nebius may still go on: look with  {PROG} state",
              file=sys.stderr)
        return 130
    finally:
        if run is not None:
            run.remove_folder()
        for number, handler in before.items():
            signal.signal(number, handler)
