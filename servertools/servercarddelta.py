"""server-card install, sending only what changed (Request 23 from film-director-tools; PLAN.md, "server-card install: send
only the files that changed"): the pieces that need no ssh. The release now live on the server is read as a manifest of its
files (path, SHA-256, mode); the commit's archive is cut down to the files that are new or differ, with a list of the ones
left out, which the server makes hard links of from the release now live."""
import hashlib  # noqa: F401
import io  # noqa: F401
import json  # noqa: F401
import shlex  # noqa: F401
import tarfile  # noqa: F401
