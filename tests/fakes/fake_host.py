"""The fake program behind `ssh` and `sandy` in tests.

Run as `python fake_host.py ROLE ARGS...`, ROLE being `ssh` or `sandy`.
Standard library only; 3.9 syntax.
"""

import json
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def log(record):
    path = os.environ.get("FAKE_LOG")
    if not path:
        return
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        os.write(fd, (json.dumps(record) + "\n").encode("utf-8"))
    finally:
        os.close(fd)


def scripted(scn):
    if scn.get("grandchild_sleep"):
        child = subprocess.Popen(
            [sys.executable, "-c",
             "import time; time.sleep(%r)" % float(scn["grandchild_sleep"])]
        )
        log({"role": "grandchild", "pid": child.pid})
    if scn.get("sleep"):
        time.sleep(float(scn["sleep"]))
    out = b""
    if "stdout_file" in scn:
        with open(os.path.join(ROOT, scn["stdout_file"]), "rb") as f:
            out = f.read()
    elif "stdout" in scn:
        out = scn["stdout"].encode("utf-8")
    err = b""
    if "stderr_file" in scn:
        with open(os.path.join(ROOT, scn["stderr_file"]), "rb") as f:
            err = f.read()
    elif "stderr" in scn:
        err = scn["stderr"].encode("utf-8")
    sys.stdout.buffer.write(out)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(err)
    sys.stderr.buffer.flush()
    if "signal" in scn:
        os.kill(os.getpid(), int(scn["signal"]))
        time.sleep(5)
    return int(scn.get("exit", 0))


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    role, args = argv[1], argv[2:]
    hosts = os.environ.get("FAKE_HOSTS", "")
    if role == "ssh":
        alias, command = args[-2], args[-1]
        log({"role": "ssh", "argv": args, "pid": os.getpid(), "alias": alias,
             "cwd": os.getcwd()})
        path = os.path.join(hosts, alias + ".json")
        if not os.path.exists(path):
            sys.stderr.write(
                "ssh: Could not resolve hostname %s: Name or service not known\n" % alias
            )
            return 255
        scn = load(path)
        if scn.get("mode", "scripted") == "exec":
            home = scn["home"]
            env = {
                "HOME": home,
                "PATH": "/usr/bin:/bin",
                "FAKE_ALIAS": alias,
                "FAKE_LOG": os.environ.get("FAKE_LOG", ""),
                "FAKE_HOSTS": hosts,
            }
            r = subprocess.run(["/bin/sh", "-c", command], cwd=home, env=env)
            return r.returncode
        return scripted(scn)
    if role == "sandy":
        alias = os.environ.get("FAKE_ALIAS")
        log({"role": "sandy", "argv": args, "pid": os.getpid(), "alias": alias,
             "cwd": os.getcwd()})
        path = os.path.join(hosts, (alias or "_local") + ".sandy.json")
        return scripted(load(path))
    sys.stderr.write("fake_host: unknown role %s\n" % role)
    return 99


if __name__ == "__main__":
    sys.exit(main(sys.argv))
