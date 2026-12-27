"""card's loading around a job: the services a job neither uses nor keeps stopped (and, next, those it uses
started), with card's record of what is loaded."""
import os
import pwd
import re
import signal
import subprocess

from servertools import cardroom, cardstate, sandboxset, typed
from servertools.cardbase import CardError, format_duration, run_setting, say, stop_signal
from servertools.cardservices import (
    find_service_file,
    get_services_list,
    not_offered_why,
    read_service_file,
)
from servertools.cardwindow import gives_way_to

HEALTH_LIMIT = 10
STOP_LIMIT = 120


def is_mounted(mount):
    """True if mount is a mount point."""
    return os.path.ismount(mount)


def running_user():
    """Return the uid and login name of the user running card."""
    uid = os.geteuid()
    try:
        name = pwd.getpwuid(uid).pw_name
    except KeyError:
        name = str(uid)
    return uid, name


def user_runtime_dir(uid):
    """Return the runtime directory for the given uid."""
    return f"/run/user/{uid}"


START_LIMIT = 120


def _service_env():
    """The environment for a service command: SHELL=/bin/sh when the current one is missing, empty, or a login shell that does not sign in."""
    env = dict(os.environ)
    shell = env.get("SHELL", "")
    if not shell or shell.endswith(("/nologin", "/false")):
        env["SHELL"] = "/bin/sh"
    return env


def _run_limited(cmd, limit):
    """Run cmd with limit; return exit code. Kills process group on timeout."""
    proc = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, env=_service_env())
    try:
        return proc.wait(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        raise subprocess.TimeoutExpired(cmd, limit)


def stop_unused(folder, job, clock):
    """Stop every loaded service the job neither uses nor keeps. Returns names stopped, in order."""
    if not folder.conf.get("SERVICES"):
        return []

    usable, unusable, err = get_services_list(folder)
    if err:
        why = err.message.replace("card: ", "", 1)
        say(f"job {job['id']}: {why}, so nothing was stopped.")
        return []

    state = folder.load()
    loaded_record = state.get("loaded", {})
    used_names = set(job.get("uses", [])) | set(job.get("keeps", []))
    stopped_names = []

    for service in sorted(usable, key=lambda s: s["name"]):
        name = service["name"]
        if name in used_names:
            continue
        if is_loaded(name, loaded_record, service):
            run_stop(folder, job, service, name, clock)
            stopped_names.append(name)

    stopped_names.extend(_stop_unusable_sandboxed(folder, job, unusable, loaded_record, used_names, clock))
    return sorted(stopped_names)


def _stop_unusable_sandboxed(folder, job, unusable, loaded_record, used_names, clock):
    """Stop sandboxed services that are unusable but on record and not used/kept."""
    names = []
    for item in unusable:
        name = item["name"]
        if name in used_names or name not in loaded_record:
            continue
        if not item.get("why", "").startswith("sandbox set "):
            continue
        try:
            service = read_service_file(find_service_file(folder, name))
        except CardError:
            continue
        run_stop(folder, job, service, name, clock)
        names.append(name)
    return names


def ask_health(service):
    """Ask HEALTH once; True if it answers within HEALTH_LIMIT."""
    _, code = _ask_health_code(service)
    return code == 0


def _ask_health_code(service):
    """Ask HEALTH once; return (True, exit_code) or (False, None)."""
    cmd = service["health"]
    try:
        rc = _run_limited(cmd, HEALTH_LIMIT)
        return True, rc
    except (subprocess.TimeoutExpired, OSError):
        return False, None


def is_loaded(name, record, service):
    """True if the service is on the record or its HEALTH answers within limit."""
    if name in record:
        return True
    return ask_health(service)


WAY_ON = "Then: end what is left of it by hand (its STOP must end with 0 where nothing runs, or its HEALTH with 3), or restart the machine."


def run_stop(folder, job, service, name, clock, why="not used by this job"):
    """Run STOP for service; raise CardError if it fails; update state if it succeeds."""
    say(f"job {job['id']}: stopping {name} ({why}).")
    if "sandbox" in service:
        _stop_unit(name)
    cmd = service["stop"]
    try:
        rc = _run_limited(cmd, STOP_LIMIT)
    except subprocess.TimeoutExpired:
        limit_str = format_duration(STOP_LIMIT)
        msg = f"card: job {job['id']}: {name}'s STOP did not end within {limit_str}: the card may not be empty, so the job is not run. {WAY_ON}"
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)
    except OSError as exc:
        msg = f"card: job {job['id']}: {name}'s STOP could not be started ({exc.strerror}): the card may not be empty, so the job is not run. {WAY_ON}"
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    if rc != 0:
        msg = f"card: job {job['id']}: {name}'s STOP failed (exit {rc}): the card may not be empty, so the job is not run. {WAY_ON}"
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    with folder.changing(clock.now()) as state:
        state.setdefault("loaded", {}).pop(name, None)


def stop_service(service):
    """Run a service's STOP, with no job; a CardError if it does not stop."""
    name = service["name"]
    if "sandbox" in service:
        _stop_unit(name)

    try:
        code = _run_limited(service["stop"], STOP_LIMIT)
    except subprocess.TimeoutExpired:
        raise CardError(f"card: {name}'s STOP did not end within {format_duration(STOP_LIMIT)}", 130) from None
    except OSError as error:
        raise CardError(f"card: {name}'s STOP could not be started ({error.strerror})", 130) from None
    if code != 0:
        raise CardError(f"card: {name}'s STOP failed (exit {code})", 130)


def keep_on_record(folder, name, clock, answers=False):
    """Ensure the service is on the loaded record, adding it if missing. answers: it does so now, whatever it did when it was last asked."""
    now = clock.now()
    with folder.changing(now) as state:
        loaded = state.setdefault("loaded", {})
        if answers:
            loaded.get(name, {}).pop("silent", None)
        if name not in loaded:
            loaded[name] = {"since": now, "job": None, **cardstate.this_boot()}


def start_used(folder, job, clock):
    """Start services used by the job that are not up. Returns names started, in the order the job gives them. One that is on the record and does not answer may hold the card still: its STOP comes first."""
    uses = job.get("uses", [])
    if not uses or not folder.conf.get("SERVICES"):
        return []

    started = []
    for name in uses:
        service = used_service(folder, job, name)
        if ask_health(service):
            keep_on_record(folder, name, clock, answers=True)
            continue

        if _hangs(folder, job, name):
            clock.sleep(2)
            if ask_health(service):
                keep_on_record(folder, name, clock, answers=True)
                continue
            run_stop(folder, job, service, name, clock, "it is on card's record and does not answer")
        _start_one_service(folder, job, service, name, clock)
        started.append(name)

    return started


def _hangs(folder, job, name):
    """Whether a service that did not answer is one that card has loaded. Not while another job runs: that one may share it, and it be too busy to answer."""
    state = folder.load()
    return name in state.get("loaded", {}) and not any(other["id"] != job["id"] and other.get("state") == "running" for other in state.get("jobs", []))


def used_service(folder, job, name):
    """The service that the job uses, from its file as it is now; a CardError (130) when it cannot be used."""
    usable, unusable, err = get_services_list(folder)
    if err:
        why = err.message.replace("card: ", "", 1)
        raise CardError(f"card: job {job['id']}: {why}: the job is not run.", 130)
    service = next((service for service in usable if service["name"] == name), None)
    if service is None:
        _refuse_unusable(job, name, {item["name"]: item for item in unusable})
    _refuse_not_offered(job, name, service)
    return service


def _refuse_not_offered(job, name, service):
    """Raise a CardError refusing a service whose ONLY_WHERE path has gone since the job was queued."""
    why = not_offered_why(service)
    if why:
        raise CardError(f"card: job {job['id']}: service {name} is not offered on this machine: {why}: the job is not run.", 130)


def _refuse_unusable(job, name, unusable_map):
    """Raise a CardError refusing to use an unusable service."""
    reason = unusable_map.get(name, {}).get("why", "it is not there")
    if reason.startswith("sandbox set "):
        raise CardError(f"card: job {job['id']}: {reason}: the job is not run.", 130)
    raise CardError(f"card: job {job['id']}: service {name} cannot be used: {reason}: the job is not run.", 130)


NEEDS_SIZE = re.compile(r"^(\d+)([GM])$")


def _parse_needs(job_id, name, needs_str):
    """Parse NEEDS string to MiB; say if invalid; return None if invalid."""
    match = NEEDS_SIZE.fullmatch(needs_str)
    if not match:
        say(f"job {job_id}: {name}'s NEEDS '{needs_str}' is not a size such as 86G, so the card's memory was not checked.")
        return None
    val = int(match.group(1))
    unit = match.group(2)
    return val * (1024 if unit == 'G' else 1)


def _wait_for_room(job_id, name, needs_str, needs_mib, mem_cmd, clock):
    """Wait up to 30s for room; return free MiB at end. Raises CardError if no room."""
    deadline = clock.steady() + 30
    while True:
        used, total = _read_memory(mem_cmd)
        if used is None:
            # Should have been caught before calling this, but handle defensively
            break
        free = total - used
        if free >= needs_mib:
            return free
        if clock.steady() >= deadline:
            break
        clock.sleep(2)

    used, total = _read_memory(mem_cmd)
    if used is None:
        free = 0  # Fallback, though unlikely here
    else:
        free = total - used

    free_gib = free / 1024
    msg = f"card: job {job_id}: {name} needs {needs_str} and the card has {free_gib:.1f}G free: the job is not run."
    raise CardError(msg, 130)


def _check_memory(folder, job, service, name, clock):
    """Check NEEDS against card memory; raise CardError if not enough."""
    needs_str = service.get("needs")
    mem_cmd = folder.conf.get("MEMORY")
    if not needs_str or not mem_cmd:
        return
    needs_mib = _parse_needs(job["id"], name, needs_str)
    if needs_mib is None:
        return
    used, total = _read_memory(mem_cmd)
    if used is None:
        say(f"job {job['id']}: the card's memory could not be read from MEMORY, so {name}'s NEEDS was not checked.")
        return
    if needs_mib > total:
        whole_gib = total / 1024
        msg = f"card: job {job['id']}: {name} needs {needs_str}, more than the card's whole {whole_gib:.1f}G: the job is not run."
        raise CardError(msg, 130)
    _check_needs_sum(folder, job, name, needs_str, total)
    free = total - used
    if free < needs_mib:
        _wait_for_room(job["id"], name, needs_str, needs_mib, mem_cmd, clock)


def _check_needs_sum(folder, job, name, needs_str, total):
    """Refuse the job if the NEEDS of the services that answer now, with this one's, pass the card's whole memory.
    A service on card's record that does not answer is not counted (Request 05: it may have died unseen)."""
    usable, _, _ = get_services_list(folder)
    loaded = [(other["name"], other.get("needs")) for other in sorted(usable, key=lambda s: s["name"])
              if other["name"] != name and ask_health(other)]
    message = cardroom.over_card(job["id"], name, needs_str, loaded, total)
    if message:
        raise CardError(message, 130)

def _read_memory(cmd):
    """Run MEMORY command; return (used_mib, total_mib) or (None, None)."""
    try:
        rc, lines = run_setting(cmd, "MEMORY")
    except CardError:
        return None, None
    if rc != 0 or not lines:
        return None, None
    line = lines[0].strip()
    match = re.fullmatch(r"(\d+) MiB, (\d+) MiB", line)
    if not match:
        return None, None
    return int(match.group(1)), int(match.group(2))


def _ensure_linger(job_id):
    uid = str(os.getuid())
    try:
        proc = subprocess.run(
            ["loginctl", "show-user", uid, "--property=Linger", "--value"],
            capture_output=True, text=True, timeout=10, check=False
        )
        if proc.returncode == 0 and proc.stdout.strip() == "yes":
            return
    except (subprocess.TimeoutExpired, OSError):
        return

    try:
        proc = subprocess.run(
            ["loginctl", "enable-linger", uid],
            capture_output=True, text=True, timeout=10, check=False
        )
        if proc.returncode == 0:
            msg = (f"job {job_id}: linger was off for {uid}: turned it on, so a service's tmux panes outlive the ssh sessions "
                   f"(loginctl disable-linger {uid} undoes it).")
            say(msg)
        else:
            stderr_lines = [line for line in proc.stderr.splitlines() if line.strip()]
            last_err = stderr_lines[-1] if stderr_lines else "it said nothing"
            msg = (f"job {job_id}: could not turn linger on for {uid} ({last_err}): a service started with tmux may end "
                   f"with the last ssh session")
            say(msg)
    except (subprocess.TimeoutExpired, OSError):
        pass


def _start_one_service(folder, job, service, name, clock):
    """Start one service and wait for it to answer. Raises CardError on failure."""
    if "sandbox" in service:
        _check_sandbox_start(job, service, name)

    if "sandbox" not in service and folder.conf.get("SCOPE"):
        _check_scope_start(job, name, folder.conf.get("SCOPE"))

    _check_memory(folder, job, service, name, clock)

    now = clock.now()
    with folder.changing(now) as state:
        loaded = state.setdefault("loaded", {})
        loaded[name] = {"since": now, "job": job["id"], **cardstate.this_boot()}
        _mark_starting(state, job["id"], name)
    try:
        _start_and_wait(folder, job, service, name, clock)
    finally:
        with folder.changing(clock.now()) as state:
            _mark_starting(state, job["id"], None)


def _mark_starting(state, number, name):
    """Write in the job's own entry the service it is starting now, or take the mark away (name None). While the mark is
    there the service is on the loaded record but does not answer yet, and the check made when another job is queued
    (cardgone.forget_silent_services) leaves it alone."""
    for other in state.get("jobs", []):
        if other["id"] == number:
            if name is None:
                other.pop("starting", None)
            else:
                other["starting"] = name


def _start_and_wait(folder, job, service, name, clock):
    """Run the service's START and wait for it to answer. Raises CardError on failure."""
    if folder.conf.get("SCOPE") is True and "sandbox" not in service:
        _ensure_linger(job["id"])

    say(f"job {job['id']}: starting {name}.")
    start_time = clock.steady()

    cmd = _build_start_cmd(service, folder)

    why = _run_start(cmd, name)
    if why:
        _handle_start_failure(folder, job, service, name, clock, why)

    _wait_for_health(folder, job, service, name, clock, start_time)


def _check_sandbox_start(job, service, name):
    """Check sandbox set validity and memory disk mount before starting."""
    uid, uname = running_user()
    if uid != 0:
        msg = (f"card: job {job['id']}: {name} is sandboxed by {service['sandbox']}, and card runs as {uname}, not root: "
               f"systemd lets only root start such a unit. Start the service with server-boot "
               f"({typed.line('server-boot', '--here', 'add', '--who', 'WHO', '--name', 'NAME', '--user', uname, '--sandbox', service['sandbox'], '--', 'PROGRAM')}), "
               "not with card: the job is not run.")
        raise CardError(msg, 130)

    try:
        sset = sandboxset.read_set(service["sandbox"])
    except sandboxset.SandboxSetError as e:
        msg = f"card: job {job['id']}: {e.message}: the job is not run."
        raise CardError(msg, 130) from None

    if not is_mounted(sset.memory):
        msg = (f"card: job {job['id']}: {name} is sandboxed by {service['sandbox']}, and {sset.memory} is not mounted "
               f"({typed.line('server-boot', '--here', 'mount', 'add', '--path', sset.memory, '--size', 'SIZE', '--mode', 'MODE', '--owner', 'OWNER')} makes it): "
               "the job is not run.")
        raise CardError(msg, 130)


def _check_scope_start(job, name, scope):
    """Refuse a scope start if card is not root (for SCOPE=yes) or if user manager is missing (for SCOPE=user)."""
    if scope == "user":
        uid, uname = running_user()
        runtime_path = user_runtime_dir(uid)
        if not os.path.isdir(runtime_path):
            msg = (f"card: job {job['id']}: SCOPE=user in card.conf cannot start {name}: {uname}'s user manager is not running "
                   f"({runtime_path} is missing): turn linger on for {uname} as root (sudo loginctl enable-linger {uname}), "
                   f"or take SCOPE out of card.conf: the job is not run.")
            raise CardError(msg, 130)
        return

    uid, uname = running_user()
    if uid != 0:
        msg = (f"card: job {job['id']}: SCOPE=yes in card.conf cannot start {name}: card runs as {uname}, not root, and systemd lets only "
               "root start a scope: take SCOPE out of card.conf: the job is not run.")
        raise CardError(msg, 130)


def _build_start_cmd(service, folder):
    """Build the command list to start the service."""
    if "sandbox" in service:
        sset = sandboxset.read_set(service["sandbox"])
        props = sandboxset.properties(sset)
        unit = f"--unit=card-svc-{service['name']}"
        cmd = ["systemd-run", "--quiet", "--collect", unit, "-p", "Type=oneshot", "-p", "RemainAfterExit=yes"]
        for prop in props:
            cmd.extend(["-p", prop])
        cmd.append("--")
        cmd.extend(service["start"])
        return cmd

    scope = folder.conf.get("SCOPE")
    if scope == "user":
        uid = running_user()[0]
        xdg = f"XDG_RUNTIME_DIR={user_runtime_dir(uid)}"
        return ["env", xdg, "systemd-run", "--user", "--scope", "--quiet", "--collect", f"--unit=card-service-{service['name']}", "--"] + service["start"]

    if scope:
        return ["systemd-run", "--scope", "--quiet", "--collect", f"--unit=card-service-{service['name']}", "--"] + service["start"]

    return service["start"]


def _run_start(cmd, name):
    """Run START cmd; return why it failed, or None."""
    try:
        rc = _run_limited(cmd, START_LIMIT)
    except subprocess.TimeoutExpired:
        return f"{name}'s START did not end within {format_duration(START_LIMIT)}"
    except OSError as exc:
        return f"{name}'s START could not be started ({exc.strerror})"

    if rc != 0:
        return f"{name}'s START failed (exit {rc})"
    return None


def _record_start_measure(folder, name, elapsed, clock):
    """Keep the time it took for the service to answer in the state under 'starts'."""
    with folder.changing(clock.now()) as state:
        state.setdefault("starts", {})[name] = elapsed


def _wait_for_health(folder, job, service, name, clock, start_time):
    """Wait for HEALTH to answer; raise CardError if it does not."""
    wait_limit = service.get("wait", 600)
    while True:
        elapsed = clock.steady() - start_time
        sig = stop_signal()
        if sig:
            why = f"stopped by {sig} while waiting for {name} to answer"
            _handle_start_failure(folder, job, service, name, clock, why)

        state = folder.load()
        jobs = state.get("jobs", [])
        marked_stop = any(j["id"] == job["id"] and j.get("stop") for j in jobs)
        if marked_stop:
            why = f"stopped by card stop while waiting for {name} to answer"
            _handle_start_failure(folder, job, service, name, clock, why)
        _give_way_if_due(folder, job, service, name, clock, state)

        ok, code = _ask_health_code(service)
        if ok and code == 0:
            say(f"job {job['id']}: {name} answers, after {format_duration(elapsed)}.")
            _record_start_measure(folder, name, elapsed, clock)
            return
        if ok and code == 3:
            _handle_start_failure(folder, job, service, name, clock, f"{name}'s HEALTH says it is down")
        if elapsed >= wait_limit:
            _handle_start_failure(folder, job, service, name, clock, f"{name} did not answer within {format_duration(wait_limit)}")
        clock.sleep(2)


class GaveWay(Exception):
    """A long job gave way to a short one while its service started (Settled 97): `to` is the short job's number. Not
    a CardError, so that empty_card does not end the job: run_queued puts it back."""

    def __init__(self, to):
        super().__init__(to)
        self.to = to


def _give_way_if_due(folder, job, service, name, clock, state):
    """While a service starts, give way as watch does once the command runs: on a short job's turn, stop the service
    being started and raise GaveWay."""
    mine = next((other for other in state.get("jobs", []) if other["id"] == job["id"]), job)
    to = gives_way_to(state, folder.conf, mine, clock.now())
    if to is not None:
        _stop_service(folder, service, name, clock)
        raise GaveWay(to)


def _stop_service(folder, service, name, clock):
    """Run the service's STOP, and take it off card's record of what is loaded if STOP succeeds."""
    if "sandbox" in service:
        _stop_unit(name)

    try:
        rc = _run_limited(service["stop"], STOP_LIMIT)
        why = f"failed (exit {rc})" if rc else None
    except subprocess.TimeoutExpired:
        why = f"did not end within {format_duration(STOP_LIMIT)}"
    except OSError as error:
        why = f"could not be started ({error.strerror})"
    if why:
        say(f"{name}'s STOP {why}: it may still hold the card, so it stays on card's record.")
        return
    with folder.changing(clock.now()) as state:
        state.setdefault("loaded", {}).pop(name, None)


def _stop_unit(name):
    """Stop the transient systemd unit for a sandboxed service."""
    try:
        _run_limited(["systemctl", "stop", f"card-svc-{name}"], STOP_LIMIT)
    except (subprocess.TimeoutExpired, OSError):
        pass


def _handle_start_failure(folder, job, service, name, clock, why):
    """Stop a failed service and raise CardError."""
    _stop_service(folder, service, name, clock)

    raise CardError(f"card: job {job['id']}: {why}: the job is not run.", 130)
