"""A fake `tidepool` child for the iTerm2 script's refresh tests.

Run as `python fake_tidepool.py ARGS...`. Standard library only; 3.9 syntax.
Behaviour comes from environment variables: FAKE_TIDEPOOL_LOG (required),
FAKE_TIDEPOOL_WAIT_FOR, FAKE_TIDEPOOL_WAIT_ONLY (wait only when the first
argument is this), FAKE_TIDEPOOL_STDERR, FAKE_TIDEPOOL_SIGNAL,
FAKE_TIDEPOOL_EXIT. It writes no layout unless FAKE_TIDEPOOL_WRITE_LAYOUT (a source
file) and FAKE_TIDEPOOL_LAYOUT_TO (a destination) are both set: after the wait it
copies the source onto the destination atomically. FAKE_TIDEPOOL_STDOUT_FILE (opt-in):
after the wait, copies that file to stdout. Not a test module.
"""

import json
import os
import sys
import time

record = {
    "argv": sys.argv[1:],
    "cwd": os.getcwd(),
    "pid": os.getpid(),
    "pythonpath": os.environ.get("PYTHONPATH"),
    "path": os.environ.get("PATH"),
    "tidepool_path": os.environ.get("TIDEPOOL_PATH"),
    "pythonhome": os.environ.get("PYTHONHOME"),
    "stdin": sys.stdin.read(),
}
fd = os.open(os.environ["FAKE_TIDEPOOL_LOG"], os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
os.write(fd, (json.dumps(record) + "\n").encode("utf-8"))
os.close(fd)

wait_for = os.environ.get("FAKE_TIDEPOOL_WAIT_FOR")
only = os.environ.get("FAKE_TIDEPOOL_WAIT_ONLY")
if wait_for and (not only or sys.argv[1:2] == [only]):
    while not os.path.exists(wait_for):
        time.sleep(0.02)
src = os.environ.get("FAKE_TIDEPOOL_WRITE_LAYOUT")
dest = os.environ.get("FAKE_TIDEPOOL_LAYOUT_TO")
if src and dest:
    with open(src, "rb") as f:
        data = f.read()
    with open(dest + ".tmp", "wb") as f:
        f.write(data)
    os.replace(dest + ".tmp", dest)
out_file = os.environ.get("FAKE_TIDEPOOL_STDOUT_FILE")
if out_file:
    with open(out_file, "rb") as f:
        sys.stdout.buffer.write(f.read())
    sys.stdout.buffer.flush()
text = os.environ.get("FAKE_TIDEPOOL_STDERR")
if text:
    sys.stderr.write(text)
    sys.stderr.flush()
sig = os.environ.get("FAKE_TIDEPOOL_SIGNAL")
if sig:
    os.kill(os.getpid(), int(sig))
    time.sleep(5)
sys.exit(int(os.environ.get("FAKE_TIDEPOOL_EXIT", "0")))
