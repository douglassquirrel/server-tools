"""Tier 2 helpers: a state folder of the test's own, a fake clock, and card's main called in-process."""
import errno
import json
import os
import shlex
import subprocess
from pathlib import Path

import pytest

from servertools import card, cardstate, copyhome, drivemarks, serverwork

STUBS = Path(__file__).resolve().parent.parent / "stubs"
START = 1_800_000_000.0  # 2027-01-15T08:00:00Z


ENDS_AT_ONCE = ("true", "false")          # programs that a wait may really wait for: they never last


class FakeClock:
    """A clock that moves only when card waits. `at(t, action)` runs action once the clock reaches t."""

    def __init__(self):
        self.time = START
        self.actions = []
        self.real_wait = 0.005  # how long, really, a wait gives a child to end before fake time moves
        self.set_by = 0  # by how many seconds somebody has set the machine's clock

    def now(self):
        return self.time + self.set_by

    def steady(self):
        return self.time

    def at(self, seconds_after_start, action):
        self.actions.append((START + seconds_after_start, action))

    def sleep(self, seconds):
        self.time += seconds
        due = [entry for entry in self.actions if entry[0] <= self.time]
        for entry in due:
            self.actions.remove(entry)
            entry[1]()

    def wait_for(self, child, seconds):
        """As the real wait: back at once when the child ends, else after `seconds` (of fake time)."""
        try:
            return child.wait(timeout=30 if self._ends_at_once(child) else self.real_wait)
        except subprocess.TimeoutExpired:
            self.sleep(seconds)
            return None

    @staticmethod
    def _ends_at_once(child):
        words = getattr(child, "args", None)
        return isinstance(words, (list, tuple)) and len(words) == 1 and os.path.basename(str(words[0])) in ENDS_AT_ONCE


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture(autouse=True)
def no_real_uptime(monkeypatch):
    """No test reads the real machine's uptime: it would make a record's `since` times (fake ones) depend on how long
    the machine running the tests has been up (Miao task 87b). A test that wants an uptime gives one."""
    monkeypatch.setattr(cardstate, "machine_uptime", lambda path=None: None, raising=False)


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / "card state"
    path.mkdir()
    (path / "card.conf").write_text("OWNER=ana\nGRACE=5s\n", encoding="utf-8")
    return path


@pytest.fixture
def record(tmp_path, monkeypatch):
    path = tmp_path / "args"
    monkeypatch.setenv("CARD_TEST_RECORD", str(path))
    return path


def card_main(clock, *args):
    """card's main, in this process, with the fake clock."""
    return card.main(list(args), clock=clock)


def read_state(folder):
    return json.loads((folder / "state.json").read_text(encoding="utf-8"))


def write_state(folder, jobs=(), reservation=None, ended=(), next_number=None):
    state = {"next": next_number or len(jobs) + 1, "jobs": list(jobs), "reservation": reservation,
             "ended": list(ended)}
    (folder / "state.json").write_text(json.dumps(state), encoding="utf-8")


def other_job(number, process, who="film", limit=3600, state="running", stoppable=False):
    """A job of another card process, which `process` (a real child of the test) stands in for."""
    return {"id": number, "who": who, "command": ["make", "video"], "limit": limit,
            "stoppable": stoppable, "added": START - 60, "state": state, "pid": process.pid,
            "started": START - 30 if state == "running" else None, "requeued": False}


@pytest.fixture
def stand_in_process():
    """A real process standing in for another card process; ended with end()."""
    process = subprocess.Popen(["sleep", "300"])
    yield process
    if process.poll() is None:
        process.kill()
        process.wait()


def end(process):
    process.kill()
    process.wait()


assert os.access(STUBS / "record-args", os.X_OK)


CARD = STUBS.parent.parent / "card"
PROJECTS = "work it's"   # the folder on the invented server under which each project has its own


def set_setting(path, key, value):
    """Set `key = value` in the settings file's last section: the line put in place of one already there, else added
    at the end, so that no key is given twice (a file with a key twice cannot be read)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    last = max(number for number, line in enumerate(lines) if line.startswith("["))
    for number in range(last + 1, len(lines)):
        if lines[number].partition("=")[0].strip() == key:
            lines[number] = f"{key} = {value}"
            break
    else:
        lines.append(f"{key} = {value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


EXAMPLES = {"card": "card = /data/work/server-tools/current/card --dir /data/card-queue",
            "projects": "projects = /data/work"}


def no_line(program, settings, key, server="gex"):
    """The whole settings check's refusal of a server with no `key` line (Request 08, Settled 88), with its newline."""
    return (f"{program}: {settings}: [server {server}] has no {key} line: add one, such as {EXAMPLES[key]} (every step "
            "of server-tools needs it)\n")


def remove_setting(path, key):
    """Take every `key = ...` line out of the settings file, for a test of a server without it."""
    lines = path.read_text(encoding="utf-8").splitlines()
    path.write_text("\n".join(line for line in lines if line.partition("=")[0].strip() != key) + "\n", encoding="utf-8")


class Site:
    """An invented project and server for after-job: settings, known_hosts, key, a card queue, results."""

    def __init__(self, root, monkeypatch):
        self.project = root / "project folder"
        self.server = root / "server's disk"
        self.queue = self.server / "card queue"
        self.home = root / "home results"
        (self.project / "keys").mkdir(parents=True)
        self.queue.mkdir(parents=True)
        (self.queue / "card.conf").write_text("OWNER=squirrel\n", encoding="utf-8")
        (self.project / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
        (self.project / "known_hosts").write_text("203.0.113.7 ssh-ed25519 AAAAexample\n",
                                                  encoding="utf-8")
        self.settings = self.project / "servers.conf"
        self.write_settings()
        self.results = self.server / "results it's"
        (self.results / "sub").mkdir(parents=True)
        (self.results / "a.txt").write_text("alpha\n", encoding="utf-8")
        (self.results / "sub" / "b.txt").write_text("beta beta\n", encoding="utf-8")
        (self.results / "model.safetensors").write_text("big\n", encoding="utf-8")
        self.ssh_log = root / "ssh calls"
        self.ssh_fails = root / "ssh fails"
        self.stopped = root / "stopped"
        self.who = root / "who"
        self.tmux = root / "tmux sessions"
        self.tmux.mkdir()
        monkeypatch.setenv("PATH", f"{STUBS}:{os.environ['PATH']}")
        monkeypatch.setenv("AFTER_TEST_SSH_LOG", str(self.ssh_log))
        monkeypatch.setenv("AFTER_TEST_SSH_FAILS", str(self.ssh_fails))
        monkeypatch.setenv("AFTER_TEST_STOPPED", str(self.stopped))
        monkeypatch.setenv("AFTER_TEST_WHO", str(self.who))
        monkeypatch.setenv("AFTER_TEST_TMUX", str(self.tmux))
        self.caffeinate = root / "caffeinate args"
        monkeypatch.setenv("AFTER_TEST_CAFFEINATE", str(self.caffeinate))
        # copyhome's rsync (after-job copies through it) goes through the stand-in ssh to the Mac's own rsync here,
        # so a copy is real and a lost connection is made as for every other call.
        monkeypatch.setattr(copyhome, "RSYNC", str(STUBS / "rsync-over-ssh"))
        monkeypatch.chdir(self.project)

    def write_settings(self, card=True, stop=True, state=True, projects=True):
        lines = ["[project]", "log = server log", "known_hosts = known_hosts", "",
                 "[server gex]", "address = 203.0.113.7", "user = root", "key = keys/id_example"]
        if card:
            lines.append(f"card = {shlex.quote(str(CARD))} --dir {shlex.quote(str(self.queue))}")
        if stop:
            lines.append(f"stop = {shlex.quote(str(STUBS / 'stop-server'))} now")
        if state:
            lines.append(f"state = {shlex.quote(str(STUBS / 'server-state'))}")
        if projects:  # every server has one, as a settings file must from Request 08 (Settled 88)
            lines.append(f"projects = {self.server / PROJECTS}")
        self.settings.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def card_state(self, jobs=(), reservation=None, ended=()):
        write_state(self.queue, jobs, reservation, ended, next_number=100)

    def ssh_calls(self):
        if not self.ssh_log.exists():
            return []
        calls = self.ssh_log.read_bytes().decode("utf-8").split("\036")[:-1]
        return [[*words[:-1], asked_for(words[-1])] for words in (call.split("\0")[:-1] for call in calls)]


def asked_for(command):
    """A command for the server without the question for a private drive that stands before it in most calls (drivemarks.asking; test_every_call_asks.py holds it)."""
    words = shlex.split(command) if command.startswith("sh -c ") and drivemarks.STAY.strip() in command else []
    rest = words[words.index("--") + 1:] if "--" in words else []
    return rest[2] if words[2:3] == [drivemarks.STAND + drivemarks.STAY] and rest[:2] == ["sh", "-c"] and len(rest) == 3 else command


def ended_job(number, who="local-llm-trial", how="ended", code=0):
    return {"id": number, "who": who, "command": ["make", "video"], "exit": code, "how": how,
            "started": START - 600, "ended": START - 60}


COSTING = " The server may still be running, and costing."          # how after-job's last line ends, whenever it did not stop the server


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(serverwork, "stop_coming", lambda settings, server: ("", ""))          # none is planned there: what driver install and first-boot ask in two more calls is tested in test_server_about_to_stop.py
    return Site(tmp_path, monkeypatch)


SSH_CANNOT = "ssh cannot be started (Resource temporarily unavailable)"


@pytest.fixture
def ssh_starts(monkeypatch):
    """ssh starts for the first so many calls; the next one (or the next `fails` ones) cannot be started, and after those it starts again."""
    real, asked = subprocess.run, []

    def only(number, fails=1000):
        def run(argv, *args, **more):
            if os.path.basename(argv[0]) == "ssh":
                asked.append(argv)
                if number < len(asked) <= number + fails:
                    raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
            return real(argv, *args, **more)
        monkeypatch.setattr(subprocess, "run", run)
    return only


# vmiao-server: a site of its own, with stand-ins for aws, osascript and ssh-keyscan (tests/stubs) and nothing else on PATH
# but /bin, so that neither the real aws (in Homebrew's folder) nor the real osascript (in /usr/bin) can be reached.

KNOWN_KEY = ("ssh-ed25519", "AAAAC3NzaC1lZDI1NTE5AAAAIKnownServerKey")
OLD_ADDRESS = "203.0.113.7"
NEW_ADDRESS = "198.51.100.4"
RFC_SEED = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"   # RFC 6238's test key in base32
LAUNCHED = "2027-01-15T06:00:00+00:00"           # two hours before START


class AwsSite:
    """A project folder with a settings file naming server aws, and the stand-ins' answers and calls."""

    def __init__(self, root, monkeypatch):
        self.root = root
        self.project = root / "project folder"
        (self.project / "keys").mkdir(parents=True)
        (self.project / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
        self.known_hosts = self.project / "known_hosts"
        self.known_hosts.write_text(f"{OLD_ADDRESS} {' '.join(KNOWN_KEY)}\n", encoding="utf-8")
        self.settings = self.project / "servers.conf"
        self.settings.write_text(
            "# the shared settings\n[project]\nlog = server log\nknown_hosts = known_hosts\n\n[server aws]\n"
            f"address = {OLD_ADDRESS}\nuser = root\nkey = keys/id_example\naws_instance = i-0123456789abcdef0\n"
            "aws_region = eu-north-1\naws_secret = aws-example\nhourly_cost = 6.94 EUR\n"
            f"card = {shlex.quote(str(STUBS / 'aws-card'))} --dir '/srv/card queue'\nprojects = /data/work\n", encoding="utf-8")
        self.log = self.project / "server log"
        self.test_dir = root / "stand-ins"
        (self.test_dir / "calls").mkdir(parents=True)
        (self.test_dir / "answers").mkdir()
        # A server has a card line (Request 08, Settled 88): by default its card has nothing on it, and has had nothing.
        (self.test_dir / "answers" / "card.out").write_text(json.dumps(
            {"reservation": None, "running": None, "waiting": [], "reservations_waiting": [], "memory": None,
             "ended": []}), encoding="utf-8")
        monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(self.test_dir))
        monkeypatch.setenv("PATH", f"{STUBS}:/bin")
        monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIDEXAMPLE")
        monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "not-a-real-secret")
        monkeypatch.setenv("TOTP_SEED", RFC_SEED)
        monkeypatch.chdir(self.project)

    def answer(self, verb, number, exit=0, out="", err=""):
        base = self.test_dir / "answers" / f"{verb}.{number}"
        Path(f"{base}.exit").write_text(str(exit), encoding="utf-8")
        if out:
            Path(f"{base}.out").write_text(out, encoding="utf-8")
        if err:
            Path(f"{base}.err").write_text(err, encoding="utf-8")

    def describe(self, *states):
        """AWS's answers to describe-instances, one per call from now: a state, or (state, address)."""
        for old in (self.test_dir / "answers").glob("describe-instances.*"):
            old.unlink()
        (self.test_dir / "calls" / "describe-instances.count").unlink(missing_ok=True)
        for number, given in enumerate(states, 1):
            state, address = given if isinstance(given, tuple) else (given, None)
            self.answer("describe-instances", number, out=json.dumps(
                {"State": state, "PublicIpAddress": address, "LaunchTime": LAUNCHED}) + "\n")

    def aws_fails(self, verb, number, code, words, exit=254):
        self.answer(verb, number, exit=exit, err=f"\naws: [ERROR]: An error occurred ({code}) when calling the "
                                                 f"{verb} operation: {words}\n")

    def dialog(self, out="button returned:Start, gave up:false\n", exit=0, err=""):
        for name, text in (("out", out), ("err", err), ("exit", str(exit))):
            (self.test_dir / "answers" / f"osascript.{name}").write_text(text, encoding="utf-8")

    def keyscan(self, *answers):
        """ssh-keyscan's output, one per call ('' for a server not answering yet)."""
        for number, out in enumerate(answers, 1):
            (self.test_dir / "answers" / f"ssh-keyscan.{number}.out").write_text(out, encoding="utf-8")

    def calls(self, program):
        folder = self.test_dir / "calls"
        count = folder / f"{program}.count"
        total = int(count.read_text()) if count.exists() else 0
        return [(folder / f"{program}.{n}").read_bytes().decode("utf-8").split("\0")[:-1] for n in range(1, total + 1)]

    def aws_verbs(self):
        return [call[1] for call in self.calls("aws")]

    def log_text(self):
        logs = sorted(self.log.glob("aws-server-*.log")) if self.log.exists() else []
        return "".join(path.read_text(encoding="utf-8") for path in logs)


@pytest.fixture
def aws_site(tmp_path, monkeypatch):
    site = AwsSite(tmp_path, monkeypatch)
    yield site
    assert "terminate-instances" not in site.aws_verbs()   # never, in any test


def with_card(site, out=None, exit=0, monkeypatch=None):
    """Give the site's server a card line (the stand-in aws-card, through the stand-in ssh) and card's answer."""
    set_setting(site.settings, "card", f"{shlex.quote(str(STUBS / 'aws-card'))} --dir '/srv/card queue'")
    site.ssh_log = site.root / "ssh calls"
    monkeypatch.setenv("AFTER_TEST_SSH_LOG", str(site.ssh_log))
    if out is not None:
        (site.test_dir / "answers" / "card.out").write_text(out, encoding="utf-8")
    (site.test_dir / "answers" / "card.exit").write_text(str(exit), encoding="utf-8")


# ning-server (PLAN.md "ning-server"): a site like vmiao-server's, with the stand-in nebius (tests/stubs/nebius) in place
# of aws, the same stand-ins for osascript, curl, ssh-keyscan and the card, and nothing else on PATH but /bin.

NING_ADDRESS = "203.0.113.20"
NING_NEW_ADDRESS = "198.51.100.20"
INSTANCE = "computeinstance-e00testning0001"
PROJECT = "project-e00testproject01"
GROUP = "vpcsecuritygroup-e00testssh00001"
DEFAULT_GROUP = "vpcsecuritygroup-e00testdefault01"
ACCOUNT = "serviceaccount-e00testaccount01"
PUBLIC_KEY = "publickey-e00testpublickey1"
PRIVATE_KEY = "-----BEGIN PRIVATE KEY-----\nnot a real key, only for the tests\n-----END PRIVATE KEY-----\n"


def nebius_instance(state, address=NING_ADDRESS, groups=(GROUP,)):
    """An instance as `nebius compute instance get --format json` gives it (PLAN.md "Things checked"): a static public
    address stays on a stopped machine; address None for none at all."""
    status_nic = {"name": "eth0", "ip_address": {"address": "10.80.0.49/32", "allocation_id": "vpcallocation-e00a"},
                  "security_groups": [{"id": group} for group in groups], "subnet_id": "vpcsubnet-e00test"}
    spec_nic = {"name": "eth0", "ip_address": {}, "security_groups": [{"id": group} for group in groups]}
    if address is not None:
        status_nic["public_ip_address"] = {"address": f"{address}/32", "allocation_id": "vpcallocation-e00b",
                                           "static": True}
        spec_nic["public_ip_address"] = {"static": True}
    return json.dumps({
        "metadata": {"id": INSTANCE, "parent_id": PROJECT, "name": "ning-test", "resource_version": "3",
                     "created_at": "2027-01-10T00:00:00.000000Z", "region": "uk-south2"},
        "spec": {"resources": {"platform": "gpu-rtx6000-a", "preset": "1gpu-24vcpu-218gb"},
                 "network_interfaces": [spec_nic], "stopped": state != "RUNNING"},
        "status": {"state": state, "network_interfaces": [status_nic]}}, indent=2) + "\n"


def nebius_rule(rule_id, name, cidrs=("203.0.113.99/32",), ports=(22,), protocol="TCP", access="ALLOW",
                direction="INGRESS", group=GROUP):
    """A rule as `nebius vpc security-rule list --format json` gives it (Squirrel's list of ning-ssh's rules)."""
    spec = {"access": access, "priority": 500, "protocol": protocol, "type": "STATEFUL"}
    if direction == "INGRESS":
        spec["ingress"] = {"source_cidrs": list(cidrs), "destination_ports": list(ports)}
    else:
        spec["egress"] = {}
    return {"metadata": {"id": rule_id, "parent_id": group, "name": name, "resource_version": "5",
                         "created_at": "2026-12-22T19:58:15.168949Z", "region": "uk-south2"},
            "spec": spec,
            "status": {"state": "READY", "effective_priority": 3001, "direction": direction}}


SSH_RULE = nebius_rule("vpcsecurityrule-e00ssh", "yellow-peacock-rule-5")
OUT_RULE = nebius_rule("vpcsecurityrule-e00out", "harlequin-platypus-rule-5", protocol="ANY", direction="EGRESS")


class NingSite:
    """A project folder with a settings file naming server ning on Nebius, and the stand-ins' answers and calls."""

    def __init__(self, root, monkeypatch):
        import tempfile
        self.root = root
        self.project = root / "project folder"
        (self.project / "keys").mkdir(parents=True)
        (self.project / "keys" / "id_example").write_text("not a real key\n", encoding="utf-8")
        self.known_hosts = self.project / "known_hosts"
        self.known_hosts.write_text(f"{NING_ADDRESS} {' '.join(KNOWN_KEY)}\n", encoding="utf-8")
        self.settings = self.project / "servers.conf"
        self.settings.write_text(
            "# the shared settings\n[project]\nlog = server log\nknown_hosts = known_hosts\n\n[server ning]\n"
            f"address = {NING_ADDRESS}\nuser = squirrel\nkey = keys/id_example\nnebius_instance = {INSTANCE}\n"
            f"nebius_project = {PROJECT}\nnebius_secret = ning-example\nhourly_cost = 1.80 USD\n"
            f"card = {shlex.quote(str(STUBS / 'aws-card'))} --dir '/srv/card queue'\nprojects = /data/work\n",
            encoding="utf-8")
        self.log = self.project / "server log"
        self.test_dir = root / "stand-ins"
        (self.test_dir / "calls").mkdir(parents=True)
        (self.test_dir / "answers").mkdir()
        (self.test_dir / "answers" / "card.out").write_text(json.dumps(
            {"reservation": None, "running": None, "waiting": [], "reservations_waiting": [], "memory": None,
             "ended": []}), encoding="utf-8")
        self.answer("profile-create", 1, out='profile "ning-server" configured\n')
        self.temporary = root / "temporary"   # where ning-server's private folder for the key goes, and must leave
        self.temporary.mkdir()
        self.home = root / "home"
        self.home.mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(self.temporary))
        monkeypatch.setenv("TMPDIR", str(self.temporary))
        monkeypatch.setenv("HOME", str(self.home))
        monkeypatch.setenv("AWS_SERVER_TEST_DIR", str(self.test_dir))
        monkeypatch.setenv("PATH", f"{STUBS}:/bin")
        monkeypatch.setenv("NEBIUS_SERVICE_ACCOUNT_ID", ACCOUNT)
        monkeypatch.setenv("NEBIUS_PUBLIC_KEY_ID", PUBLIC_KEY)
        monkeypatch.setenv("NEBIUS_PRIVATE_KEY", PRIVATE_KEY)
        monkeypatch.setenv("TOTP_SEED", RFC_SEED)
        monkeypatch.chdir(self.project)

    def answer(self, command, number, exit=0, out="", err=""):
        """The stand-in nebius's answer to the Kth call of COMMAND (its words joined by '-', as compute-instance-get)."""
        base = self.test_dir / "answers" / f"nebius.{command}.{number}"
        for old in (Path(f"{base}.out"), Path(f"{base}.err")):
            old.unlink(missing_ok=True)
        Path(f"{base}.exit").write_text(str(exit), encoding="utf-8")
        if out:
            Path(f"{base}.out").write_text(out, encoding="utf-8")
        if err:
            Path(f"{base}.err").write_text(err, encoding="utf-8")

    def instance(self, *states):
        """Nebius's answers to `compute instance get`, one per call from now: a state, or (state, address)."""
        for old in (self.test_dir / "answers").glob("nebius.compute-instance-get.*"):
            old.unlink()
        (self.test_dir / "calls" / "nebius.compute-instance-get.count").unlink(missing_ok=True)
        for number, given in enumerate(states, 1):
            state, address = given if isinstance(given, tuple) else (given, NING_ADDRESS)
            self.answer("compute-instance-get", number, out=nebius_instance(state, address))

    def rules(self, *rules, number=1):
        self.answer("vpc-security-rule-list", number, out=json.dumps({"items": list(rules)}, indent=2) + "\n")

    def fails(self, command, number, exit, words):
        """A refusal as the real nebius prints one (Squirrel's InvalidArgument of 22 December 2026, in form)."""
        self.answer(command, number, exit=exit, err=(
            f"Error: rpc error: code = {words}\nrequest = 492a5a6c-0000-0000-0000-000000000000\n"
            "This issue may be linked to API request calls. The following information may be helpful while debugging "
            "the issue:\n  Trace ID: 25f3afc00a3bd909e9561db7bef3a36c\n"))

    def dialog(self, out="button returned:Start, gave up:false\n", exit=0, err=""):
        for name, text in (("out", out), ("err", err), ("exit", str(exit))):
            (self.test_dir / "answers" / f"osascript.{name}").write_text(text, encoding="utf-8")

    def keyscan(self, *answers):
        for number, out in enumerate(answers, 1):
            (self.test_dir / "answers" / f"ssh-keyscan.{number}.out").write_text(out, encoding="utf-8")

    def calls(self, program):
        folder = self.test_dir / "calls"
        count = folder / f"{program}.count"
        total = int(count.read_text()) if count.exists() else 0
        return [(folder / f"{program}.{n}").read_bytes().decode("utf-8").split("\0")[:-1] for n in range(1, total + 1)]

    def commands(self):
        """Each nebius call's command words, joined by '-' as the stand-in names them."""
        named = []
        for call in self.calls("nebius"):
            words = list(call)
            while words and words[0] in ("-c", "-p"):
                words = words[2:]
            named.append("-".join(words[:2] if words[:1] == ["profile"] else words[:3]))
        return named

    def files(self, number):
        """What the config file's folder held at the Nth nebius call (the stand-in's nebius.N.files)."""
        return (self.test_dir / "calls" / f"nebius.{number}.files").read_text(encoding="utf-8")

    def log_text(self):
        logs = sorted(self.log.glob("ning-server-*.log")) if self.log.exists() else []
        return "".join(path.read_text(encoding="utf-8") for path in logs)

    def state_file(self):
        return self.project / "ning-server-state-ning.json"

    def started_at(self, iso="2027-01-15T06:00:00Z"):
        """The state file as ning-server leaves it after a start it made at ISO: where `since` comes from."""
        self.state_file().write_text(json.dumps({"server": "ning", "state": "running", "since": iso}) + "\n",
                                     encoding="utf-8")


@pytest.fixture
def ning_site(tmp_path, monkeypatch):
    site = NingSite(tmp_path, monkeypatch)
    yield site
    assert not any(command.endswith("-delete") and command.startswith("compute-instance")
                   for command in site.commands())          # never deletes the machine, in any test
    assert list(site.temporary.iterdir()) == []              # the key's private folder is always gone afterwards
    assert not (site.home / ".nebius").exists()              # never Squirrel's own CLI settings


# server-card install's tests (Miao tasks 30 and 32): two invented commits, the stand-in git's calls.
FIRST = "1eb23c3a1b2c" + "d" * 28
SECOND = "90934e6a7b8c" + "e" * 28


@pytest.fixture
def install(site, tmp_path, monkeypatch):
    """The site's server gex with a projects folder, server-tools' own install folder PROJECTS/server-tools inside it
    (by the projects convention, Settled 77); an invented tree for the stand-in git to archive."""
    from servertools import servercard
    base = site.server / "work it's" / "server-tools"
    set_setting(site.settings, "projects", str(base.parent))
    tree = tmp_path / "tree"
    (tree / "servertools").mkdir(parents=True)
    (tree / "card").write_text("#!/bin/sh\necho the card\n", encoding="utf-8")
    (tree / "server-job").write_text("#!/bin/sh\necho the job\n", encoding="utf-8")
    (tree / "server-boot").write_text("#!/bin/sh\necho the boot\n", encoding="utf-8")
    (tree / "server-setup").write_text("#!/bin/sh\necho the setup\n", encoding="utf-8")
    (tree / "leak-check").write_text("#!/bin/sh\necho the check\n", encoding="utf-8")
    (tree / "cleanroom").write_text("#!/bin/sh\necho the room\n", encoding="utf-8")
    (tree / "work-backup").write_text("#!/bin/sh\necho the copy\n", encoding="utf-8")
    (tree / "which-drive").write_text("#!/bin/sh\necho the drives\n", encoding="utf-8")
    (tree / "servertools" / "__init__.py").write_text("", encoding="utf-8")
    (tree / "servertools" / "card.py").write_text("VERSION = 1\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_LOG", str(tmp_path / "git calls"))
    monkeypatch.setenv("AFTER_TEST_GIT_TREE", str(tree))
    monkeypatch.setenv("AFTER_TEST_GIT_COMMIT", FIRST)
    monkeypatch.setattr(servercard, "CHECKOUT", tmp_path / "the checkout", raising=False)
    site.card_state()
    return base


@pytest.fixture
def claw(site, install, tmp_path, monkeypatch):
    """Another claw's checkout to install on gex (Miao task 41; model-bench-tools' Request 01): the server has a
    projects folder holding server-tools' own install (as /data/work does on aws), and the stand-in git archives an
    invented tree of the claw's. The checkout sits in an outer folder with notes and a key of its own, which must never
    go; its name has a space, an apostrophe, a $ and a non-ASCII letter. Returns (checkout, projects folder)."""
    projects = install.parent
    tree = tmp_path / "claw tree"
    (tree / "benchtools").mkdir(parents=True)
    (tree / "bench").write_text("#!/bin/sh\necho the bench\n", encoding="utf-8")
    (tree / "benchtools" / "harness.py").write_text("ROUND = 1\n", encoding="utf-8")
    outer = tmp_path / "bench-code"
    checkout = outer / "bench's $checkout é"
    checkout.mkdir(parents=True)
    (outer / "CLAUDE.md").write_text("notes\n", encoding="utf-8")
    (outer / "id_example").write_text("not a real key\n", encoding="utf-8")
    monkeypatch.setenv("AFTER_TEST_GIT_TREE", str(tree))
    return checkout, projects


def git_calls(tmp_path):
    """The stand-in git's calls, each as its list of arguments."""
    log = tmp_path / "git calls"
    if not log.exists():
        return []
    return [call.split("\0")[:-1] for call in log.read_bytes().decode("utf-8").split("\036")[:-1]]


@pytest.fixture
def disk(site):
    """film's own folder on the server, PROJECTS/film, holding jobs and clips with things in them; and a folder that
    is nobody's (server-copy rm's tests, Miao tasks 34a to 39). The settings name PROJECTS for gex."""
    film = site.server / "work it's" / "film"
    jobs, clips, other = film / "jobs", film / "clips", site.server / "other"
    (jobs / "J1" / "out").mkdir(parents=True)
    (jobs / "J1" / "job.json").write_text("{}\n", encoding="utf-8")
    (jobs / "J1" / "out" / "a.png").write_text("pixels\n", encoding="utf-8")
    (jobs / "J2").mkdir()
    (jobs / "J2" / "in.txt").write_text("in\n", encoding="utf-8")
    clips.mkdir()
    (clips / "c1.mp4").write_text("clip\n", encoding="utf-8")
    other.mkdir()
    (other / "keep.txt").write_text("keep\n", encoding="utf-8")
    set_setting(site.settings, "projects", f"{film.parent}/")
    return jobs, clips, other


@pytest.fixture(autouse=True)
def _no_test_starts_the_helper_of_stop_after(monkeypatch):
    """It lives on by itself, that is its purpose: a test that wants the real one takes it from the module before this."""
    from servertools import cardstopafter
    monkeypatch.setattr(cardstopafter, "start_helper", lambda *_args: os.getpid())


@pytest.fixture(autouse=True)
def _cleanroom_tests_stay_the_test_user(request, monkeypatch):
    """The cleanroom tests pretend to be root with folders of the test user's: what cleanroom asks of card is done here, in the test's own process, not by one of the account's (test_cleanroom_card_apart.py has the real one)."""
    name = request.module.__name__
    if name.startswith("test_cleanroom") and name != "test_cleanroom_card_apart":
        from servertools import cardapart, cardasked, cardowner, cleanroomsteps
        monkeypatch.setattr(cardapart, "converse", lambda queue, words, within, hear: cardasked.work([str(queue.folder), *words], hear, cardowner.started_as_the_account))
        monkeypatch.setattr(cardasked, "sleep", lambda _seconds: None, raising=False)           # between two looks at card's lock
        monkeypatch.setattr(cleanroomsteps, "sleep", lambda _seconds: None, raising=False)      # the moment that a program is given to end
        monkeypatch.setattr(cleanroomsteps, "syncfs", _syncfs_of_the_stand_in, raising=False)


def _syncfs_of_the_stand_in(place):
    """The kernel's syncfs as the stand-in has it, so that it stands in its place among the calls; one that fails is a drive that did not take all."""
    if subprocess.run(["syncfs", str(place)], capture_output=True, check=False).returncode:
        raise OSError(errno.EIO, os.strerror(errno.EIO))


@pytest.fixture(autouse=True)
def _card_is_root_in_the_tests(monkeypatch):
    """The tests start services as a test user; card, which refuses some things to a user who is not root (a SANDBOX= or a SCOPE=yes service), is asked as root unless a test says otherwise."""
    from servertools import cardload
    monkeypatch.setattr(cardload, "running_user", lambda: (0, "root"), raising=False)


@pytest.fixture(scope="session")
def _no_groups(tmp_path_factory):
    root = tmp_path_factory.mktemp("cgroup")
    (root / "system.slice").mkdir()
    return root


@pytest.fixture(autouse=True)
def _no_run_of_server_job_goes(monkeypatch, _no_groups):
    """A Mac has no control groups, and a stop does not come where it cannot be told whether a run of server-job goes: a server on which none goes, unless a test says otherwise."""
    from servertools import serverjobruns
    monkeypatch.setattr(serverjobruns, "CGROUPS", str(_no_groups))


@pytest.fixture(autouse=True)
def _this_machines_disk_is_plain(monkeypatch):
    """A Mac has no /proc/mounts either, and a verb that changes the system disk is refused where that cannot be read: a machine without the read-only layer, unless a test says otherwise."""
    from servertools import serverplace
    monkeypatch.setattr(serverplace, "ROOT", STUBS / "plain")
