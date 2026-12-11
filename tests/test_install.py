"""The installer (install.sh), run for real with /bin/bash.

Everything happens in a temporary folder: HOME, TMPDIR, the working folder, a
copy of the source and fake `curl`/`python3` executables. No network.
"""

import io
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from tests.fakes import FakeHosts, fixture_file

ROOT = Path(__file__).resolve().parent.parent
BASH = "/bin/bash" if os.path.exists("/bin/bash") else shutil.which("bash")
FAKE_CURL = ROOT / "tests" / "fakes" / "fake_curl.py"
SYSTEM_PATH = "/usr/bin:/bin"
ALLOWED_TOOLS = ["cat", "chmod", "cmp", "cp", "find", "gzip", "mkdir", "mktemp", "mv",
                 "rm", "sed", "tar"]
MARK = "# tidepool launcher, written by tidepool's install.sh; replaced on update."
URL = "https://github.com/rappdw/tidepool/archive/%s.tar.gz"
ONE_LINER = ("import sys; sys.path.insert(0, sys.argv.pop(1)); "
             "from tidepool.cli import main; raise SystemExit(main())")


def q(text):
    return "'" + text.replace("'", "'\\''") + "'"


def write_exec(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


def make_source(dest):
    dest = Path(dest)
    (dest / "tidepool").mkdir(parents=True)
    shutil.copy(str(ROOT / "install.sh"), str(dest / "install.sh"))
    for p in sorted((ROOT / "tidepool").glob("*.py")):
        shutil.copy(str(p), str(dest / "tidepool" / p.name))
    return dest


def make_tarball(src, out, commit=None):
    """A GitHub-style archive; ``commit`` goes in the pax global header's
    comment, as `git archive` (and so GitHub) puts it."""
    kw = {} if commit is None else {
        "format": tarfile.PAX_FORMAT, "pax_headers": {"comment": commit}}
    with tarfile.open(str(out), "w:gz", **kw) as tar:
        for p in sorted(Path(src).rglob("*")):
            if "__pycache__" in p.parts:
                continue
            tar.add(str(p), arcname="tidepool-main/" + str(p.relative_to(src)),
                    recursive=False)
    return out


def tree(path):
    path = Path(path)
    out = set()
    for dirpath, dirnames, filenames in os.walk(str(path)):
        for n in filenames + [d for d in dirnames
                              if os.path.islink(os.path.join(dirpath, d))]:
            out.add(os.path.relpath(os.path.join(dirpath, n), str(path)))
    return out


def tree_no_pyc(path):
    return {p for p in tree(path) if "__pycache__" not in Path(p).parts}


def snapshot(path):
    out = {}
    for rel in tree(path):
        full = os.path.join(str(path), rel)
        st = os.lstat(full)
        data = b"" if os.path.islink(full) else Path(full).read_bytes()
        out[rel] = (data, st.st_mode, st.st_mtime_ns)
    return out


class Case(unittest.TestCase):
    """A temporary world: home/, tmp/, cwd/, src/, bin/."""

    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self.root = Path(self._td.name)
        for n in ("home", "tmp", "cwd", "bin"):
            (self.root / n).mkdir()
        self.home = self.root / "home"
        self.tmp = self.root / "tmp"
        self.cwd = self.root / "cwd"
        self.bin = self.root / "bin"
        self.src = make_source(self.root / "src")
        self.curl_log = self.root / "curl.log"
        write_exec(self.bin / "curl", "#!/bin/sh\nexec %s %s \"$@\"\n" % (
            shlex.quote(sys.executable), shlex.quote(str(FAKE_CURL))))
        self.tarball = make_tarball(self.src, self.root / "main.tar.gz")
        self.iterm = self.home / "Library" / "Application Support" / "iTerm2"
        self.autolaunch = self.iterm / "Scripts" / "AutoLaunch" / "tidepool_tabs.py"

    def make_iterm(self):
        self.iterm.mkdir(parents=True)

    def env(self, local=True, python=True, **extra):
        env = {
            "HOME": str(self.home), "TMPDIR": str(self.tmp),
            "PATH": str(self.bin) + os.pathsep + SYSTEM_PATH,
            "FAKE_CURL_LOG": str(self.curl_log),
            "FAKE_CURL_BODY": str(self.tarball),
        }
        for k in ("LANG", "LC_ALL"):
            if k in os.environ:
                env[k] = os.environ[k]
        if python:
            env["TIDEPOOL_PYTHON"] = sys.executable
        if local:
            env["TIDEPOOL_LOCAL_INSTALL"] = str(self.src)
        env.update(extra)
        return {k: v for k, v in env.items() if v is not None}

    def run_install(self, args=(), piped=False, **kw):
        env = self.env(**kw)
        cmd = [BASH] if piped else [BASH, str(self.src / "install.sh")]
        cmd += list(args)
        return self._run(cmd, env, piped)

    def _run(self, cmd, env, piped):
        kwargs = dict(env=env, cwd=str(self.cwd), stdout=subprocess.PIPE,
                      stderr=subprocess.PIPE, timeout=60,
                      universal_newlines=True)
        if piped:
            kwargs["input"] = (self.src / "install.sh").read_text()
        else:
            kwargs["stdin"] = subprocess.DEVNULL
        return subprocess.run(cmd, **kwargs)

    def curl_calls(self):
        if not self.curl_log.exists():
            return []
        return [json.loads(l) for l in self.curl_log.read_text().splitlines()]

    def bin_path(self, home=None):
        return (home or self.home) / ".local" / "bin" / "tidepool"

    def ok(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def version_of(self, command, **kw):
        return subprocess.run([str(command), "--version"], cwd=str(self.cwd),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=60,
                              stdin=subprocess.DEVNULL, **kw)

    def assert_nothing_written(self):
        self.assertEqual(tree(self.home), set())
        self.assertEqual(list(self.tmp.iterdir()), [])


class InstallTest(Case):
    def check_installed(self, r):
        self.ok(r)
        b = self.bin_path()
        self.assertEqual(stat.S_IMODE(b.stat().st_mode), 0o755)
        lib = self.home / ".local" / "share" / "tidepool" / "lib"
        expected = ["#!/bin/sh", MARK,
                    "exec %s -I -c '%s' %s \"$@\"" % (
                        q(sys.executable), ONE_LINER, q(str(lib)))]
        self.assertEqual(b.read_text().split("\n"), expected + [""])
        pkg = lib / "tidepool"
        self.assertEqual({p.name for p in pkg.glob("*.py")},
                         {p.name for p in (ROOT / "tidepool").glob("*.py")})
        for p in (ROOT / "tidepool").glob("*.py"):
            self.assertEqual((pkg / p.name).read_bytes(), p.read_bytes())
        v = self.version_of(b)
        self.assertEqual((v.stdout, v.returncode), ("tidepool 0.10.0\n", 0))

    def test_local_install_creates_command(self):
        r = self.run_install()
        self.check_installed(r)
        self.assertIn("tidepool: using Python ", r.stdout)
        self.assertIn("tidepool: installed tidepool 0.10.0 at %s\n" % self.bin_path(),
                      r.stdout)
        self.assertEqual(self.curl_calls(), [])

    def test_installed_command_lists_hosts(self):
        self.ok(self.run_install())
        with FakeHosts() as fh:
            fh.add_remote("host-a",
                          stdout_file=fixture_file("print-state/light-two-sessions.json"))
            cfg = fh.write_config("[host host-a]\n")
            env = fh.env()
            installed = subprocess.run(
                [str(self.bin_path()), "list", "--json", "--config", cfg],
                env=env, cwd=str(self.cwd), capture_output=True, text=True,
                timeout=60)
            checkout = subprocess.run(
                [sys.executable, "-m", "tidepool", "list", "--json", "--config", cfg],
                env=env, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        a, b = json.loads(installed.stdout), json.loads(checkout.stdout)
        a.pop("generated_at"), b.pop("generated_at")
        self.assertEqual(a, b)
        self.assertTrue(a["sessions"])

    def test_download_install_from_main(self):
        r = self.run_install(local=False, piped=True)
        self.check_installed(r)
        calls = self.curl_calls()
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][:2], ["-fsSL", "-o"])
        self.assertTrue(calls[0][2].startswith(str(self.tmp) + os.sep), calls[0])
        self.assertEqual(calls[0][3:], [URL % "main"])
        self.assertIn("tidepool: installing from %s\n" % (URL % "main"), r.stdout)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_ref_selects_archive(self):
        r = self.run_install(local=False, TIDEPOOL_REF="build")
        self.ok(r)
        self.assertEqual(self.curl_calls()[0][3], URL % "build")


class UpdateTest(Case):
    def test_second_run_updates(self):
        self.make_iterm()
        self.ok(self.run_install())
        first = {p: d for p, d in snapshot(self.home).items()
                 if "__pycache__" not in Path(p).parts}
        r = self.ok(self.run_install())
        self.assertIn("tidepool: updated tidepool 0.10.0 at %s\n" % self.bin_path(),
                      r.stdout)
        self.assertIn("tidepool: the iTerm2 script at %s is up to date\n"
                      % self.autolaunch, r.stdout)
        second = {p: d for p, d in snapshot(self.home).items()
                  if "__pycache__" not in Path(p).parts}
        self.assertEqual(set(first), set(second))
        for p in first:
            self.assertEqual(first[p][:2], second[p][:2], p)

    def test_update_replaces_package(self):
        self.make_iterm()
        (self.src / "tidepool" / "_probe.py").write_text("X = 1\n")
        self.ok(self.run_install())
        lib = self.home / ".local" / "share" / "tidepool" / "lib" / "tidepool"
        self.assertTrue((lib / "_probe.py").exists())
        (self.src / "tidepool" / "_probe.py").unlink()
        init = self.src / "tidepool" / "__init__.py"
        init.write_text(init.read_text().replace("0.10.0", "9.9.9"))
        tabs = self.src / "tidepool" / "iterm_tabs.py"
        tabs.write_text(tabs.read_text() + "\n# changed\n")
        r = self.ok(self.run_install())
        self.assertFalse((lib / "_probe.py").exists())
        self.assertEqual(self.version_of(self.bin_path()).stdout, "tidepool 9.9.9\n")
        self.assertIn("tidepool: updated tidepool 9.9.9 at", r.stdout)
        self.assertIn("tidepool: updated the iTerm2 script at %s; restart it" %
                      self.autolaunch, r.stdout)
        self.assertEqual(self.autolaunch.read_bytes(), tabs.read_bytes())

    def test_leftovers_are_cleared(self):
        share = self.home / ".local" / "share" / "tidepool"
        for n in (".lib-new.123", ".lib-old.456"):
            (share / n).mkdir(parents=True)
            (share / n / "x").write_text("x")
        self.ok(self.run_install())
        self.assertEqual(sorted(p.name for p in share.iterdir()), ["lib"])


class PlacesTest(Case):
    def test_writes_only_documented_paths(self):
        self.make_iterm()
        (self.home / "keep.txt").write_text("keep")
        before = snapshot(self.home)
        src_before = snapshot(self.src)
        self.ok(self.run_install())
        allowed = (".local/bin/tidepool", ".local/share/tidepool/",
                   "Library/Application Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py")
        for p in tree(self.home) - set(before):
            self.assertTrue(p.startswith(allowed), p)
        self.assertEqual(snapshot(self.home).get("keep.txt"), before["keep.txt"])
        self.assertEqual(snapshot(self.src), src_before)
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_no_iterm_no_library(self):
        r = self.ok(self.run_install())
        self.assertFalse((self.home / "Library").exists())
        self.assertIn("tidepool: iTerm2 not found (no %s); the iTerm2 script was "
                      "not installed. Start iTerm2 once, then run the installer "
                      "again\n" % self.iterm, r.stdout)

    def test_custom_install_dir(self):
        d = self.root / "elsewhere" / "bin"
        self.ok(self.run_install(TIDEPOOL_INSTALL_DIR=str(d)))
        self.assertTrue((d / "tidepool").exists())
        self.assertFalse((self.home / ".local" / "bin").exists())
        self.assertEqual(self.version_of(d / "tidepool").stdout, "tidepool 0.10.0\n")

    def test_failure_cleans_tmp(self):
        r = self.run_install(local=False, FAKE_CURL_EXIT="22")
        self.assertEqual(r.returncode, 1)
        self.assert_nothing_written()


class ConfigTest(Case):
    def test_no_config_not_created(self):
        r = self.ok(self.run_install())
        self.assertFalse((self.home / ".sandy").exists())
        self.assertIn("tidepool: next: put your hosts in %s (how: "
                      "https://github.com/rappdw/tidepool/blob/main/README.md"
                      "#configure)\n"
                      % (self.home / ".sandy" / "tidepool.conf"), r.stdout)

    def test_no_config_link_follows_ref(self):
        r = self.ok(self.run_install(local=False, TIDEPOOL_REF="build"))
        self.assertIn("(how: https://github.com/rappdw/tidepool/blob/build/"
                      "README.md#configure)\n", r.stdout)

    def test_existing_config_untouched(self):
        conf = self.home / ".sandy" / "tidepool.conf"
        conf.parent.mkdir()
        conf.write_text("host-a\n")
        conf.chmod(0o600)
        before = snapshot(self.home / ".sandy")
        r = self.ok(self.run_install())
        self.assertEqual(snapshot(self.home / ".sandy"), before)
        self.assertIn("tidepool: config: %s exists; left as it is\n" % conf, r.stdout)

    def test_sandy_home_respected(self):
        sh = self.root / "sh"
        sh.mkdir()
        conf = sh / "tidepool.conf"
        conf.write_text("host-a\n")
        before = snapshot(sh)
        r = self.ok(self.run_install(SANDY_HOME=str(sh)))
        self.assertIn("tidepool: config: %s exists; left as it is\n" % conf, r.stdout)
        self.assertFalse((self.home / ".sandy").exists())
        self.assertEqual(snapshot(sh), before)

    def test_empty_sandy_home_is_unset(self):
        r = self.ok(self.run_install(SANDY_HOME=""))
        self.assertIn("put your hosts in %s (how:" %
                      (self.home / ".sandy" / "tidepool.conf"), r.stdout)


class PythonTest(Case):
    def fake_python(self, name, body):
        return write_exec(self.root / name / "python3", "#!/bin/sh\n" + body)

    def old(self):
        return self.fake_python("old", "echo 3.8.18\n")

    def test_old_python_refused(self):
        py = self.old()
        r = self.run_install(local=False, python=False,
                             PATH=str(py.parent) + os.pathsep + str(self.bin)
                             + os.pathsep + SYSTEM_PATH)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr,
                         "tidepool: error: tidepool needs Python 3.9 or later; %s is "
                         "3.8.18. Install a newer python3, or set TIDEPOOL_PYTHON "
                         "to one\n" % py)
        self.assert_nothing_written()
        self.assertEqual(self.curl_calls(), [])

    def test_old_python_via_setting(self):
        py = self.old()
        r = self.run_install(local=False, TIDEPOOL_PYTHON=str(py))
        self.assertEqual(r.returncode, 1)
        self.assertIn("is 3.8.18. Install a newer python3", r.stderr)
        self.assert_nothing_written()
        self.assertEqual(self.curl_calls(), [])

    def test_python_not_found(self):
        r = self.run_install(TIDEPOOL_PYTHON=str(self.root / "nope" / "python3"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "tidepool: error: %s not found; tidepool needs "
                         "Python 3.9 or later. On a Mac, install the Command Line "
                         "Tools: xcode-select --install\n"
                         % (self.root / "nope" / "python3"))
        self.assert_nothing_written()

    def test_python_that_fails(self):
        py = self.fake_python(
            "broken", "echo 'xcrun: error: invalid active developer path' >&2\nexit 1\n")
        r = self.run_install(TIDEPOOL_PYTHON=str(py))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(
            r.stderr,
            "tidepool: error: %s did not run (exit 1); on a Mac, install the Command "
            "Line Tools: xcode-select --install\nxcrun: error: invalid active "
            "developer path\n" % py)
        self.assert_nothing_written()

    def test_python_without_version(self):
        py = self.fake_python("silent", "exit 0\n")
        r = self.run_install(TIDEPOOL_PYTHON=str(py))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "tidepool: error: %s did not report its version\n" % py)
        self.assert_nothing_written()

    def test_python_found_on_path_is_recorded(self):
        py = self.fake_python("good", "exec %s \"$@\"\n" % shlex.quote(sys.executable))
        r = self.ok(self.run_install(python=False,
                                     PATH=str(py.parent) + os.pathsep + str(self.bin)
                                     + os.pathsep + SYSTEM_PATH))
        self.assertIn("at %s\n" % py, r.stdout)
        line = self.bin_path().read_text().split("\n")[2]
        self.assertTrue(line.startswith("exec %s -I -c" % q(str(py))), line)
        self.assertEqual(self.version_of(self.bin_path()).stdout, "tidepool 0.10.0\n")


SHA = "0123456789abcdef0123456789abcdef01234567"
OTHER_SHA = "fedcba9876543210fedcba9876543210fedcba98"
API = "https://api.github.com/repos/rappdw/tidepool/commits/v0.10.0"


class BuildTest(Case):
    """--version carries the installed commit when it is not the release's."""

    def build_file(self):
        return self.home / ".local" / "share" / "tidepool" / "lib" / "tidepool" / "_build"

    def install_commit(self, commit, **kw):
        self.tarball = make_tarball(self.src, self.root / "c.tar.gz", commit=commit)
        return self.ok(self.run_install(local=False, **kw))

    def installed_version(self):
        v = self.version_of(self.bin_path())
        self.assertEqual(v.returncode, 0, v.stderr)
        return v.stdout

    def test_download_beyond_release_shows_commit(self):
        r = self.install_commit(SHA, FAKE_CURL_SHA=OTHER_SHA)
        self.assertEqual(self.installed_version(), "tidepool 0.10.0+0123456\n")
        self.assertIn("tidepool: installed tidepool 0.10.0+0123456 at %s\n"
                      % self.bin_path(), r.stdout)
        calls = self.curl_calls()
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1], ["-fsS", "--max-time", "10", "-H",
                                    "Accept: application/vnd.github.sha", API])
        self.assertEqual(self.build_file().read_text(), "0123456\n")
        self.assertEqual(stat.S_IMODE(self.build_file().stat().st_mode), 0o644)
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_lookup_failure_still_shows_commit(self):
        self.install_commit(SHA)
        self.assertEqual(self.installed_version(), "tidepool 0.10.0+0123456\n")

    def test_release_commit_shows_plain_version(self):
        self.install_commit(SHA, FAKE_CURL_SHA=SHA)
        self.assertEqual(self.installed_version(), "tidepool 0.10.0\n")
        self.assertFalse(self.build_file().exists())

    def test_release_tag_ref_needs_no_lookup(self):
        self.install_commit(SHA, TIDEPOOL_REF="v0.10.0")
        self.assertEqual(self.installed_version(), "tidepool 0.10.0\n")
        self.assertEqual(len(self.curl_calls()), 1)

    def test_archive_without_valid_commit_shows_plain_version(self):
        for commit in (None, "not-a-commit", SHA[:39], SHA.upper()):
            with self.subTest(commit=commit):
                self.curl_log.unlink() if self.curl_log.exists() else None
                self.install_commit(commit, FAKE_CURL_SHA=OTHER_SHA)
                self.assertEqual(self.installed_version(), "tidepool 0.10.0\n")
                self.assertEqual(len(self.curl_calls()), 1)
                self.assertFalse(self.build_file().exists())

    def test_update_to_release_removes_commit(self):
        self.install_commit(SHA)
        self.assertEqual(self.installed_version(), "tidepool 0.10.0+0123456\n")
        self.install_commit(SHA, FAKE_CURL_SHA=SHA)
        self.assertEqual(self.installed_version(), "tidepool 0.10.0\n")
        self.assertFalse(self.build_file().exists())


@unittest.skipIf(shutil.which("git") is None, "git is not installed")
class LocalBuildTest(Case):
    """A local install from a git clone records HEAD."""

    def git(self, *args):
        env = dict(os.environ, HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1")
        r = subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false",
             "-c", "init.defaultBranch=main", "-C", str(self.src)] + list(args),
            env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        self.head = self.git("rev-parse", "HEAD")

    def version(self):
        self.ok(self.run_install())
        return self.version_of(self.bin_path()).stdout

    def test_clean_clone_shows_head(self):
        self.assertEqual(self.version(), "tidepool 0.10.0+%s\n" % self.head[:7])
        self.assertEqual(self.curl_calls(), [])

    def test_changed_clone_is_marked_dirty(self):
        p = self.src / "tidepool" / "listing.py"
        p.write_text(p.read_text() + "\n# changed\n")
        self.assertEqual(self.version(), "tidepool 0.10.0+%s.dirty\n" % self.head[:7])

    def test_release_tag_shows_plain_version(self):
        self.git("tag", "v0.10.0")
        self.assertEqual(self.version(), "tidepool 0.10.0\n")

    def test_folder_inside_another_clone_is_not_recorded(self):
        outer = self.src
        self.src = make_source(outer / "inner")
        self.assertEqual(self.version(), "tidepool 0.10.0\n")


class ToolsTest(Case):
    def only_dir(self, python_body):
        only = self.root / "only"
        only.mkdir()
        write_exec(only / "curl", (self.bin / "curl").read_text())
        write_exec(only / "python3", "#!/bin/sh\n" + python_body)
        for tool in ALLOWED_TOOLS:
            found = shutil.which(tool)
            self.assertIsNotNone(found, tool)
            os.symlink(found, str(only / tool))
        return only

    def test_error_path_with_only_allowed_tools(self):
        only = self.only_dir(
            "echo 'xcrun: error: invalid active developer path' >&2\nexit 1\n")
        r = self.run_install(local=False, python=False, piped=True, PATH=str(only))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(
            r.stderr,
            "tidepool: error: %s did not run (exit 1); on a Mac, install the Command "
            "Line Tools: xcode-select --install\nxcrun: error: invalid active "
            "developer path\n" % (only / "python3"))
        self.assert_nothing_written()

    def test_runs_with_only_allowed_tools(self):
        only = self.only_dir("exec %s \"$@\"\n" % shlex.quote(sys.executable))
        r = self.ok(self.run_install(local=False, python=False, piped=True,
                                     PATH=str(only)))
        self.assertEqual(self.version_of(self.bin_path()).stdout, "tidepool 0.10.0\n")
        self.assertIn("installed tidepool", r.stdout)


class StaticTest(unittest.TestCase):
    PATTERNS = [r"declare -A", r"local -[An]", r"declare -n", r"\bmapfile\b",
                r"\breadarray\b", r"\$\{[A-Za-z_][A-Za-z0-9_]*(,,?|\^\^?)\}",
                r"@Q\}", r"\|&", r"&>>", r";;&", r";&", r"\bcoproc\b", r"\[\[ -v",
                r"globstar", r"wait -n", r"EPOCH", r"=~", r"\[@\]", r"\[\*\]",
                r"=\("]

    def test_no_bash4_syntax(self):
        found = []
        for n, line in enumerate((ROOT / "install.sh").read_text().splitlines(), 1):
            for pat in self.PATTERNS:
                if re.search(pat, line):
                    found.append("line %d: %s" % (n, pat))
        self.assertEqual(found, [])

    def test_bash_parses(self):
        r = subprocess.run([BASH, "-n", str(ROOT / "install.sh")],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))

    def test_no_pgrep(self):
        self.assertNotIn("pgrep", (ROOT / "install.sh").read_text())


class PipeTest(Case):
    def test_last_line_calls_main(self):
        lines = (ROOT / "install.sh").read_text().splitlines()
        nonblank = [l for l in lines if l.strip()]
        self.assertEqual(nonblank[-1], 'main "$@"')
        for l in nonblank[:-1]:
            if l.startswith("#") or l[0] in " \t":
                continue
            self.assertTrue(l == "}" or re.match(r"^[a-z_]+\(\) \{$", l), l)
        first = nonblank[0]
        self.assertTrue(first.startswith("#!"))

    def test_truncated_script_runs_nothing(self):
        text = (ROOT / "install.sh").read_text()
        last_start = text.rindex('main "$@"')
        offsets = set()
        pos = 0
        for line in text[:last_start].splitlines(True):
            pos += len(line.encode())
            offsets.add(pos)
        data = text.encode()
        offsets.update(range(0, len(text[:last_start].encode()), 7))
        env = self.env(local=False)
        for off in sorted(offsets):
            if off >= len(text[:last_start].encode()):
                continue
            subprocess.run([BASH], input=data[:off], env=env, cwd=str(self.cwd),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=60)
        self.assertEqual(tree(self.home), set())
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.assertEqual(self.curl_calls(), [])


class SafetyTest(Case):
    def test_foreign_command_refused(self):
        b = write_exec(self.bin_path(), "#!/bin/sh\necho mine\n")
        before = snapshot(self.home)
        r = self.run_install()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "tidepool: error: %s exists and was not written by "
                         "this installer; move it away, or set TIDEPOOL_INSTALL_DIR\n" % b)
        self.assertEqual(snapshot(self.home), before)
        self.assertFalse((self.home / ".local" / "share").exists())

    def test_symlink_refused(self):
        target = self.root / "real-tidepool"
        write_exec(target, "#!/bin/sh\n" + MARK + "\n")
        self.bin_path().parent.mkdir(parents=True)
        os.symlink(str(target), str(self.bin_path()))
        r = self.run_install()
        self.assertEqual(r.returncode, 1)
        self.assertIn("was not written by this installer", r.stderr)
        self.assertTrue(os.path.islink(str(self.bin_path())))
        self.assertFalse((self.home / ".local" / "share").exists())
        self.assertEqual(target.read_text(), "#!/bin/sh\n" + MARK + "\n")


class SettingsTest(Case):
    def refused(self, r, message, code=1):
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertEqual(r.stderr, "tidepool: error: %s\n" % message)
        self.assert_nothing_written()
        self.assertEqual(self.curl_calls(), [])

    def test_arguments_refused(self):
        r = self.run_install(args=["--help"])
        self.refused(r, "install.sh takes no arguments; its settings are environment "
                     "variables (see the README)", 2)

    def test_bad_ref(self):
        for ref in ("-x", "../x", "a b", "/x"):
            r = self.run_install(local=False, TIDEPOOL_REF=ref)
            self.refused(r, "TIDEPOOL_REF must be a branch, tag or commit name")

    def test_local_and_ref_conflict(self):
        self.refused(self.run_install(TIDEPOOL_REF="main"),
                     "set TIDEPOOL_LOCAL_INSTALL or TIDEPOOL_REF, not both")

    def test_relative_install_dir(self):
        self.refused(self.run_install(TIDEPOOL_INSTALL_DIR="bin"),
                     "TIDEPOOL_INSTALL_DIR must be an absolute path")

    def test_relative_home(self):
        self.refused(self.run_install(HOME="home"), "HOME is not an absolute path")

    def test_newline_in_install_dir(self):
        self.refused(self.run_install(TIDEPOOL_INSTALL_DIR="/a\nb"),
                     "TIDEPOOL_INSTALL_DIR contains a newline")

    def test_missing_local_folder(self):
        missing = self.root / "nope"
        self.refused(self.run_install(TIDEPOOL_LOCAL_INSTALL=str(missing)),
                     "TIDEPOOL_LOCAL_INSTALL: %s is not a folder" % missing)

    def test_not_a_tidepool_source(self):
        (self.src / "tidepool" / "iterm_tabs.py").unlink()
        self.refused(self.run_install(),
                     "%s is not a tidepool source (no tidepool/iterm_tabs.py)"
                     % self.src)

    def test_download_failure(self):
        r = self.run_install(local=False, FAKE_CURL_EXIT="22")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(
            r.stderr.splitlines(),
            ["curl: (22) The requested URL returned error: 404",
             "tidepool: error: could not download %s (curl exit 22)" % (URL % "main")])
        self.assert_nothing_written()

    def test_bad_tarball(self):
        self.tarball.write_bytes(b"not a tarball")
        r = self.run_install(local=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("tidepool: error: could not unpack %s" % (URL % "main"), r.stderr)
        self.assert_nothing_written()


class QuotingTest(Case):
    def test_home_with_space_and_quote(self):
        self.home = self.root / "home dir's"
        self.home.mkdir()
        self.iterm = self.home / "Library" / "Application Support" / "iTerm2"
        self.autolaunch = self.iterm / "Scripts" / "AutoLaunch" / "tidepool_tabs.py"
        self.make_iterm()
        self.ok(self.run_install())
        self.assertEqual(self.version_of(self.bin_path()).stdout, "tidepool 0.10.0\n")
        self.assertEqual(self.autolaunch.read_bytes(),
                         (ROOT / "tidepool" / "iterm_tabs.py").read_bytes())

    def test_cwd_checkout_does_not_shadow(self):
        self.ok(self.run_install())
        evil = self.root / "evil"
        (evil / "tidepool").mkdir(parents=True)
        (evil / "tidepool" / "__init__.py").write_text("raise SystemExit('shadowed')\n")
        for kwargs in ({"cwd": str(evil)},
                       {"cwd": str(self.cwd), "env": {"PYTHONPATH": str(evil)}}):
            r = subprocess.run([str(self.bin_path()), "--version"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               universal_newlines=True, timeout=60,
                               stdin=subprocess.DEVNULL, **kwargs)
            self.assertEqual((r.stdout, r.returncode), ("tidepool 0.10.0\n", 0),
                             r.stderr)

    def test_failed_smoke_keeps_old_install(self):
        self.ok(self.run_install())
        before = {p: d[:2] for p, d in snapshot(self.home).items()
                  if "__pycache__" not in Path(p).parts}
        cli = self.src / "tidepool" / "cli.py"
        cli.write_text("raise RuntimeError('boom')\n")
        r = self.run_install()
        self.assertEqual(r.returncode, 1)
        self.assertIn("tidepool: error: the new tidepool did not run with %s; "
                      "nothing was changed\n" % sys.executable, r.stderr)
        self.assertIn("boom", r.stderr)
        after = {p: d[:2] for p, d in snapshot(self.home).items()
                 if "__pycache__" not in Path(p).parts}
        self.assertEqual(before, after)
        self.assertEqual(self.version_of(self.bin_path()).stdout, "tidepool 0.10.0\n")
        self.assertEqual(list(self.tmp.iterdir()), [])


class ItermTest(Case):
    def test_script_installed(self):
        self.make_iterm()
        r = self.ok(self.run_install())
        self.assertEqual(self.autolaunch.read_bytes(),
                         (ROOT / "tidepool" / "iterm_tabs.py").read_bytes())
        self.assertEqual(stat.S_IMODE(self.autolaunch.stat().st_mode), 0o644)
        self.assertIn("tidepool: installed the iTerm2 script at %s; start it from "
                      "Scripts > AutoLaunch in iTerm2, or restart iTerm2\n"
                      % self.autolaunch, r.stdout)
        self.assertEqual([p.name for p in self.autolaunch.parent.iterdir()],
                         ["tidepool_tabs.py"])

    def test_old_copy_warned(self):
        self.make_iterm()
        old = self.iterm / "Scripts" / "tidepool_tabs.py"
        old.parent.mkdir(parents=True)
        old.write_text("old\n")
        before = snapshot(old.parent)["tidepool_tabs.py"]
        r = self.ok(self.run_install())
        self.assertIn("tidepool: warning: an older copy of the iTerm2 script is at "
                      "%s; remove it (two copies clash over tidepool_refresh())\n"
                      % old, r.stderr)
        self.assertEqual(snapshot(old.parent)["tidepool_tabs.py"], before)


class PathTest(Case):
    def test_note_when_not_on_path(self):
        r = self.ok(self.run_install())
        d = self.home / ".local" / "bin"
        self.assertIn("tidepool: note: %s is not on your PATH; add this line to your "
                      "shell's start-up file (~/.zshrc for zsh): export PATH=\"%s:$PATH\"\n"
                      % (d, d), r.stdout)

    def test_no_note_when_on_path(self):
        d = self.home / ".local" / "bin"
        r = self.ok(self.run_install(PATH=str(d) + os.pathsep + str(self.bin)
                                     + os.pathsep + SYSTEM_PATH))
        self.assertNotIn("is not on your PATH", r.stdout)
        self.assertEqual(r.stderr, "")

    def test_shadow_warning(self):
        other = write_exec(self.root / "first" / "tidepool", "#!/bin/sh\necho other\n")
        d = self.home / ".local" / "bin"
        r = self.ok(self.run_install(PATH=str(other.parent) + os.pathsep + str(d)
                                     + os.pathsep + str(self.bin) + os.pathsep
                                     + SYSTEM_PATH))
        self.assertIn("tidepool: warning: another tidepool comes first on your PATH: %s\n"
                      % other, r.stderr)


if __name__ == "__main__":
    unittest.main()
