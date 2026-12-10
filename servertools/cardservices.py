"""card's services: service files read and checked, `card services`, and the services a job names."""
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from servertools.cardbase import CardError, format_duration, format_name_list, say, unquote

SERVICE_KEYS = ("START", "STOP", "HEALTH", "MAINTAINER", "NEEDS")


def service_error(name, message):
    """A CardError with exit code 129 and the standard prefix for service errors."""
    return CardError(f"card: service {name}: {message}", 129)


def parse_service(text, name):
    """Parse the text of a service file NAME.conf into its parts. Raises CardError (code 129) on problems."""
    data = {"name": name, "start": None, "stop": None, "health": None, "maintainer": None, "needs": None}
    keys_seen = set()

    for number, line in enumerate(text.splitlines(), 1):
        line_stripped = line.strip()
        if not line_stripped or line_stripped.startswith("#"):
            continue
        key, raw_value = parse_service_line(line_stripped, number, name)
        value = unquote(raw_value)
        if not value:
            raise service_error(name, f"{name}.conf: {key} is empty")
        keys_seen.add(key)
        if key in ("START", "STOP", "HEALTH"):
            data[key.lower()] = split_service_command(value, number, key, name)
        elif key == "MAINTAINER":
            data["maintainer"] = value
        elif key == "NEEDS":
            data["needs"] = value

    for required in ("START", "STOP", "HEALTH", "MAINTAINER"):
        if required not in keys_seen:
            raise service_error(name, f"{name}.conf has no {required}: a service file needs START, STOP, HEALTH and MAINTAINER")

    return data


def split_service_command(value, number, key, name):
    """Split a command string from a service file into words; raises CardError if it fails."""
    try:
        return shlex.split(value)
    except ValueError as error:
        raise service_error(
            name,
            f'{name}.conf line {number}: {key}: "{value}" cannot be split into words: {error}'
        ) from None


def parse_service_line(line, number, name):
    """Split one non-blank line of a service file into KEY and raw VALUE; raises CardError if bad."""
    if "=" not in line:
        raise service_error(name, f"{name}.conf line {number}: not KEY=value: '{line}'")
    key, _, raw_value = line.partition("=")
    key = key.strip()
    raw_value = raw_value.strip()
    if key not in SERVICE_KEYS:
        raise service_error(
            name,
            f"{name}.conf line {number}: unknown setting '{key}': a service file has START, STOP, HEALTH, MAINTAINER and NEEDS"
        )
    return key, raw_value


def check_service_folder(folder_path):
    """Check that the services folder exists and is safe. Returns path or raises CardError."""
    if not folder_path.exists():
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    st = os.lstat(folder_path)
    if not stat.S_ISDIR(st.st_mode):
        raise CardError(f"card: the SERVICES folder {folder_path} does not exist", 120)

    uid = os.getuid()
    if st.st_uid != uid:
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        raise CardError(f"card: the SERVICES folder {folder_path} can be written by others than card's user: no service in it is used", 129)

    return folder_path


def check_service_file(file_path):
    """Check that the service file is safe. Returns True if usable, False if unusable (logging reason)."""
    name = file_path.stem

    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        return False, f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"

    try:
        st = os.lstat(file_path)
    except OSError:
        return False, f"{file_path.name} cannot be read"

    if not stat.S_ISREG(st.st_mode):
        return False, f"{file_path.name} is a link, not a plain file"

    uid = os.getuid()
    if st.st_uid != uid:
        return False, f"{file_path.name} can be written by others than card's user"

    mode = st.st_mode
    if mode & (stat.S_IWGRP | stat.S_IWOTH):
        return False, f"{file_path.name} can be written by others than card's user"

    return True, None


def format_command(command):
    """Format a command list as a string suitable for display."""
    return " ".join(shlex.quote(part) for part in command)


def get_services_list(folder):
    """Get the list of usable services and unusable files from the configured folder."""
    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        return [], [], None

    services_dir = resolve_services_folder(services_dir_str, folder.path)

    try:
        check_service_folder(services_dir)
    except CardError as e:
        return [], [], e

    usable = []
    unusable = []

    for entry in sorted(services_dir.iterdir()):
        if entry.suffix != ".conf":
            continue
        process_service_entry(entry, usable, unusable)

    return usable, unusable, None


def resolve_services_folder(services_dir_str, base_path):
    """Resolve the SERVICES path relative to card's folder if needed."""
    services_dir = Path(services_dir_str)
    if not services_dir.is_absolute():
        services_dir = base_path / services_dir_str
    return services_dir


def process_service_entry(entry, usable, unusable):
    """Check safety and parse one service file entry; add to usable or unusable lists."""
    ok, why = check_service_file(entry)
    if not ok:
        unusable.append({"name": entry.stem, "why": why})
        return

    try:
        content = entry.read_text(encoding="utf-8")
        service_data = parse_service(content, entry.stem)
        usable.append(service_data)
    except CardError as e:
        msg = e.message.replace(f"card: service {entry.stem}: ", "", 1)
        unusable.append({"name": entry.stem, "why": msg})


def command_services(folder, args, clock):
    """card services: list services or check one."""
    if args.check:
        return do_check_service(folder, args.check)

    usable, unusable, err = get_services_list(folder)

    if err:
        print(err.message, file=sys.stderr)
        return err.code

    if not folder.conf.get("SERVICES"):
        print("No services: card.conf names no SERVICES folder.")
        return 0

    if args.json:
        print(json.dumps({"services": usable, "unusable": unusable}))
        return 129 if unusable else 0

    for service in usable:
        maintainer_part = f" ({service['maintainer']})"
        needs_part = f", needs {service['needs']}" if service['needs'] else ""
        print(f"{service['name']}{maintainer_part}{needs_part}")
        print(f"  start: {format_command(service['start'])}")
        print(f"  stop: {format_command(service['stop'])}")
        print(f"  health: {format_command(service['health'])}")
    for bad in unusable:
        print(f"{bad['name']}: cannot be used: {bad['why']}")

    return 129 if unusable else 0


def do_check_service(folder, name):
    """Check a specific service."""
    file_path = find_service_file(folder, name)
    ok, why = check_service_file(file_path)
    if not ok:
        raise service_error(name, why)

    content = file_path.read_text(encoding="utf-8")
    service_data = parse_service(content, name)

    programs = []
    for key in ("start", "stop", "health"):
        cmd = service_data[key]
        program = cmd[0]
        programs.append(program)
        check_program_exists(name, key.upper(), program)

    progs_str = ", ".join(programs)
    print(f"card: service {name}: the file is right, and its programs are there ({progs_str}).")
    return 0


def find_service_file(folder, name):
    """Find the path to a service file, checking name validity and folder safety. Raises CardError if not found."""
    if not re.match(r'^[a-zA-Z0-9][a-zA-Z0-9._-]*$', name):
        raise service_error(
            name,
            f"'{name}' is not a service name: letters, digits, '.', '_' and '-', starting with a letter or digit"
        )

    services_dir_str = folder.conf.get("SERVICES")
    if not services_dir_str:
        raise CardError(f"card: there is no service '{name}': card.conf names no SERVICES folder", 121)

    services_dir = resolve_services_folder(services_dir_str, folder.path)
    check_service_folder(services_dir)

    file_path = services_dir / f"{name}.conf"
    if not file_path.exists():
        all_names = [p.stem for p in services_dir.glob("*.conf") if check_service_file(p)[0]]
        all_names.sort()
        if not all_names:
            raise CardError(f"card: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)

        list_str = format_name_list(all_names)
        raise CardError(f"card: there is no service '{name}': the services are {list_str}", 121)

    return file_path


def check_program_exists(name, key, program):
    """Check if a program exists; raise CardError if not."""
    if "/" in program:
        if not os.path.isfile(program) or not os.access(program, os.X_OK):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)
    else:
        if not shutil.which(program):
            raise CardError(f"card: service {name}: {key}'s program {program} is not there", 129)


def check_services(folder, uses, keeps):
    """Check that the named services are usable; raise CardError on the first problem."""
    if not uses and not keeps:
        return
    overlap = set(uses) & set(keeps)
    if overlap:
        name = next(n for n in uses if n in overlap)
        raise CardError(f"card: {name} is named by both --uses and --keeps: a job uses a service or keeps it, not both", 2)
    if not folder.conf.get("SERVICES"):
        raise CardError(f"card: --uses {uses[0]}: card.conf names no SERVICES folder" if uses else
                        f"card: --keeps {keeps[0]}: card.conf names no SERVICES folder", 121)
    usable, unusable, err = get_services_list(folder)
    if err:
        raise err
    usable_names = {service["name"] for service in usable}
    services_dir_str = folder.conf.get("SERVICES")
    services_dir = resolve_services_folder(services_dir_str, folder.path)
    for kind, names in (("uses", uses), ("keeps", keeps)):
        for name in names:
            if name in usable_names:
                continue
            bad = next((item for item in unusable if item["name"] == name), None)
            if bad:
                raise CardError(f"card: --{kind} {name}: service {name} cannot be used: {bad['why']}", 121)
            all_names = sorted(usable_names)
            if not all_names:
                raise CardError(f"card: --{kind} {name}: there is no service '{name}': the SERVICES folder {services_dir} holds none", 121)
            list_str = format_name_list(all_names)
            raise CardError(f"card: --{kind} {name}: there is no service '{name}': the services are {list_str}", 121)


def services_part(job):
    """The '; uses ... ; keeps ...' part of a job line, or '' if neither."""
    parts = []
    uses = job.get("uses", [])
    keeps = job.get("keeps", [])
    if uses:
        parts.append(f"uses {format_name_list(uses)}")
    if keeps:
        parts.append(f"keeps {format_name_list(keeps)}")
    return "; ".join(parts)


HEALTH_LIMIT = 10
STOP_LIMIT = 120


def stop_unused(folder, job, clock):
    """Stop every loaded service the job neither uses nor keeps. Returns names stopped, in order."""
    if not folder.conf.get("SERVICES"):
        return []

    usable, _, err = get_services_list(folder)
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

    return stopped_names


def is_loaded(name, record, service):
    """True if the service is on the record or its HEALTH answers within limit."""
    if name in record:
        return True
    cmd = service["health"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=HEALTH_LIMIT, check=False)
        return res.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def run_stop(folder, job, service, name, clock):
    """Run STOP for service; raise CardError if it fails; update state if it succeeds."""
    say(f"job {job['id']}: stopping {name} (not used by this job).")
    cmd = service["stop"]
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, timeout=STOP_LIMIT, check=False)
    except subprocess.TimeoutExpired:
        limit_str = format_duration(STOP_LIMIT)
        msg = f"card: job {job['id']}: {name}'s STOP did not end within {limit_str}: the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)
    except OSError as exc:
        msg = f"card: job {job['id']}: {name}'s STOP could not be started ({exc.strerror}): the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    if res.returncode != 0:
        msg = f"card: job {job['id']}: {name}'s STOP failed (exit {res.returncode}): the card may not be empty, so the job is not run."
        keep_on_record(folder, name, clock)
        raise CardError(msg, 130)

    with folder.changing(clock.now()) as state:
        state.setdefault("loaded", {}).pop(name, None)


def keep_on_record(folder, name, clock):
    """Ensure the service is on the loaded record, adding it if missing."""
    now = clock.now()
    with folder.changing(now) as state:
        loaded = state.setdefault("loaded", {})
        if name not in loaded:
            loaded[name] = {"since": now, "job": None}
