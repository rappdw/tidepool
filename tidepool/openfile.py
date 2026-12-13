"""Open a path clicked in a session's tab in VS Code (D8, D23).

iTerm2's Semantic History, set to "raw command" in each tidepool profile,
runs ``tidepool open -- HOST WORKSPACE TEXT`` with the text that was
Cmd-clicked. That runs before iTerm2's own URL handling, so an http(s) URL
arrives here too and is opened in the default browser. The text is whatever
iTerm2 took as the clicked word, so it is
cleaned up here: surrounding quotes, backticks and brackets and trailing
punctuation go, and a ``:LINE`` or ``:LINE:COLUMN`` suffix is kept for
``code -g``. A relative path is taken relative to the workspace, which is
where an agent's paths are relative to. An absolute path inside the container
is not the host's path (sandy mounts the workspace elsewhere), so when the
profile passes ``--container-path`` (where the container sees the workspace,
published by sandy), an absolute path under it is mapped to the same place
under the workspace first (``map_target``). A document on the local host (Word,
PowerPoint, Excel, PDF, HTML and the like, ``DOCUMENT_EXTENSIONS``) opens
in the Mac's default app for its type instead: an HTML page in the browser.
A document on a remote host is copied to the Mac first (``tidepool.remotedoc``)
and the copy opened the same way.
A failure is also shown as a macOS notification (``notify_argv``), since
iTerm2 does not show the command's stderr. Pure, apart from ``find_code`` and ``notify_failure``.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable, List, Mapping, Optional

from tidepool.containerpath import map_container_path

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_POSITION = re.compile(r"^(.*?)(?::([0-9]+))?(?::([0-9]+))?$", re.S)
_OPENERS = "\"'`([{<"
_CLOSERS = "\"'`)]}>"
_TRAILING = ".,;:!?"

# Where VS Code's `code` command is when it is not on PATH: the shell
# command it installs, Homebrew's, and the one inside the app bundle.
CODE_FALLBACKS = (
    "/usr/local/bin/code",
    "/opt/homebrew/bin/code",
    "/Applications/Visual Studio Code.app/Contents/Resources/app/bin/code",
)


# macOS's opener: a URL goes to the default browser.
OPEN_COMMAND = "/usr/bin/open"
_URL = re.compile(r"https?://[^\s]+", re.I)


@dataclass(frozen=True)
class Target:
    path: str
    line: Optional[int] = None
    column: Optional[int] = None

    def goto(self) -> str:
        """``PATH[:LINE[:COLUMN]]`` for ``code -g``."""
        out = self.path
        if self.line is not None:
            out += f":{self.line}"
            if self.column is not None:
                out += f":{self.column}"
        return out


def _strip(text: str) -> str:
    prev = None
    while text != prev:
        prev = text
        text = text.strip()
        if len(text) >= 2 and text[0] in _OPENERS and text[-1] == _CLOSERS[_OPENERS.index(text[0])]:
            text = text[1:-1]
        elif text and text[0] in _OPENERS and _CLOSERS[_OPENERS.index(text[0])] not in text:
            text = text[1:]
        elif text and text[-1] in _CLOSERS and _OPENERS[_CLOSERS.index(text[-1])] not in text:
            text = text[:-1]
        text = text.rstrip(_TRAILING)
    return text


def parse_url(text: str) -> Optional[str]:
    """The http(s) URL in Cmd-clicked text, or None if it is not one."""
    if _CONTROL.search(text):
        return None
    text = _strip(text)
    return text if _URL.fullmatch(text) else None


def url_argv(url: str) -> List[str]:
    return [OPEN_COMMAND, url]


# Files opened in the Mac's default app for their type (Word, PowerPoint,
# Excel, Preview, Keynote and so on) rather than in VS Code, by extension,
# compared without regard to case. Anything else is opened in VS Code.
DOCUMENT_EXTENSIONS = frozenset({
    # Word
    ".doc", ".docx", ".docm", ".dot", ".dotx", ".dotm", ".rtf",
    # PowerPoint
    ".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".pot", ".potx",
    # Excel
    ".xls", ".xlsx", ".xlsm", ".xlsb", ".xlt", ".xltx",
    # iWork, OpenDocument, PDF
    ".pages", ".numbers", ".key", ".odt", ".ods", ".odp", ".pdf",
    # Web pages, which open in the browser
    ".html", ".htm",
})


def is_document(path: str) -> bool:
    """True when the file at PATH opens in its default app, not VS Code."""
    return os.path.splitext(path)[1].lower() in DOCUMENT_EXTENSIONS


def document_argv(path: str) -> List[str]:
    return [OPEN_COMMAND, path]


def parse_clicked(text: str) -> Optional[Target]:
    """The path (and position) in Cmd-clicked text, or None if it is not one.

    A path has a ``/`` or a ``.`` in its last part (``docs/A.md``,
    ``README.md``, ``./x``); a bare word such as ``the`` is not one.
    """
    if _CONTROL.search(text):
        return None
    text = _strip(text)
    m = _POSITION.match(text)
    assert m is not None
    path, line, column = m.group(1), m.group(2), m.group(3)
    path = _strip(path)
    if not path or path in (".", ".."):
        return None
    if "/" not in path and "." not in path.lstrip("."):
        return None
    if "://" in path:
        return None
    return Target(path, int(line) if line else None, int(column) if column else None)


def resolve(target: Target, workspace: str, *, local: bool, home: str) -> Optional[Target]:
    """The target with an absolute, normalised path, or None.

    ``~/`` is expanded only for the local host: a remote host's home is not
    known here.
    """
    path = target.path
    if path == "~" or path.startswith("~/"):
        if not local:
            return None
        path = home + path[1:]
    elif not path.startswith("/"):
        path = os.path.join(workspace, path)
    return Target(os.path.normpath(path), target.line, target.column)


def map_target(target: Target, container_path: str, workspace: str) -> Target:
    """TARGET moved from the container's workspace to the host's, with its
    position; TARGET itself when its path is not under CONTAINER_PATH."""
    mapped = map_container_path(target.path, container_path, workspace)
    if mapped is None:
        return target
    return Target(mapped, target.line, target.column)


def find_code(
    environ: Mapping[str, str],
    which: Callable[..., Optional[str]] = shutil.which,
    exists: Callable[[str], bool] = os.path.exists,
) -> Optional[str]:
    found = which("code", path=environ.get("PATH"))
    if found:
        return found
    for c in CODE_FALLBACKS:
        if exists(c):
            return c
    return None


def code_argv(code: str, target: Target, host_alias: str, *, local: bool) -> List[str]:
    argv = [code]
    if not local:
        argv += ["--remote", "ssh-remote+" + host_alias]
    return argv + ["-g", target.goto()]


# macOS's AppleScript runner, found on PATH, for the failure notification.
OSASCRIPT = "osascript"
NOTIFY_TITLE = "tidepool open failed"
_NOTIFY_LIMIT = 240


def notify_argv(osascript: str, message: str) -> List[str]:
    """The command that shows MESSAGE as a macOS notification. The message
    is passed as an argument to the script, not written into it, so no
    quoting can break it; control characters become spaces and a long
    message is cut short."""
    text = _CONTROL.sub(" ", message)
    if len(text) > _NOTIFY_LIMIT:
        text = text[: _NOTIFY_LIMIT - 3] + "..."
    return [
        osascript,
        "-e", "on run argv",
        "-e", 'display notification (item 1 of argv) with title "%s"' % NOTIFY_TITLE,
        "-e", "end run",
        text,
    ]


def notify_failure(
    message: str,
    environ: Mapping[str, str],
    which: Callable[..., Optional[str]] = shutil.which,
    run: Optional[Callable[..., object]] = None,
) -> bool:
    """Show MESSAGE as a notification, if ``osascript`` is on PATH (a Mac).
    Best effort: any failure is ignored. True if it was run."""
    osascript = which(OSASCRIPT, path=environ.get("PATH", ""))
    if osascript is None:
        return False
    runner = run if run is not None else subprocess.run
    try:
        runner(notify_argv(osascript, message), stdin=subprocess.DEVNULL,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return True
