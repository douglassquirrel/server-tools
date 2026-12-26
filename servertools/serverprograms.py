"""The programs accept's burn-in runs: this machine's own, or unpacked from a folder of Ubuntu packages (.deb files on a stick) into a
temporary folder, which is removed at the end. Nothing is installed. PLAN.md, "server-setup accept --burn-in"."""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from servertools import rootsown
from servertools.serverplace import last_line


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
        why = rootsown.why_not_tree(str(self.folder))
        if why:
            raise Missing(f"--programs: {why}")
        packages = [path for path in sorted(Path(self.folder).glob("*.deb")) if not path.name.startswith("._")]  # macOS's own, on exFAT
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

    def read(self, name, *args):
        """What a program says, its exit code and its stderr; None when it is nowhere."""
        found = self.find(name)
        if found is None:
            return None
        program, environment = found
        return subprocess.run([program, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, env=environment, check=False)
