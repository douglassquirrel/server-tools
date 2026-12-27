"""Given tests for mending server-run from change request K: tests for each fault, K1 to K5.

These tests are given and cannot be changed. They sit beside the given suite and run with it:

    SERVER_RUN=/path/to/server-run python3 -m unittest -v test_server_run test_mending

Each test's world is built with the given suite's helpers, imported from test_server_run.py, so these tests
never start the real ssh either: the stand-in is on PATH as `ssh`. Each test is named for its fault, and its
docstring quotes that fault's heading in the change request.
"""
import pytest  # noqa: I001  (commit-green: for the marks)

import ast
import io
import os
import subprocess
import sys
import time
import tokenize
import unittest

from test_server_run import (
    ADDRESS,
    COMMAND,
    PROGRAM,
    SOURCES,
    Running,
    ServerRunTest,
    alive,
    dead_pid,
    err,
    gex,
    out,
    program_env,
    settings_text,
    utc_now,
    wait_until,
)

MAX_FUNCTION_LINES = 30   # the coding standard's limit for a function, its docstring included
# Starts a program (the words after the limit) with its files capped at the limit, in bytes. Writing past
# RLIMIT_FSIZE fails with EFBIG for every user, root included (Python ignores SIGXFSZ), so a log can be made to
# stop taking lines without tricks that only work for an ordinary user. Set here and then exec, rather than in
# the child between fork and exec, which is unsafe while threads run.
LIMITED = """import os, resource, sys
limit = int(sys.argv[1])
_, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (limit if hard == resource.RLIM_INFINITY else min(limit, hard), hard))
os.execv(sys.argv[2], sys.argv[2:])
"""
NOT_UTF8_COMMAND = b"echo caf\xff ok \xfe end"            # two bytes that are not valid UTF-8
NOT_UTF8_SHOWN = "echo caf� ok � end"            # the same, as the log shows it


# ---- the world: the given suite's, with a limit on the size of the files the program writes ----

class MendingTest(ServerRunTest):
    """The given suite's test world; file_size_limit, when set, caps the files the program may write."""

    def setUp(self):
        super().setUp()
        self.file_size_limit = None

    @property
    def in_process(self):
        """A run under a file size limit needs a process of its own, which the limit is set in."""
        return self.file_size_limit is None

    def start(self, args, cwd=None, bin_dir=None, stdin=subprocess.DEVNULL, close_stdout=False,
              close_stderr=False):
        """Start the program as the given suite does, with file_size_limit applied to it."""
        started, clock = utc_now().replace(microsecond=0), time.monotonic()
        command = [sys.executable, PROGRAM] + list(args)
        if self.file_size_limit is not None:
            command = [sys.executable, "-c", LIMITED, str(self.file_size_limit)] + command
        proc = subprocess.Popen(command, cwd=cwd or self.root, env=self.child_env(bin_dir),
                                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        running = Running(proc, started, clock, close_stdout, close_stderr)
        self.runs.append(running)
        return running

    def child_env(self, bin_dir):
        """The program's environment. Under a file size limit coverage could not write its own data, so
        such a run is left out of coverage."""
        env = program_env(bin_dir or self.bin, self.home)
        if self.file_size_limit is not None:
            env = {key: value for key, value in env.items() if not key.startswith("COVERAGE_")}
        return env

    def fill_todays_log(self):
        """Give today's log one finished entry of about 60 KB; return (day, its path, its size). Today is the real
        clock's: the run it is for, under a file size limit, has a process of its own."""
        day = utc_now().date()
        os.mkdir(self.log_dir, 0o700)
        lines = [f"[{day}T00:00:01Z 9a9a9a pid {dead_pid()}] gex (root@{ADDRESS}:22)", "9a9a9a$ cat big",
                 "9a9a9a| " + "x" * 60000, "[9a9a9a exit 0, 0.2 s]"]
        path = self.write(os.path.join(self.log_dir, f"{day}.log"), "".join(line + "\n" for line in lines), 0o600)
        return day, path, os.path.getsize(path)

    def dry_run_lines(self, result):
        """The lines a dry run printed, after checking that it succeeded and started nothing."""
        self.assertEqual(result.code, 0, result.err)
        self.assertEqual(result.err, b"")
        self.assertEqual(self.standin_records(), [], "ssh was started")
        text = result.out.decode("utf-8", "surrogateescape")
        self.assertTrue(text.endswith("\n"), text)
        return text.split("\n")[:-1]


# ---- reading the source ----

def long_functions(tree):
    """Each function longer than the limit, counted from its def line to its last line."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            length = node.end_lineno - node.lineno + 1
            if length > MAX_FUNCTION_LINES:
                found.append(f"{node.name} (line {node.lineno}) is {length} lines")
    return found


NEWER_NAMES = {   # module.name: the first Python that has it
    "itertools.pairwise": "3.10", "itertools.batched": "3.12",
    "contextlib.aclosing": "3.10", "contextlib.chdir": "3.11",
    "datetime.UTC": "3.11", "enum.StrEnum": "3.11", "enum.ReprEnum": "3.11", "enum.verify": "3.11",
    "enum.member": "3.11", "enum.nonmember": "3.11", "enum.global_enum": "3.11",
    "hashlib.file_digest": "3.11", "inspect.get_annotations": "3.10", "io.text_encoding": "3.10",
    "logging.getLevelNamesMapping": "3.11", "math.cbrt": "3.11", "math.exp2": "3.11",
    "math.sumprod": "3.12", "math.fma": "3.13", "operator.call": "3.11", "re.NOFLAG": "3.11",
    "os.path.isjunction": "3.12", "os.path.splitroot": "3.12", "os.process_cpu_count": "3.13",
    "os.eventfd": "3.10", "os.splice": "3.10", "glob.translate": "3.13", "copy.replace": "3.13",
    "warnings.deprecated": "3.13", "statistics.correlation": "3.10", "statistics.covariance": "3.10",
    "statistics.linear_regression": "3.10",
    "sys.exception": "3.11", "sys.orig_argv": "3.10", "sys.stdlib_module_names": "3.10",
    "types.NoneType": "3.10", "types.EllipsisType": "3.10", "types.NotImplementedType": "3.10",
    "types.UnionType": "3.10",
    "typing.Concatenate": "3.10", "typing.ParamSpec": "3.10", "typing.TypeAlias": "3.10",
    "typing.TypeGuard": "3.10", "typing.is_typeddict": "3.10", "typing.LiteralString": "3.11",
    "typing.Never": "3.11", "typing.NotRequired": "3.11", "typing.Required": "3.11", "typing.Self": "3.11",
    "typing.TypeVarTuple": "3.11", "typing.Unpack": "3.11", "typing.assert_never": "3.11",
    "typing.assert_type": "3.11", "typing.dataclass_transform": "3.11", "typing.reveal_type": "3.11",
    "typing.override": "3.12", "typing.TypeAliasType": "3.12", "typing.ReadOnly": "3.13",
    "typing.TypeIs": "3.13",
    "asyncio.Runner": "3.11", "asyncio.TaskGroup": "3.11", "asyncio.timeout": "3.11",
    "asyncio.timeout_at": "3.11",
    "tomllib": "3.11",
}
NEWER_BUILTINS = {"aiter": "3.10", "anext": "3.10", "EncodingWarning": "3.10", "BaseExceptionGroup": "3.11",
                  "ExceptionGroup": "3.11", "PythonFinalizationError": "3.13"}
NEWER_METHODS = {"bit_count": "3.10", "add_note": "3.11", "hardlink_to": "3.10", "with_segments": "3.12",
                 "full_match": "3.13", "from_uri": "3.13"}
_SUBPROCESS_KEYWORDS = {"pipesize": "3.10", "process_group": "3.11"}
_GLOB_KEYWORDS = {"root_dir": "3.10", "dir_fd": "3.10", "include_hidden": "3.11"}
NEWER_KEYWORDS = {   # function: {keyword: the first Python that takes it}
    "zip": {"strict": "3.10"},
    "dataclass": {"kw_only": "3.10", "match_args": "3.10", "slots": "3.10", "weakref_slot": "3.11"},
    "field": {"kw_only": "3.10"},
    "Popen": _SUBPROCESS_KEYWORDS, "run": _SUBPROCESS_KEYWORDS, "call": _SUBPROCESS_KEYWORDS,
    "check_call": _SUBPROCESS_KEYWORDS, "check_output": _SUBPROCESS_KEYWORDS,
    "glob": _GLOB_KEYWORDS, "iglob": _GLOB_KEYWORDS,
    "realpath": {"strict": "3.10"}, "rmtree": {"onexc": "3.12"},
    "NamedTemporaryFile": {"delete_on_close": "3.12"}, "TemporaryDirectory": {"delete": "3.12"},
    "ArgumentParser": {"suggest_on_error": "3.14", "color": "3.14"}, "add_argument": {"deprecated": "3.13"},
    "bisect": {"key": "3.10"}, "bisect_left": {"key": "3.10"}, "bisect_right": {"key": "3.10"},
    "insort": {"key": "3.10"}, "insort_left": {"key": "3.10"}, "insort_right": {"key": "3.10"},
}


def imported_names(tree):
    """Map each name an import binds to the dotted name it stands for."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname:
                    names[alias.asname] = alias.name
                else:
                    top = alias.name.split(".")[0]
                    names[top] = top
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for alias in node.names:
                names[alias.asname or alias.name] = node.module + "." + alias.name
    return names


def dotted_name(node, names):
    """The dotted name an expression such as os.path.isjunction stands for, or None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name) or node.id not in names:
        return None
    return ".".join([names[node.id]] + parts[::-1])


def is_union(node):
    """Whether an expression is X | Y."""
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)


def newer_call(node):
    """What a call uses that Python 3.9 lacks (a newer keyword, isinstance with X | Y), or None."""
    func = node.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    for keyword in node.keywords:
        version = NEWER_KEYWORDS.get(name, {}).get(keyword.arg)
        if version:
            return f"{name}({keyword.arg}=...) needs Python {version}"
    if name in ("isinstance", "issubclass") and len(node.args) == 2 and is_union(node.args[1]):
        return f"{name}() with X | Y needs Python 3.10"
    return None


def newer_thing(node, names):
    """What one node of the tree uses that Python 3.9 lacks, or None."""
    if isinstance(node, ast.Import):
        for alias in node.names:
            if alias.name in NEWER_NAMES:
                return f"import {alias.name} needs Python {NEWER_NAMES[alias.name]}"
    if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        for alias in node.names:
            for name in (node.module, node.module + "." + alias.name):
                if name in NEWER_NAMES:
                    return f"{name} needs Python {NEWER_NAMES[name]}"
    if isinstance(node, ast.Attribute):
        name = dotted_name(node, names)
        if name in NEWER_NAMES:
            return f"{name} needs Python {NEWER_NAMES[name]}"
        if node.attr in NEWER_METHODS:
            return f".{node.attr} needs Python {NEWER_METHODS[node.attr]}"
    if isinstance(node, ast.Name) and node.id in NEWER_BUILTINS and node.id not in names:
        return f"{node.id} needs Python {NEWER_BUILTINS[node.id]}"
    if isinstance(node, ast.Call):
        return newer_call(node)
    if isinstance(node, ast.Constant) and isinstance(node.value, str) and "(?>" in node.value:
        return "an atomic group (?>...) in a regular expression needs Python 3.11"
    return None


def runtime_unions(tree):
    """X | Y in annotations that are evaluated when the program runs (Python 3.10 or later)."""
    if any(isinstance(node, ast.ImportFrom) and node.module == "__future__"
           and any(alias.name == "annotations" for alias in node.names) for node in tree.body):
        return []
    annotations = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            arguments = node.args
            for argument in (arguments.posonlyargs + arguments.args + arguments.kwonlyargs
                             + [arguments.vararg, arguments.kwarg]):
                if argument is not None and argument.annotation is not None:
                    annotations.append(argument.annotation)
            if node.returns is not None:
                annotations.append(node.returns)
        elif isinstance(node, (ast.Module, ast.ClassDef)):
            annotations += [statement.annotation for statement in node.body
                            if isinstance(statement, ast.AnnAssign)]
    return [f"line {annotation.lineno}: X | Y in an annotation evaluated at run time needs Python 3.10"
            for annotation in annotations if any(is_union(part) for part in ast.walk(annotation))]


def quote_of(literal):
    """The quote a string literal opens with: ', ", ''' or \"\"\"."""
    body = literal.lstrip("rRbBuUfFtT")
    return body[:3] if body[:3] in ('"""', "'''") else body[:1]


def clashes(inner, outers):
    """Whether a string inside an f-string's braces uses a quote that Python 3.9 would end the f-string at."""
    return any(inner[0] == outer[0] and (len(outer) == 1 or len(inner) == 3) for outer in outers)


def newer_fstrings(source):
    """f-strings only Python 3.12 or later reads (PEP 701), and t-strings (3.14), found with tokenize.

    Before 3.12 such f-strings do not parse at all, so ast.parse has caught them already."""
    start = getattr(tokenize, "FSTRING_START", None)
    if start is None:
        return []
    middle, end, t_start = tokenize.FSTRING_MIDDLE, tokenize.FSTRING_END, getattr(tokenize, "TSTRING_START", None)
    found, quotes = [], []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        where = f"line {token.start[0]}: "
        if token.type == t_start:
            found.append(where + "a t-string needs Python 3.14")
        if quotes and token.type not in (middle, end):
            if token.type in (start, tokenize.STRING) and clashes(quote_of(token.string), quotes):
                found.append(where + "an f-string reuses its own quote inside its braces (Python 3.12)")
            elif token.type == tokenize.STRING and "\\" in token.string:
                found.append(where + "a backslash inside an f-string's braces (Python 3.12)")
            elif token.type == tokenize.COMMENT:
                found.append(where + "a comment inside an f-string's braces (Python 3.12)")
            elif token.type in (tokenize.NL, tokenize.NEWLINE) and any(len(quote) == 1 for quote in quotes):
                found.append(where + "a line break inside a one-line f-string's braces (Python 3.12)")
        if token.type == middle and len(quotes) > 1 and "\\" in token.string:
            found.append(where + "a backslash inside an f-string's braces (Python 3.12)")
        if token.type == start:
            quotes.append(quote_of(token.string))
        elif token.type == end and quotes:
            quotes.pop()
    return found


def newer_than_python_39(source):
    """A line for each thing in the source that Python 3.9 does not have; [] if none."""
    tree = ast.parse(source)
    names = imported_names(tree)
    found = []
    for node in ast.walk(tree):
        what = newer_thing(node, names)
        if what:
            found.append(f"line {node.lineno}: {what}")
    return found + runtime_unions(tree) + newer_fstrings(source)


# ======================================================================
# K1, K2, K5: behaviour
# ======================================================================

class MendingTests(MendingTest):

    @pytest.mark.xfail(strict=True, reason="waiting for the code")
    def test_K1_the_dry_run_names_the_script_as_it_was_given_on_the_command_line(self):
        """K1. The dry run names the script by its full path."""
        work = self.folder("work")
        self.folder("work", "jobs")
        content = b"echo deploying\n"
        for given in ("deploy.sh", os.path.join("jobs", "deploy.sh")):
            with self.subTest(given):
                self.write(os.path.join(work, given), content)
                result = self.run_program(self.args("--dry-run", "gex", "--script", given), cwd=work)
                lines = self.dry_run_lines(result)
                self.assertEqual(len(lines), 4, lines)
                self.assertEqual(lines[1], f"would send: {given} ({len(content)} bytes)")

    def test_K2_a_log_failing_after_ssh_started_is_reported_once_and_the_commands_code_kept(self):
        """K2. A log that fails after ssh has started gives exit 124.

        Today's log may grow by 1 KB only: room for the entry's first lines, not for the output."""
        day, path, size = self.fill_todays_log()
        self.file_size_limit = size + 1024
        flood = "".join(f"output line {number:04d} {'y' * 50}\n" for number in range(2000)).encode("ascii")
        remote_err = b"remote: all done\n"
        self.plan(steps=[out(flood), err(remote_err)], exit=7, logdir=self.folder("no-logs"))
        result = self.run_program(self.args("gex", COMMAND))
        self.same_day_or_skip(day)
        self.assertEqual(result.code, 7, f"not the command's own exit code; stderr was {result.err[:500]!r}")
        self.assertTrue(result.out == flood, "the command's standard output was not passed through in full")
        self.assertIn(remote_err, result.err, "the command's standard error was not passed through")
        ours = result.err.replace(remote_err, b"", 1)
        self.assertNotIn(b"Traceback", ours)
        self.assertTrue(ours.startswith(b"server-run: "), f"stderr was {result.err[:500]!r}")
        self.assertEqual(ours.count(b"server-run: "), 1, f"not said once: stderr was {result.err[:1000]!r}")
        record = self.only_record()
        self.assertTrue(record["finished"], "ssh did not run to its end")
        self.assertTrue(wait_until(lambda: not alive(record["pid"])), "ssh was left running")
        with open(path, "rb") as handle:
            self.assertIn(f" pid {result.pid}] ".encode("ascii"), handle.read(), "the entry's first line was not written")

    def test_K2_a_log_that_cannot_take_the_first_line_still_refuses_with_124(self):
        """K2. A log that fails after ssh has started gives exit 124.

        Before ssh has started, a log that cannot be written is still 124. Where today's log file should be
        there is a folder, so not even the entry's first line can be written, whoever runs the test."""
        day = self.today()
        os.mkdir(self.log_dir, 0o700)
        todays_log = os.path.join(self.log_dir, f"{day}.log")
        os.mkdir(todays_log, 0o700)
        result = self.run_program(self.args("gex", COMMAND))
        self.same_day_or_skip(day)
        self.assertEqual(result.code, 124, f"stderr was {result.err!r}")
        self.assertEqual(self.standin_records(), [], "ssh was started")
        self.assertEqual(result.out, b"")
        self.assertTrue(result.err.startswith(b"server-run: "), f"stderr was {result.err!r}")
        self.assertNotIn(b"Traceback", result.err)
        self.assertEqual(os.listdir(todays_log), [], "something was written in the folder")
        self.assertEqual(os.listdir(self.log_dir), [f"{day}.log"], "something else was made in the log folder")

    def test_K5_bytes_not_utf8_in_the_command_are_sent_unchanged_and_logged_as_U_FFFD(self):
        """K5. Text that is not valid UTF-8 in the command line."""
        result = self.run_program(self.args("gex", NOT_UTF8_COMMAND))
        self.assertEqual(result.code, 0, result.err)
        sent = self.only_record()["argv"][-1].encode("utf-8", "surrogateescape")
        self.assertEqual(sent, NOT_UTF8_COMMAND, "the command was not sent to ssh unchanged")
        for path in self.log_files():
            with open(path, "rb") as handle:
                data = handle.read()
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as error:
                self.fail(f"the log is not valid UTF-8 ({error}): {data!r}")
        self.assert_entry(result, ["$ " + NOT_UTF8_SHOWN], ("exit", 0))

    @pytest.mark.xfail(strict=True, reason="waiting for the code")
    def test_K6_a_server_section_with_card_stop_and_state_is_accepted(self):
        """K6. Three more keys in a server's section.

        The three keys hold invented commands for the other tool; this one reads them and does nothing with them."""
        self.use_settings(servers={"gex": gex(card="gpu-card-report", stop="halt-the-box now",
                                              state="show-box-state --brief")})
        with self.subTest("a real run"):
            result = self.run_ok(steps=[out("GPU 0: Example\n")], exit=4)
            self.assertEqual(result.code, 4, f"stderr was {result.err!r}")
            self.assertEqual(result.out, b"GPU 0: Example\n")
            self.assert_ssh_args(self.only_record()["argv"], self.expected_ssh_args(COMMAND))
            self.assert_entry(result, ["$ " + COMMAND, "| GPU 0: Example"], ("exit", 4))
        with self.subTest("a dry run"):
            for record in self.standin_records():
                os.remove(os.path.join(self.records, f"{record['pid']}.json"))
            result = self.run_program(self.args("--dry-run", "gex", COMMAND))
            lines = self.dry_run_lines(result)
            self.assertEqual(len(lines), 3, lines)
            self.assertTrue(lines[0].endswith(f" -- root@{ADDRESS} 'nvidia-smi --list-gpus'"), lines[0])

    def test_K6_other_unknown_keys_and_the_three_keys_outside_a_server_are_still_refused(self):
        """K6. Three more keys in a server's section.

        Any other key in a server's section is refused (121) with a message naming it; card, stop and state
        are taken only in a server's section, so in [project] they are refused too."""
        for key in ("cards", "colour"):
            with self.subTest(f"{key} in a server's section"):
                self.use_settings(servers={"gex": gex(card="gpu-card-report", **{key: "invented-value"})})
                result = self.run_program(self.args("gex", COMMAND))
                self.assert_refused(result, 121)
                self.assertIn(key.encode("ascii"), result.err, "the message does not name the key")
        for key in ("card", "stop", "state"):
            with self.subTest(f"{key} in [project]"):
                project = {"log": "server-log", "known_hosts": "known_hosts", key: "invented-command"}
                self.use_settings(text=settings_text(project=project))
                self.assert_refused(self.run_program(self.args("gex", COMMAND)), 121)


# ======================================================================
# K3, K4: read from the source
# ======================================================================

class SourceRuleTests(unittest.TestCase):

    def setUp(self):
        self.sources = {}       # every module of server-run's: its path and its text
        for source in SOURCES:
            with open(source, encoding="utf-8") as handle:
                self.sources[source] = handle.read()

    def test_K3_no_function_is_longer_than_30_lines(self):
        """K3. One function is longer than the standard allows.

        Counted from the def line to the function's last line, docstring included."""
        for path, source in self.sources.items():
            with self.subTest(os.path.basename(path)):
                self.assertEqual(long_functions(ast.parse(source)), [])

    def test_K4_python_3_9_can_parse_the_program(self):
        """K4. Python 3.9."""
        for path, source in self.sources.items():
            try:
                ast.parse(source, filename=path, feature_version=(3, 9))
            except SyntaxError as error:
                self.fail(f"Python 3.9 cannot parse the program: {error}")

    def test_K4_the_program_uses_no_syntax_or_library_call_newer_than_python_3_9(self):
        """K4. Python 3.9."""
        for path, source in self.sources.items():
            with self.subTest(os.path.basename(path)):
                self.assertEqual(newer_than_python_39(source), [])


if __name__ == "__main__":
    unittest.main()
