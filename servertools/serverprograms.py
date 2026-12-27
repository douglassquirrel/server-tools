"""The programs accept's burn-in runs: this machine's own, or unpacked from a folder of Ubuntu packages (.deb files on a stick) into a
temporary folder, which is removed at the end. Nothing is installed. PLAN.md, "server-setup accept --burn-in"."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from servertools import rootsown
from servertools.serverplace import last_line

GONE_WITHIN = 1          # seconds that a killed program has to be gone


class Missing(Exception):
    """A program or a package that cannot be used: why, in words."""


class Programs:
    """Where each program is. Use it in a `with`: the unpacked packages are gone afterwards."""

    def __init__(self, folder=None):
        self.folder, self.unpacked, self.libraries = folder, None, ""

    def __enter__(self):
        if self.folder is not None:
            self.unpacked = tempfile.mkdtemp(prefix="server-tools-programs-")
            try:
                self._unpack()
            except BaseException:
                self.__exit__()
                raise
        return self

    def __exit__(self, *_):
        if self.unpacked:
            shutil.rmtree(self.unpacked, ignore_errors=True)
            self.unpacked = None

    def _unpack(self):
        real, why = rootsown.roots_tree(str(self.folder))
        if why:
            raise Missing(f"--programs: {why}")
        packages = [path for path in sorted(Path(real).glob("*.deb")) if not path.name.startswith("._")]  # macOS's own, on exFAT
        if not packages:
            raise Missing(f"--programs {self.folder} has no Ubuntu packages (.deb) in it")
        for package in packages:
            try:
                done = subprocess.run(["dpkg-deb", "-x", str(package), self.unpacked], capture_output=True, text=True, check=False)
            except OSError as error:
                raise Missing(f"{package} cannot be unpacked: dpkg-deb: {error.strerror}") from None
            if done.returncode != 0:
                raise Missing(f"{package} cannot be unpacked: {last_line(done.stderr)}")
        self.libraries = ":".join(sorted({str(file.parent) for file in Path(self.unpacked).rglob("*.so*")}))

    def find(self, name):
        """The program's name or path and its environment; None if it is nowhere."""
        if shutil.which(name):
            return name, None
        if self.unpacked:
            for folder in ("usr/bin", "usr/sbin", "bin", "sbin"):
                path = Path(self.unpacked) / folder / name
                if path.exists():
                    return str(path), {**os.environ, "LD_LIBRARY_PATH": self.libraries}
        return None

    def need(self, name):
        """As find, but a Missing when it is nowhere."""
        found = self.find(name)
        if found is None:
            raise Missing(f"{name} is not on this machine: give the folder of Ubuntu packages (.deb) that has it with --programs")
        return found

    def read(self, name, *args, within=None):
        """What a program says, its exit code and its stderr; None when it is nowhere, cannot be started, or has not ended within so many seconds: then it is killed."""
        found = self.find(name)
        if found is None:
            return None
        program, environment = found
        try:
            return answer([program, *args], environment, within)
        except OSError:          # its disk answers with errors, say
            return None


def answer(argv, environment=None, within=None):
    """What a program says, its exit code and its stderr; None when it has not ended within so many seconds: then it is killed. In a session of its own, so that a Ctrl-C at the keyboard ends us alone."""
    child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, stdin=subprocess.DEVNULL, env=environment, start_new_session=True)
    try:
        out, err = child.communicate(timeout=within)
    except subprocess.TimeoutExpired:
        _leave(child)
        return None
    except BaseException:          # Ctrl-C, say
        _leave(child)
        raise
    return subprocess.CompletedProcess(argv, child.returncode, out, err)


def _leave(child):
    """Kill a program that is not waited for any more. One that the kernel holds, as where a card has fallen off the bus, is left behind: subprocess.run would wait for it without any limit."""
    child.kill()
    try:
        child.wait(timeout=GONE_WITHIN)
    except subprocess.TimeoutExpired:
        pass
    child.stdout.close()
    child.stderr.close()
