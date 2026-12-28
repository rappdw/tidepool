"""The fake program behind `ssh` and `sandy` in tests.

Run as `python fake_host.py ROLE ARGS...`, ROLE being `ssh` or `sandy`.
Standard library only; 3.9 syntax.
"""

import json
import os
import shlex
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


def pick(scn, role, alias, hosts):
    """Entry for this invocation of a `sequence` scenario, and its index."""
    seq = scn.get("sequence")
    if seq is None:
        return scn, None
    count = os.path.join(hosts, "%s-%s.count" % (role, alias or "_local"))
    n = 0
    if os.path.exists(count):
        with open(count) as f:
            n = int(f.read().strip() or 0)
    with open(count, "w") as f:
        f.write(str(n + 1))
    entry = seq[min(n, len(seq) - 1)]
    if isinstance(entry, int):
        entry = {"exit": entry}
    return entry, n


def folder_files(path):
    """NAME -> text of every regular file in ``path``; {} when it is missing."""
    files = {}
    if os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            full = os.path.join(path, name)
            if os.path.isfile(full):
                with open(full, "rb") as f:
                    files[name] = f.read().decode("utf-8", "replace")
    return files


def run_scenario(scn, role):
    if "log_dir" in scn:
        log({"role": role, "log_dir": scn["log_dir"],
             "files": folder_files(scn["log_dir"])})
    if "ask" in scn:
        sys.stdout.write(scn["ask"])
        sys.stdout.flush()
        line = b""
        while True:
            b = os.read(0, 1)
            if b in (b"", b"\n"):
                break
            line += b
        log({"role": role, "answer": line.decode("utf-8", "replace")})
    if "write_file" in scn:
        with open(scn["write_file"]["path"], "w", encoding="utf-8") as f:
            f.write(scn["write_file"]["text"])
    if scn.get("log_stdin"):
        data = sys.stdin.buffer.read().decode("utf-8", "replace")
        log({"role": role, "stdin": data})
    return scripted(scn)


def route(scn, args):
    """The first of ``routes`` whose ``args`` begin the sandy arguments, and its
    index; (None, None) when none does."""
    for i, entry in enumerate(scn["routes"]):
        want = entry.get("args", [])
        if args[:len(want)] == want:
            return entry, i
    sys.stderr.write("fake: no route for %s\n" % " ".join(args))
    return None, None


def run_routed(scn, role, alias, hosts, args, record):
    entry, index = route(scn, args)
    if entry is None:
        log(record)
        return 98
    entry, attempt = pick(entry, role, "%s.route%d" % (alias or "_local", index), hosts)
    if attempt is not None:
        record["attempt"] = attempt
    record["route"] = index
    record["t0"] = time.time()
    log(record)
    status = run_scenario(entry, role)
    log({"role": role + "-end", "alias": alias, "route": index, "t1": time.time()})
    return status


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    role, args = argv[1], argv[2:]
    hosts = os.environ.get("FAKE_HOSTS", "")
    if role == "ssh":
        alias, command = args[-2], args[-1]
        record = {"role": "ssh", "argv": args, "pid": os.getpid(), "alias": alias,
                  "cwd": os.getcwd(),
                  "stdin_tty": os.isatty(0)}
        path = os.path.join(hosts, alias + ".json")
        if not os.path.exists(path):
            log(record)
            sys.stderr.write(
                "ssh: Could not resolve hostname %s: Name or service not known\n" % alias
            )
            return 255
        scn = load(path)
        if scn.get("mode", "scripted") == "scripted" and "routes" in scn:
            return run_routed(
                scn, "ssh", alias, hosts, shlex.split(command)[1:], record)
        if scn.get("mode", "scripted") == "scripted":
            scn, attempt = pick(scn, "ssh", alias, hosts)
            if attempt is not None:
                record["attempt"] = attempt
        log(record)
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
        return run_scenario(scn, "ssh")
    if role == "sandy":
        alias = os.environ.get("FAKE_ALIAS")
        path = os.path.join(hosts, (alias or "_local") + ".sandy.json")
        scn = load(path)
        record = {"role": "sandy", "argv": args, "pid": os.getpid(), "alias": alias,
                  "cwd": os.getcwd(),
                  "stdin_tty": os.isatty(0)}
        if "routes" in scn:
            return run_routed(scn, "sandy", alias, hosts, args, record)
        scn, attempt = pick(scn, "sandy", alias, hosts)
        if attempt is not None:
            record["attempt"] = attempt
        log(record)
        return run_scenario(scn, "sandy")
    sys.stderr.write("fake_host: unknown role %s\n" % role)
    return 99


if __name__ == "__main__":
    sys.exit(main(sys.argv))
