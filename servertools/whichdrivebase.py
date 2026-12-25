"""What which-drive's two ways of looking, the Mac's and Linux's, share: a drive as it was found, and a program asked. PLAN.md, "which-drive"."""
import dataclasses
import subprocess

ENCRYPTED = " (encrypted)"      # what follows the name of a volume that is encrypted
TIME_LIMIT = 60          # seconds: a drive that is failing can make a program that asks it wait


class CannotRead(Exception):
    """Why the drives cannot be read, in words."""


@dataclasses.dataclass
class Drive:
    disk: str            # as the machine names it now: disk4, sda
    size: int            # in bytes
    maker: str           # and product, as USB gives them; "" if not known
    serial: str          # the USB device's, which may be a dock's or a case's; "" if there is none
    scheme: str
    volumes: list
    own: str = None      # the serial number of the disk itself; "" if it gives none, None where that is not known
    unread: str = None   # why something may be on it that is not among the volumes; None if all is read


def plain(text):
    """What a drive says of itself, without what could move the cursor or colour the screen; "" for None."""
    return "" if text is None else "".join(letter for letter in str(text) if letter.isprintable()).strip()


def ask(*words):
    """What a program says on its standard output, as bytes. Only programs that read are asked."""
    name = words[0]
    try:
        done = subprocess.run(words, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIME_LIMIT, check=False)
    except FileNotFoundError:
        raise CannotRead(f"{name}: not on this machine") from None
    except OSError as error:
        raise CannotRead(f"{name}: {error.strerror}") from None
    except subprocess.TimeoutExpired:
        raise CannotRead(f"{name}: no answer in {TIME_LIMIT} seconds") from None
    if done.returncode != 0:
        said = [line for line in done.stderr.decode("utf-8", "replace").splitlines() if line.strip()]
        raise CannotRead(f"{name}: exit {done.returncode}: {plain(said[-1]) if said else 'it said nothing'}")
    return done.stdout


def not_expected(name):
    return CannotRead(f"{name}: its answer is not in the form expected")
