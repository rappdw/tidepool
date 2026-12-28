"""Fake hosts for tests: a fake `ssh`, fake remote homes and a fake local sandy.

Everything lives in a temporary directory. Not a test module.
"""

import json
import os
import shlex
import stat
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FAKE_HOST = HERE / "fake_host.py"
FAKE_OSASCRIPT = HERE / "fake_osascript.py"
FIXTURES = ROOT / "tests" / "fixtures"


def _wrapper(role):
    return "#!/bin/sh\nexec %s %s %s \"$@\"\n" % (
        shlex.quote(sys.executable), shlex.quote(str(FAKE_HOST)), role)


def _write_exec(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class FakeHosts:
    def __init__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.bin_dir = self.root / "bin"
        self.hosts_dir = self.root / "hosts"
        self.home = self.root / "home"
        self.log_path = self.root / "fake.log"
        for d in (self.hosts_dir, self.home):
            d.mkdir()
        _write_exec(self.bin_dir / "ssh", _wrapper("ssh"))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._tmp.cleanup()
        return False

    def add_remote(self, alias, **scenario):
        scenario.setdefault("mode", "scripted")
        (self.hosts_dir / (alias + ".json")).write_text(json.dumps(scenario))

    def add_remote_home(self, alias, with_sandy=True, sandy_scenario=None,
                        sandy_rel=".local/bin/sandy"):
        home = self.root / "homes" / alias
        home.mkdir(parents=True)
        if with_sandy:
            _write_exec(home / sandy_rel, _wrapper("sandy"))
            (self.hosts_dir / (alias + ".sandy.json")).write_text(
                json.dumps(sandy_scenario or {}))
        (self.hosts_dir / (alias + ".json")).write_text(
            json.dumps({"mode": "exec", "home": str(home)}))
        return home

    def add_local_sandy(self, home=None, executable=True, **scenario):
        home = Path(home) if home is not None else self.home
        path = home / ".local" / "bin" / "sandy"
        _write_exec(path, _wrapper("sandy"))
        if not executable:
            path.chmod(0o644)
        (self.hosts_dir / "_local.sandy.json").write_text(json.dumps(scenario))
        return path

    def add_osascript(self, stdout="sent\n", exit=0, sleep=0):
        _write_exec(self.bin_dir / "osascript", "#!/bin/sh\nexec %s %s \"$@\"\n" % (
            shlex.quote(sys.executable), shlex.quote(str(FAKE_OSASCRIPT))))
        (self.hosts_dir / "_osascript.json").write_text(
            json.dumps({"stdout": stdout, "exit": exit, "sleep": sleep}))

    def env(self, **extra):
        env = {
            "PATH": str(self.bin_dir) + os.pathsep + os.environ.get("PATH", ""),
            "HOME": str(self.home),
            "FAKE_LOG": str(self.log_path),
            "FAKE_HOSTS": str(self.hosts_dir),
        }
        for k in ("LANG", "LC_ALL", "SYSTEMROOT"):
            if k in os.environ:
                env[k] = os.environ[k]
        env.update(extra)
        return env

    def log(self):
        if not self.log_path.exists():
            return []
        return [json.loads(line) for line in
                self.log_path.read_text().splitlines() if line.strip()]

    def write_config(self, text):
        path = self.root / "tidepool.conf"
        path.write_text(text)
        return str(path)


def fixture_file(name):
    """Path of a file under tests/fixtures, relative to the repository root."""
    return str(Path("tests") / "fixtures" / name)
