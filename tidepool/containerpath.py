"""Container workspace paths, as sandy publishes them (D32).

Pure: no I/O. ``container_path_problem`` checks sandy's published guarantees
for the path at which a session's workspace is mounted inside its container.
``map_container_path`` applies sandy's join rule to a clicked path.
"""

from __future__ import annotations

import posixpath
from typing import Optional

MAX_BYTES = 4096


def container_path_problem(value: str) -> Optional[str]:
    """None if VALUE is a container workspace path as sandy publishes it, else
    the first reason it is not."""
    try:
        raw = value.encode("utf-8")
    except UnicodeEncodeError:
        return "not valid UTF-8"
    if len(raw) > MAX_BYTES:
        return "longer than 4096 bytes"
    for ch in value:
        o = ord(ch)
        if o <= 0x1F or o == 0x7F or 0x80 <= o <= 0x9F:
            return "contains a control character"
    if not value.startswith("/"):
        return "not an absolute path"
    if value != "/" and value.endswith("/"):
        return "ends with /"
    if value != "/" and any(p in ("", ".", "..") for p in value[1:].split("/")):
        return "has an empty, . or .. component"
    return None


def map_container_path(
    path: str, container_path: str, workspace: str
) -> Optional[str]:
    """The host path for PATH, or None when PATH is not under CONTAINER_PATH.
    CONTAINER_PATH must pass container_path_problem (the caller has checked)."""
    if not path.startswith("/"):
        return None
    p = posixpath.normpath(path)
    if p.startswith("//"):
        p = "/" + p.lstrip("/")
    if container_path == "/":
        rest = "" if p == "/" else p
    elif p == container_path:
        rest = ""
    elif p.startswith(container_path + "/"):
        rest = p[len(container_path):]
    else:
        return None
    return workspace if rest == "" else posixpath.join(workspace, rest[1:])
