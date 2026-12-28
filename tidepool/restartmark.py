"""The note ``tidepool restart`` leaves for a session's tab (docs/DESIGN.md 3.10).

``restart`` writes it before each restart and ``attach --placeholder`` consumes
it. The format is private to tidepool. The files live in tidepool's own state
folder, never under ``~/.sandy``.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Mapping, Optional

from tidepool.iterm_files import default_state_dir, write_atomic
from tidepool.utctime import format_utc, parse_utc

MARKER_VERSION = 1
MARKER_FOLDER = "restart-markers"
MARKER_TTL = 600  # seconds from writing to expiry
MAX_MARKER_BYTES = 4096  # a bigger file is not a marker


def marker_folder(environ: Mapping[str, str]) -> str:
    return os.path.join(default_state_dir(environ), MARKER_FOLDER)


def marker_path(environ: Mapping[str, str], alias: str, workspace: str) -> str:
    key = (alias + "\0" + workspace).encode("utf-8", "surrogateescape")
    return os.path.join(
        marker_folder(environ), hashlib.sha256(key).hexdigest() + ".json"
    )


def marker_text(
    alias: str, workspace: str, sandbox: Optional[str], now: datetime
) -> str:
    return json.dumps(
        {
            "marker_version": MARKER_VERSION,
            "host": alias,
            "workspace": workspace,
            "sandbox": sandbox,
            "written_at": format_utc(now),
            "expires_at": format_utc(now + timedelta(seconds=MARKER_TTL)),
        }
    ) + "\n"


def write_marker(
    environ: Mapping[str, str],
    alias: str,
    workspace: str,
    sandbox: Optional[str],
    now: Optional[datetime] = None,
) -> str:
    """Write the marker and return its path. Raises OSError."""
    if now is None:
        now = datetime.now(timezone.utc)
    os.makedirs(marker_folder(environ), mode=0o700, exist_ok=True)
    path = marker_path(environ, alias, workspace)
    write_atomic(path, marker_text(alias, workspace, sandbox, now))
    return path


def remove_marker(environ: Mapping[str, str], alias: str, workspace: str) -> None:
    try:
        os.remove(marker_path(environ, alias, workspace))
    except OSError:
        pass


def marker_live(
    raw: bytes,
    alias: str,
    workspace: str,
    now: datetime,
    since: Optional[datetime] = None,
) -> bool:
    """Is ``raw`` a marker for this host and workspace that has not expired and,
    with ``since``, was written at or after it? Never raises."""
    if len(raw) > MAX_MARKER_BYTES:
        return False
    try:
        doc = json.loads(raw.decode("utf-8"))
        if not isinstance(doc, dict):
            return False
        version = doc.get("marker_version")
        if type(version) is not int or version != MARKER_VERSION:
            return False
        if doc.get("host") != alias or doc.get("workspace") != workspace:
            return False
        written = parse_utc(doc.get("written_at"))  # TypeError if not a str
        expires = parse_utc(doc.get("expires_at"))
        if written is None or expires is None:
            return False
        if not now < expires <= now + timedelta(seconds=MARKER_TTL):
            return False
        # written_at has whole seconds (format_utc), so compare with whole seconds
        return since is None or written >= since.replace(microsecond=0)
    except Exception:  # deeply nested JSON and the like: not a marker
        return False


def consume_marker(
    environ: Mapping[str, str],
    alias: str,
    workspace: str,
    now: Optional[datetime] = None,
    since: Optional[datetime] = None,
) -> bool:
    """Remove the live marker for this session and say whether there was one.
    A file that is not live is left in place. Never raises."""
    if now is None:
        now = datetime.now(timezone.utc)
    path = marker_path(environ, alias, workspace)
    try:
        with open(path, "rb") as f:
            raw = f.read(MAX_MARKER_BYTES + 1)
        if not marker_live(raw, alias, workspace, now, since):
            return False
        os.remove(path)
    except OSError:
        return False
    return True
