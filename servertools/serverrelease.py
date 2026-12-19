"""A release file: a project's committed tree as one checked file, to be carried on a stick (`server-card bundle` writes it, `card install-release` reads it). PLAN.md, "The design for the build" under the offline kit, and Settled 160."""
import hashlib  # noqa: F401
import posixpath  # noqa: F401
import re  # noqa: F401
import tarfile  # noqa: F401
from io import BytesIO  # noqa: F401

from servertools import servers  # noqa: F401

FORMAT = "1"
KEYS = ("format", "project", "id", "commit", "made", "size", "sha256")
