"""Ask a running iTerm2 to refresh the tidepool window (docs/DESIGN.md 3.11).

It runs the script's ``tidepool_refresh()``, what the refresh key runs, with
iTerm2's AppleScript command ``invoke API expression``. It never launches
iTerm2, and when it cannot ask, ``tidepool iterm`` is run instead. It does not
import ``iterm2``.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import Callable, List, Mapping, TextIO, Tuple

from tidepool.listing import printable
from tidepool.sandycmd import stderr_tail

OSASCRIPT = "osascript"
ASK_TIMEOUT = 30.0
# Fixed text: nothing from sandy or the config goes into it. The "is running"
# test is what keeps it from launching iTerm2.
SCRIPT = (
    'if application "iTerm2" is running then',
    'tell application "iTerm2" to invoke API expression "tidepool_refresh()"',
    'return "sent"',
    'end if',
    'return "not running"',
)

SENT = (
    "Asked iTerm2 to refresh the tidepool window; tabs for restored sessions "
    "open in a few seconds (Scripts > Manage > Console shows the refresh)."
)


def ask_argv(osascript: str) -> List[str]:
    argv = [osascript]
    for line in SCRIPT:
        argv += ["-e", line]
    return argv


def ask_iterm(
    env: Mapping[str, str],
    *,
    which: Callable[..., object] = shutil.which,
    run: Callable[..., "subprocess.CompletedProcess[bytes]"] = subprocess.run,
    timeout: float = ASK_TIMEOUT,
) -> Tuple[str, str]:
    """("sent", ""), ("not-running", "") or ("failed", why)."""
    osascript = which(OSASCRIPT, path=env.get("PATH", ""))
    if osascript is None:
        return "failed", "osascript was not found"
    try:
        done = run(
            ask_argv(str(osascript)),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=dict(env),
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return "failed", f"osascript did not finish within {timeout:g} seconds"
    except OSError as e:
        return "failed", printable(e.strerror or str(e))
    if done.returncode != 0:
        return "failed", (
            f"osascript exited with status {done.returncode}: "
            f"{stderr_tail(done.stderr)}"
        )
    said = done.stdout.decode("utf-8", errors="replace").strip()
    if said == "sent":
        return "sent", ""
    if said == "not running":
        return "not-running", ""
    return "failed", "osascript said " + printable(said[:80])


def refresh_window(
    env: Mapping[str, str],
    out: TextIO,
    err: TextIO,
    run_iterm: Callable[[], int],
    *,
    ask: Callable[[Mapping[str, str]], Tuple[str, str]] = ask_iterm,
) -> None:
    result, why = ask(env)
    if result == "sent":
        out.write(SENT + "\n")
        out.flush()
        return
    if result == "not-running":
        err.write(
            "tidepool: restore: iTerm2 is not running; updating the profiles "
            "with tidepool iterm instead\n"
        )
        last = "open iTerm2 and press the refresh key to open tabs"
    else:
        err.write(
            f"tidepool: restore: could not ask iTerm2 to refresh ({why}); "
            "running tidepool iterm instead\n"
        )
        last = "press the refresh key to open tabs"
    err.flush()
    status = run_iterm()
    out.flush()
    if status not in (0, 1):
        err.write(f"tidepool: restore: tidepool iterm exited with status {status}\n")
    err.write(f"tidepool: restore: {last} for the restored sessions\n")
    err.flush()
