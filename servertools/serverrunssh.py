"""server-run's one run of ssh: started, its output passed through and logged as it comes, stopped at a signal or its time limit."""
import contextlib
import os
import re
import selectors
import signal
import subprocess
import threading
import time

from servertools.serverrunbase import (
    EXIT_BY_SIGNAL,
    EXIT_LOG,
    EXIT_NO_SSH,
    EXIT_SSH_BROKEN,
    EXIT_TIMEOUT,
    SCRIPT_COMMAND,
    SSH_NAME,
    Refusal,
    Stopped,
    TimeoutReached,
    explain,
    refuse,
    report_failure,
    seconds_taken,
    write_our_own,
)
from servertools.serverrunlog import LineReader, logged_lines, mark_unfinished_runs, new_entry_id

SSH_HOST_KEY_LINE = re.compile(r"^Host key verification failed\.\r?$", re.MULTILINE)
SSH_CANNOT_REACH_LINE = re.compile(
    r"^ssh: (connect to host \S+ port \d+: "
    r"(Operation timed out|Connection timed out|Connection refused|No route to host)"
    r"|Could not resolve hostname )", re.MULTILINE)
SSH_REASON_ROOM = 16384   # bytes of stderr kept to find ssh's reason: ssh says it before any output of the command
HOST_KEY_REASON = "host key does not match"
CANNOT_REACH_REASON = "cannot reach the server"

# Commands for another tool that shares this settings file: read, and nothing is done with them.
STOPPING_SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)

LOG_BLOCK = 2000
READ_SIZE = 65536
SELECT_TIMEOUT = 0.05
POLL_INTERVAL = 0.02


def describe(server):
    """The server as the log names it."""
    return f"{server['name']} ({server['user']}@{server['address']}:{server['port']})"


def read_or_end(descriptor):
    """The next bytes on this pipe, or None when there will be no more of them."""
    try:
        return os.read(descriptor, READ_SIZE) or None
    except OSError:
        return None


def stop_ssh(process):
    """Stop the ssh process, so that nothing of the run is left running."""
    if process is not None and process.poll() is None:
        with contextlib.suppress(OSError):
            process.terminate()


def report_ssh_failure(job, reason_key):
    """Write the plain message for a specific ssh failure on standard error."""
    name = job["server"]["name"]
    address = job["server"]["address"]
    if reason_key == HOST_KEY_REASON:
        message = (f"the host key of server {name} does not match the one in known_hosts: the server "
                   "may have been replaced, or its address given to another machine. Check before trusting it; "
                   "server-run never changes known_hosts.")
    else:
        message = (f"cannot reach server {name} ({address}): it may be stopped, or its address "
                   "in the settings file out of date. server-run never starts a server.")
    report_failure(Refusal(EXIT_SSH_BROKEN, message))


def wait_for_process_end(process):
    """Wait for ssh to end; kill it if it does not end within 5 seconds."""
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def feed_script(process, data):
    """Hand the script to ssh and close the pipe; a broken pipe only means ssh has gone."""
    with contextlib.suppress(OSError):
        process.stdin.write(data)
    with contextlib.suppress(OSError):
        process.stdin.close()


def start_script_writer(process, data):
    """Write the script in a thread, so that neither ssh nor we can block the other."""
    threading.Thread(target=feed_script, args=(process, data), daemon=True).start()


class Run:
    """One run: its log entry, the ssh process, and a stopping signal not yet dealt with."""

    def __init__(self, job, log, stop, clock):
        self.job = job
        self.log = log
        self.stop = stop
        self.clock = clock
        self.entry = new_entry_id()
        self.started = clock.monotonic()
        self.start_time = clock.utc().strftime("%Y-%m-%dT%H:%M:%SZ")
        self.process = None
        self.timeout_reached = False
        self.stderr_start = bytearray()   # the first SSH_REASON_ROOM bytes of stderr, where ssh says why it failed
        self.stderr_text = ""

    def log_lines(self, lines):
        """Append these whole lines of the entry."""
        self.log.write(lines)

    def log_in_blocks(self, prefix, lines):
        """Log these lines in blocks of whole lines, so a long command is not a write per line."""
        for start in range(0, len(lines), LOG_BLOCK):
            self.log_lines([f"{prefix} {line}" for line in lines[start:start + LOG_BLOCK]])

    def log_header(self):
        """The entry's first line, written before ssh is started."""
        server = describe(self.job["server"])
        self.log_lines([f"[{self.start_time} {self.entry} pid {os.getpid()}] {server}"])

    def log_command(self):
        """Log the command, or the script, one line for each of its lines."""
        if self.job["script"] is None:
            self.log_in_blocks(f"{self.entry}$", logged_lines(self.job["command"]))
            return
        self.log_lines([f"{self.entry}$ {SCRIPT_COMMAND}"])
        text = self.job["script"].decode("utf-8", "replace")
        self.log_in_blocks(f"{self.entry}>", logged_lines(text))

    def log_output(self, lines):
        """Log these lines of output, cleaned and masked by whoever read them."""
        self.log_in_blocks(f"{self.entry}|", lines)

    def log_exit(self, exit_code):
        """The entry's last line: the exit code, or the reason the entry is unfinished."""
        taken = seconds_taken(self.started, self.clock)
        if exit_code == EXIT_SSH_BROKEN:
            cause = self.ssh_failure_cause() or "connection failed or lost"
            reason = f"unfinished: {cause}, exit {EXIT_SSH_BROKEN}, {taken} s"
        elif self.timeout_reached:
            duration_text = self.job["given"]["timeout"]["text"]
            reason = f"unfinished: time limit {duration_text}, {taken} s"
        else:
            reason = f"exit {exit_code}, {taken} s"
        self.log_lines([f"[{self.entry} {reason}]"])

    def ssh_failure_cause(self):
        """Why ssh could not connect, from the line it wrote at the start of stderr; None if it did not say."""
        if SSH_HOST_KEY_LINE.search(self.stderr_text):
            return HOST_KEY_REASON
        if SSH_CANNOT_REACH_LINE.search(self.stderr_text):
            return CANNOT_REACH_REASON
        return None

    def log_signal(self, signum):
        """End the entry with the signal that stopped the run."""
        reason = f"unfinished: signal {signum}, {seconds_taken(self.started, self.clock)} s"
        self.log_lines([f"[{self.entry} {reason}]"])

    def start_ssh(self):
        """Start ssh: on its input the script, our own input (--stdin) or /dev/null; its two
        output streams on pipes."""
        script = self.job["script"]
        try:
            with open(os.devnull, "rb") as null:
                if script is not None:
                    source = subprocess.PIPE
                else:
                    source = None if self.job["use_stdin"] else null
                # No "with" on Popen itself: its __exit__ waits for ssh, and the run must go on
                # while ssh is running. The pipes are closed at the end of pass_through.
                self.process = subprocess.Popen(  # pylint: disable=consider-using-with
                    self.job["ssh_arguments"], stdin=source,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as error:
            refuse(EXIT_NO_SSH, f"{SSH_NAME} could not be started ({explain(error)}); check that "
                                "it is on PATH and can be run")
        if script is not None:
            start_script_writer(self.process, script)

    def stop_if_signalled(self):
        """Stop ssh when a stop has come, so waiting for its last output cannot go on for ever."""
        if self.stop.taken() and self.process.poll() is None:
            stop_ssh(self.process)

    def stop_and_ssh_has_gone(self):
        """Whether a stopped run may stop waiting for output: ssh has ended and nothing is ready."""
        return bool(self.stop.taken()) and self.process.poll() is not None

    def pass_through(self):
        """Copy ssh's output to our own streams and to the log as it arrives, then log the rest."""
        readers = [LineReader(), LineReader()]
        streams = [(self.process.stdout, 1, readers[0]), (self.process.stderr, 2, readers[1])]
        try:
            self.follow_both_streams(streams)
        finally:
            for stream, _our_own, _reader in streams:
                stream.close()
        for reader in readers:
            self.log_output(reader.last())
        self.stderr_text = bytes(self.stderr_start).decode("utf-8", "replace")

    def follow_both_streams(self, streams):
        """Read the two output streams until both have ended, copying and logging each chunk."""
        with selectors.DefaultSelector() as selector:
            watching = follow_streams(selector, streams)
            timeout_info = self.job["given"]["timeout"]
            deadline = self.started + timeout_info["seconds"] if timeout_info else None
            while watching:
                self.stop_if_signalled()
                ready = ready_streams(selector)
                for descriptor in ready:
                    self.take_one_chunk(watching, selector, descriptor)
                if not ready and self.stop_and_ssh_has_gone():
                    break
                if deadline is not None and self.clock.monotonic() >= deadline:
                    stop_ssh(self.process)
                    wait_for_process_end(self.process)
                    raise TimeoutReached(timeout_info["text"])

    def take_one_chunk(self, watching, selector, descriptor):
        """Copy one chunk of one stream, and stop watching that stream when it has ended."""
        our_own, reader = watching[descriptor]
        chunk = read_or_end(descriptor)
        if chunk is not None:
            write_our_own(our_own, chunk)
            self.log_output(reader.feed(chunk))
            if our_own == 2:
                self.stderr_start += chunk[:SSH_REASON_ROOM - len(self.stderr_start)]
            return
        watching.pop(descriptor)
        selector.unregister(descriptor)

    def run(self):
        """The run itself: log, start ssh, follow it, and return the code to exit with."""
        self.log_header()
        self.log.refuse_if_failed()   # before ssh is started, a log that cannot be written is 124
        check_signal(self)
        self.log_command()
        self.log.refuse_if_failed()
        check_signal(self)
        self.start_ssh()
        check_signal(self)
        try:
            self.pass_through()
            exit_code = wait_for_ssh(self)
            check_signal(self)
            self.log_exit(exit_code)
            cause = self.ssh_failure_cause() if exit_code == EXIT_SSH_BROKEN else None
            if cause:
                report_ssh_failure(self.job, cause)
            return exit_code
        except TimeoutReached as timeout:
            stop_ssh(self.process)
            self.timeout_reached = True
            self.log_exit(EXIT_TIMEOUT)
            report_failure(Refusal(EXIT_TIMEOUT,
                                   f"the run was stopped at its time limit of {timeout.duration_text}; "
                                   "the command may still be running on the server"))
            return EXIT_TIMEOUT


def follow_streams(selector, streams):
    """Watch these output streams for reading; the map from descriptor to what to do with it."""
    watching = {}
    for stream, our_own, reader in streams:
        selector.register(stream.fileno(), selectors.EVENT_READ)
        watching[stream.fileno()] = (our_own, reader)
    return watching


def ready_streams(selector):
    """The watched descriptors with bytes to read now; none when the short wait was interrupted."""
    try:
        return [key.fd for key, _events in selector.select(SELECT_TIMEOUT)]
    except OSError:
        return []


def install_signal_recorder(stop):
    """Record a stopping signal in the flag only; the main flow looks at the flag at safe points."""
    def record(signum, _frame):
        """Record the signal number; the frame is part of the signature and is not needed."""
        stop.record(signum)

    for signum in STOPPING_SIGNALS:
        signal.signal(signum, record)


def check_signal(run):
    """Act on a stop that has come: stop ssh, end the entry, and tell the top of the program."""
    signum = run.stop.taken()
    if signum:
        stop_ssh(run.process)
        run.log_signal(signum)
        raise Stopped(signum)


def exit_code_of(process):
    """The code to exit with: the command's own, or 128 + N when a signal ended it."""
    return process.returncode if process.returncode >= 0 else EXIT_BY_SIGNAL - process.returncode


def wait_for_ssh(run):
    """Wait for ssh to end, looking at the stop flag while it is still running."""
    while run.process.poll() is None:
        check_signal(run)
        time.sleep(POLL_INTERVAL)
    return exit_code_of(run.process)


def report_log_failure(log):
    """Say once, on standard error, that the log stopped taking lines; the run itself is kept."""
    if log.failed is not None:
        message = (f"the log {log.path} stopped taking lines once the run had started ({log.failed}); "
                   "the run went on, and its exit code is the command's own, but its log entry is incomplete. "
                   "Make the log folder writable, or name another log folder with log in the settings file")
        report_failure(Refusal(EXIT_LOG, message))


def run_job(job, log, stop, clock):
    """Do the run: mark unfinished entries, log this one, and return the code to exit with."""
    run = Run(job, log, stop, clock)
    mark_unfinished_runs(job["project"], clock.utc().date())
    try:
        return run.run()
    except Refusal:
        stop_ssh(run.process)   # a refusal part-way through a run must not leave ssh running
        raise
    finally:
        log.close()
        report_log_failure(log)
