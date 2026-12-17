"""``tidepool upgrade``: update this installation in place (docs/DESIGN.md 3.6, D34).

Finds the launcher that install.sh wrote for the running code, downloads
install.sh from GitHub and runs it with that installation's settings. With
``--check`` it only says whether that would change anything. Standard library
only; every import is at module level because the installer replaces the
library folder this code was loaded from while it runs.
"""

from __future__ import annotations

import ast
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Callable, Dict, List, Mapping, Optional, TextIO, Tuple

from tidepool.listing import printable

RAW_BASE = "https://raw.githubusercontent.com/rappdw/tidepool"
API_BASE = "https://api.github.com/repos/rappdw/tidepool"
ONE_LINER = "curl -fsSL " + RAW_BASE + "/main/install.sh | bash"
LAUNCHER_MARK = "# tidepool launcher, written by tidepool's install.sh; replaced on update."
BASH = "/bin/bash"
DOWNLOAD_TIME = 60
LOOKUP_TIME = 10
GRACE = 20
VERSION_FILE_MAX = 65536
UP_TO_DATE, UPDATE_AVAILABLE, CANNOT_TELL = "up to date", "update available", "cannot tell"
CHECK_EXIT = {UP_TO_DATE: 0, UPDATE_AVAILABLE: 10, CANNOT_TELL: 1}

_REF_CHARS = re.compile(r"[A-Za-z0-9._/-]+")
_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
_SHA = re.compile(r"[0-9a-f]{40}")
_LAUNCHER_READ = 65536


class UpgradeError(Exception):
    def __init__(self, message: str, status: int) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


@dataclass(frozen=True)
class Installation:
    launcher: str
    install_dir: str
    python: str
    lib: str


def ref_problem(ref: str) -> Optional[str]:
    if (ref != "" and not ref.startswith(("-", "/")) and ".." not in ref
            and _REF_CHARS.fullmatch(ref)):
        return None
    return ("--ref must be a branch, tag or commit name (letters, digits, '.', "
            "'_', '-' and '/', not starting with '-' or '/', without '..'), "
            "not '%s'" % printable(ref))


def installer_url(ref: str) -> str:
    return "%s/%s/install.sh" % (RAW_BASE, ref)


def version_url(ref_or_sha: str) -> str:
    return "%s/%s/tidepool/__init__.py" % (RAW_BASE, ref_or_sha)


def commit_url(ref: str) -> str:
    return "%s/commits/%s" % (API_BASE, ref)


def running_lib() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read_launcher(path: str) -> Optional[Tuple[str, str]]:
    try:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode):
            return None
        with open(path, "rb") as f:
            data = f.read(_LAUNCHER_READ)
        lines = data.decode("utf-8", "surrogateescape").split("\n")
        if len(lines) < 3 or lines[1] != LAUNCHER_MARK:
            return None
        words = shlex.split(lines[2])
    except (OSError, ValueError):
        return None
    if len(words) != 7 or words[0] != "exec" or words[2] != "-I" \
            or words[3] != "-c" or words[6] != "$@":
        return None
    py, lib = words[1], words[5]
    if not os.path.isabs(py) or not os.path.isabs(lib):
        return None
    return py, lib


def launcher_candidates(environ: Mapping[str, str]) -> List[str]:
    found: List[str] = []

    def add(path: str) -> None:
        path = os.path.abspath(path)
        if path not in found:
            found.append(path)

    d = environ.get("TIDEPOOL_INSTALL_DIR")
    if d and os.path.isabs(d):
        add(os.path.join(d, "tidepool"))
    for entry in (environ.get("PATH") or "").split(os.pathsep):
        if entry and os.path.isabs(entry):
            add(os.path.join(entry, "tidepool"))
    home = environ.get("HOME")
    if home and os.path.isabs(home):
        add(os.path.join(home, ".local", "bin", "tidepool"))
    return found


def find_installation(environ: Mapping[str, str], lib: str) -> Optional[Installation]:
    want = os.path.realpath(lib)
    for cand in launcher_candidates(environ):
        path = os.path.realpath(cand) if os.path.islink(cand) else cand
        got = read_launcher(path)
        if got is None:
            continue
        py, l = got
        if os.path.realpath(l) == want:
            return Installation(path, os.path.dirname(path), py, l)
    return None


def installer_env(environ: Mapping[str, str], inst: Installation, ref: str) -> Dict[str, str]:
    env = dict(environ)
    env.pop("TIDEPOOL_LOCAL_INSTALL", None)
    env["TIDEPOOL_REF"] = ref
    env["TIDEPOOL_PYTHON"] = inst.python
    env["TIDEPOOL_INSTALL_DIR"] = inst.install_dir
    return env


def download_argv(curl: str, url: str, dest: str) -> List[str]:
    return [curl, "-fsSL", "--max-time", str(DOWNLOAD_TIME), "-o", dest, url]


def fetch_argv(curl: str, url: str) -> List[str]:
    return [curl, "-fsSL", "--max-time", str(LOOKUP_TIME), url]


def commit_argv(curl: str, url: str) -> List[str]:
    return [curl, "-fsS", "--max-time", str(LOOKUP_TIME), "-H",
            "Accept: application/vnd.github.sha", url]


def parse_version_file(data: bytes) -> Optional[str]:
    if len(data) > VERSION_FILE_MAX:
        return None
    try:
        tree = ast.parse(data.decode("utf-8"))
    except (SyntaxError, UnicodeDecodeError, ValueError, RecursionError, MemoryError):
        return None
    value = None
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id == "__version__"
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            value = node.value.value
    if value is not None and _VERSION.fullmatch(value):
        return value
    return None


def decide(installed: str, ref: str, available: Optional[str], commit: Optional[str],
           release_commit: Callable[[str], Optional[str]]) -> Tuple[str, str]:
    version, _, label = installed.partition("+")
    if available is None:
        return CANNOT_TELL, "the version at %s could not be read" % ref
    if available != version:
        return UPDATE_AVAILABLE, "the version differs"
    if label.endswith(".dirty"):
        return UPDATE_AVAILABLE, "the installed copy has local changes"
    no_commit = "the commit %s points to could not be looked up" % ref
    if label:
        if commit is None:
            return CANNOT_TELL, no_commit
        if commit.startswith(label):
            return UP_TO_DATE, "same commit"
        return UPDATE_AVAILABLE, "another commit"
    tag = "v" + available
    if ref == tag:
        return UP_TO_DATE, "the release"
    if commit is None:
        return CANNOT_TELL, no_commit
    rel = release_commit(tag)
    if rel is None:
        return CANNOT_TELL, "the commit of the release tag %s could not be looked up" % tag
    if rel == commit:
        return UP_TO_DATE, "the release commit"
    return UPDATE_AVAILABLE, "past the release"


def _find_curl(environ: Mapping[str, str]) -> Optional[str]:
    return shutil.which("curl", path=environ.get("PATH") or os.defpath)


def _first_line(data: bytes) -> str:
    text = data.decode("utf-8", "replace")
    for line in text.splitlines():
        line = line.strip()
        if line:
            return printable(line)[:200]
    return ""


def _refuse(ref: str, environ: Mapping[str, str], lib: str,
            need: str) -> Tuple[Installation, str]:
    problem = ref_problem(ref)
    if problem is not None:
        raise UpgradeError("tidepool: upgrade: " + problem, 2)
    inst = find_installation(environ, lib)
    if inst is None:
        raise UpgradeError(
            "tidepool: upgrade: this tidepool is not an installed copy (no tidepool "
            "command written by install.sh runs the code in %s); install it with: %s\n"
            "tidepool: upgrade: if the tidepool command is in a folder that is not "
            "on PATH, set TIDEPOOL_INSTALL_DIR to that folder"
            % (printable(lib), ONE_LINER), 1)
    curl = _find_curl(environ)
    if curl is None:
        raise UpgradeError(
            "tidepool: upgrade: curl was not found on PATH; it is needed to %s" % need, 1)
    return inst, curl


def _download(curl: str, url: str, dest: str) -> None:
    try:
        r = subprocess.run(download_argv(curl, url, dest), stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                           timeout=DOWNLOAD_TIME + GRACE)
    except subprocess.TimeoutExpired:
        raise UpgradeError("tidepool: upgrade: downloading %s did not finish within "
                           "%d seconds" % (url, DOWNLOAD_TIME + GRACE), 1)
    except OSError as e:
        raise UpgradeError("tidepool: upgrade: could not download %s (cannot run "
                           "curl: %s)" % (url, printable(str(e))), 1)
    if r.returncode < 0:
        raise UpgradeError("tidepool: upgrade: downloading %s: curl was killed by "
                           "signal %d" % (url, -r.returncode), 1)
    if r.returncode != 0 or not os.path.exists(dest):
        msg = "tidepool: upgrade: could not download %s (curl exit %d)" % (
            url, r.returncode)
        first = _first_line(r.stderr or b"")
        if first:
            msg += ": " + first
        raise UpgradeError(msg, 1)
    try:
        with open(dest, "rb") as f:
            head = f.read(40)
    except OSError as e:
        raise UpgradeError("tidepool: upgrade: could not download %s (%s)"
                           % (url, printable(str(e))), 1)
    if not head:
        raise UpgradeError("tidepool: upgrade: %s was empty; nothing was installed"
                           % url, 1)
    if not head.startswith(b"#!"):
        raise UpgradeError(
            "tidepool: upgrade: %s is not the installer (it starts with: %s); "
            "nothing was installed" % (
                url, printable(head.decode("utf-8", "replace"))), 1)


def _wait(proc: "subprocess.Popen[bytes]") -> int:
    while True:
        try:
            return proc.wait()
        except KeyboardInterrupt:
            continue


def _run_upgrade(ref: str, environ: Mapping[str, str], lib: str, out: TextIO) -> int:
    inst, curl = _refuse(ref, environ, lib, "download the installer")
    url = installer_url(ref)
    out.write("tidepool: upgrade: installing %s with %s\n" % (ref, url))
    out.flush()
    try:
        tmp = tempfile.mkdtemp(prefix="tidepool-upgrade.")
    except OSError as e:
        raise UpgradeError("tidepool: upgrade: cannot make a temporary folder: %s"
                           % printable(str(e)), 1)
    try:
        dest = os.path.join(tmp, "install.sh")
        _download(curl, url, dest)
        try:
            proc = subprocess.Popen([BASH, dest], env=installer_env(environ, inst, ref),
                                    stdin=subprocess.DEVNULL)
        except OSError as e:
            raise UpgradeError("tidepool: upgrade: cannot run %s: %s"
                               % (BASH, printable(str(e))), 1)
        rc = _wait(proc)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return rc if rc >= 0 else 128 - rc


def run_upgrade(ref: str, environ: Mapping[str, str], lib: str,
                out: TextIO, err: TextIO) -> int:
    try:
        return _run_upgrade(ref, environ, lib, out)
    except UpgradeError as e:
        err.write(e.message + "\n")
        return e.status


def _lookup(argv: List[str]) -> Tuple[Optional[int], bytes]:
    """(exit status, stdout); status None when curl could not run or timed out."""
    try:
        r = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=LOOKUP_TIME + GRACE)
    except (subprocess.TimeoutExpired, OSError):
        return None, b""
    return r.returncode, r.stdout


def _commit_of(curl: str, ref: str) -> Optional[str]:
    rc, data = _lookup(commit_argv(curl, commit_url(ref)))
    if rc != 0:
        return None
    text = data.decode("ascii", "replace").strip()
    return text if _SHA.fullmatch(text) else None


def _run_check(ref: str, installed: str, environ: Mapping[str, str], lib: str,
               out: TextIO) -> int:
    _, curl = _refuse(ref, environ, lib, "look up the available version")
    commit = _commit_of(curl, ref)
    rc, data = _lookup(fetch_argv(curl, version_url(commit if commit else ref)))
    available: Optional[str] = None
    why = ""
    if rc != 0:
        why = "the version at %s could not be downloaded" % ref
        if rc is not None:
            why += " (curl exit %d)" % rc
    else:
        available = parse_version_file(data)
        if available is None:
            why = "tidepool/__init__.py at %s has no readable __version__" % ref
    out.write("installed: tidepool %s\n" % installed)
    if available is None:
        out.write("available: unknown at %s (%s)\n" % (ref, why))
    else:
        out.write("available: tidepool %s at %s (commit %s)\n" % (
            available, ref, commit[:7] if commit else "unknown"))
    status, reason = decide(installed, ref, available, commit,
                            lambda tag: _commit_of(curl, tag))
    if available is None:
        reason = why
    if status == UP_TO_DATE:
        out.write("up to date\n")
    elif status == UPDATE_AVAILABLE:
        out.write("update available; run: tidepool upgrade%s\n"
                  % ("" if ref == "main" else " --ref " + ref))
    else:
        out.write("cannot tell whether an upgrade would change anything: %s\n" % reason)
    return CHECK_EXIT[status]


def run_check(ref: str, installed: str, environ: Mapping[str, str], lib: str,
              out: TextIO, err: TextIO) -> int:
    try:
        return _run_check(ref, installed, environ, lib, out)
    except UpgradeError as e:
        err.write(e.message + "\n")
        return e.status
