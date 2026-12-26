"""One way to open a file where somebody else may have put another thing in its place: a plain file or none, never through a link, and never waiting at a pipe."""
import errno
import os
import stat

NO_FILE = (errno.ELOOP, errno.ENXIO)          # what open says of a link, and of a pipe that nobody reads


class NotPlain(OSError):
    """A link, a pipe or the like is in the file's place."""

    def __init__(self, path):
        super().__init__(errno.EINVAL, "it is not a plain file", str(path))


def open_plain(path, flags=os.O_RDONLY):
    """Open a plain file: its descriptor. A NotPlain if it is none, and an IsADirectoryError for a folder; else what open itself says."""
    try:
        found = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o666)
    except OSError as error:
        if error.errno in NO_FILE:
            raise NotPlain(path) from None
        raise
    mode = os.fstat(found).st_mode
    if stat.S_ISREG(mode):
        return found
    os.close(found)
    if stat.S_ISDIR(mode):
        raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), str(path))
    raise NotPlain(path)
