"""`tidepool upgrade` (step 17). Nothing here reaches the network: `curl` is a
fake first on PATH, the installer is a fake script except in EndToEndTest and in
every setup, which run the real install.sh against a local source."""

import io
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tidepool
from tidepool import upgrade
from tidepool.upgrade import (
    API_BASE, RAW_BASE, UPDATE_AVAILABLE, UP_TO_DATE, CANNOT_TELL, Installation,
    decide, find_installation, parse_version_file, read_launcher, ref_problem,
    run_upgrade)
from tests.test_install import BASH, ROOT, make_source, make_tarball, q, snapshot

FAKE_CURL = ROOT / "tests" / "fakes" / "fake_curl_map.py"
FAKE_INSTALL = ROOT / "tests" / "fakes" / "fake_install.sh"
SYSTEM_PATH = "/usr/bin:/bin"
MARK = "# tidepool launcher, written by tidepool's install.sh; replaced on update."
PYCODE = "import sys; sys.path.insert(0, sys.argv.pop(1)); print(1)"
SHA1 = "1" * 40
SHA2 = "2" * 40
INSTALLER_URL = RAW_BASE + "/main/install.sh"
VERSION = tidepool.__version__


def commit(ref):
    return "%s/commits/%s" % (API_BASE, ref)


def version_at(ref):
    return "%s/%s/tidepool/__init__.py" % (RAW_BASE, ref)


def init_text(version):
    return '"""x"""\n\n__version__ = "%s"\n' % version


def write_launcher(path, py, lib, mark=MARK):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n%s\nexec %s -I -c %s %s \"$@\"\n"
                    % (mark, q(py), q(PYCODE), q(lib)))
    path.chmod(0o755)
    return path


def lib_and_py(launcher):
    words = shlex.split(Path(launcher).read_text().split("\n")[2])
    return words[1], words[5]


def snap(path):
    return {k: v for k, v in snapshot(path).items() if "__pycache__" not in Path(k).parts}


class World(unittest.TestCase):
    """HOME with a real installation made by the real install.sh."""

    INSTALL = True

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        for n in ("home", "tmp", "cwd", "fakebin", "empty"):
            (self.root / n).mkdir()
        self.home, self.tmp, self.cwd = (self.root / n for n in ("home", "tmp", "cwd"))
        self.fakebin = self.root / "fakebin"
        self.map_file = self.root / "map.json"
        self.curl_log = self.root / "curl.log"
        self.inst_log = self.root / "installer.log"
        self.map_file.write_text("{}")
        curl = self.fakebin / "curl"
        curl.write_text("#!/bin/sh\nexec %s %s \"$@\"\n" % (
            shlex.quote(sys.executable), shlex.quote(str(FAKE_CURL))))
        curl.chmod(0o755)
        self.src = make_source(self.root / "src")
        self.launcher = self.home / ".local" / "bin" / "tidepool"
        self.lib = self.home / ".local" / "share" / "tidepool" / "lib"
        if self.INSTALL:
            self.install()

    def env(self, **extra):
        env = {
            "HOME": str(self.home), "TMPDIR": str(self.tmp),
            "PATH": str(self.fakebin) + os.pathsep + SYSTEM_PATH,
            "FAKE_CURL_LOG": str(self.curl_log), "FAKE_CURL_MAP": str(self.map_file),
            "FAKE_INSTALLER_LOG": str(self.inst_log),
        }
        env.update(extra)
        return {k: v for k, v in env.items() if v is not None}

    def install(self, **extra):
        env = self.env(TIDEPOOL_LOCAL_INSTALL=str(self.src),
                       TIDEPOOL_PYTHON=sys.executable, **extra)
        r = subprocess.run([BASH, str(self.src / "install.sh")], env=env,
                           cwd=str(self.cwd), stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r

    def serve(self, answers):
        self.map_file.write_text(json.dumps(answers))

    def serve_fake_installer(self, ref="main"):
        self.serve({"%s/%s/install.sh" % (RAW_BASE, ref): {"file": str(FAKE_INSTALL)}})

    def run_tp(self, args, command=None, input=None, **extra):
        return subprocess.run(
            [str(command or self.launcher)] + list(args), env=self.env(**extra),
            cwd=str(self.cwd), input=input,
            stdin=None if input is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
            timeout=60)

    def curl_calls(self):
        if not self.curl_log.exists():
            return []
        return [json.loads(l) for l in self.curl_log.read_text().splitlines()]

    def installer_log(self):
        return self.inst_log.read_text().splitlines() if self.inst_log.exists() else []

    def py(self):
        return lib_and_py(self.launcher)[0]


class UpgradeRunTest(World):
    def test_main_by_default(self):
        self.serve_fake_installer()
        r = self.run_tp(["upgrade"], input="y\n", UPGRADE_TEST_EXTRA="kept",
                        TIDEPOOL_LOCAL_INSTALL="/nowhere")
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.curl_calls()
        self.assertEqual(len(calls), 1)
        x = calls[0][4]
        self.assertEqual(calls[0], ["-fsSL", "--max-time", "60", "-o", x, INSTALLER_URL])
        self.assertTrue(x.startswith(str(self.tmp) + os.sep), x)
        self.assertEqual(self.installer_log(), [
            "argc=0", "arg0=" + x, "TIDEPOOL_REF=main", "TIDEPOOL_PYTHON=" + self.py(),
            "TIDEPOOL_INSTALL_DIR=" + str(self.home / ".local" / "bin"),
            "TIDEPOOL_LOCAL_INSTALL=unset", "EXTRA=kept", "stdin=empty"])
        self.assertEqual(r.stdout, "tidepool: upgrade: installing main with %s\n"
                         "fake-installer: out\n" % INSTALLER_URL)
        self.assertEqual(r.stderr, "fake-installer: err\n")
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_exit_status_passed_through(self):
        self.serve_fake_installer()
        for code in (1, 2, 7):
            with self.subTest(code=code):
                r = self.run_tp(["upgrade"], FAKE_INSTALLER_EXIT=str(code))
                self.assertEqual(r.returncode, code)
                self.assertEqual(list(self.tmp.iterdir()), [])

    def test_ref_build(self):
        self.serve_fake_installer("build")
        r = self.run_tp(["upgrade", "--ref", "build"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.curl_calls()[0][-1], RAW_BASE + "/build/install.sh")
        self.assertIn("TIDEPOOL_REF=build", self.installer_log())
        self.assertTrue(r.stdout.startswith(
            "tidepool: upgrade: installing build with %s/build/install.sh\n" % RAW_BASE))

    def test_ref_tag_and_commit(self):
        for ref in ("v0.10.0", SHA1):
            with self.subTest(ref=ref):
                self.inst_log.exists() and self.inst_log.unlink()
                self.serve_fake_installer(ref)
                r = self.run_tp(["upgrade", "--ref", ref])
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(self.curl_calls()[-1][-1],
                                 "%s/%s/install.sh" % (RAW_BASE, ref))
                self.assertIn("TIDEPOOL_REF=" + ref, self.installer_log())


class RefTest(World):
    BAD = ["-x", "/x", "a..b", "..", "a b", "a;b", "a$b", "a`b", "a\nb", "ref?x",
           "\u00e9", ""]

    def test_invalid_refs(self):
        for ref in self.BAD:
            for extra in ([], ["--check"]):
                with self.subTest(ref=ref, extra=extra):
                    r = self.run_tp(["upgrade", "--ref=" + ref] + extra)
                    self.assertEqual(r.returncode, 2, r.stderr)
                    self.assertTrue(r.stderr.startswith(
                        "tidepool: upgrade: --ref must be"), r.stderr)
                    self.assertEqual(r.stdout, "")
                    self.assertFalse(self.curl_log.exists())
                    self.assertFalse(self.inst_log.exists())

    def test_ref_problem_unit(self):
        for ref in ("main", "build", "v0.10.0", "feature/x", "a_b.c-d", SHA1):
            self.assertIsNone(ref_problem(ref), ref)
        for ref in self.BAD:
            self.assertIn("--ref must be", ref_problem(ref) or "", repr(ref))
        self.assertIn("\\x0a", ref_problem("a\nb"))

    def test_argparse_dash(self):
        r = self.run_tp(["upgrade", "--ref", "-x"])
        self.assertEqual(r.returncode, 2)
        self.assertFalse(self.curl_log.exists())


class NotInstalledTest(World):
    INSTALL = False

    def refused(self, r):
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("not an installed copy", r.stderr)
        self.assertIn(upgrade.ONE_LINER, r.stderr)
        self.assertEqual(len(r.stderr.splitlines()), 2)
        self.assertFalse(self.curl_log.exists())
        self.assertFalse(self.inst_log.exists())

    def test_source_tree(self):
        self.install()
        for args in (["upgrade"], ["upgrade", "--check"]):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, "-m", "tidepool"] + args,
                                   env=self.env(), cwd=str(ROOT), stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   universal_newlines=True, timeout=60)
                self.refused(r)
                self.assertEqual(r.stdout, "")

    def test_foreign_launcher(self):
        d = self.root / "elsewhere"
        write_launcher(d / "tidepool", sys.executable, str(self.lib), mark="# not ours")
        err = io.StringIO()
        rc = run_upgrade("main", {"PATH": str(d) + os.pathsep + str(self.fakebin),
                                  "HOME": str(self.home)}, str(self.lib),
                         io.StringIO(), err)
        self.assertEqual(rc, 1)
        self.assertIn("not an installed copy", err.getvalue())
        self.assertFalse(self.curl_log.exists())

    def test_custom_dir_off_path(self):
        custom = self.root / "custom"
        self.install(TIDEPOOL_INSTALL_DIR=str(custom))
        self.serve_fake_installer()
        self.refused(self.run_tp(["upgrade"], command=custom / "tidepool"))
        r = self.run_tp(["upgrade"], command=custom / "tidepool",
                        TIDEPOOL_INSTALL_DIR=str(custom))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("TIDEPOOL_INSTALL_DIR=" + str(custom), self.installer_log())


class FindTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name).resolve()
        self.lib = str(self.root / "lib")
        self.py = str(self.root / "py")

    def launcher(self, name, lib=None):
        return write_launcher(self.root / name / "tidepool", self.py, lib or self.lib)

    def test_order(self):
        envdir, pathdir, home = (self.launcher(n) for n in ("env", "path", "home/.local/bin"))
        environ = {"TIDEPOOL_INSTALL_DIR": str(self.root / "env"),
                   "PATH": str(self.root / "path"), "HOME": str(self.root / "home")}
        self.assertEqual(find_installation(environ, self.lib).launcher, str(envdir))
        del environ["TIDEPOOL_INSTALL_DIR"]
        self.assertEqual(find_installation(environ, self.lib).launcher, str(pathdir))
        del environ["PATH"]
        got = find_installation(environ, self.lib)
        self.assertEqual(got, Installation(str(home), str(home.parent), self.py, self.lib))

    def test_lib_mismatch_skipped(self):
        self.launcher("a", lib=str(self.root / "other"))
        good = self.launcher("b")
        environ = {"PATH": os.pathsep.join(str(self.root / n) for n in "ab")}
        self.assertEqual(find_installation(environ, self.lib).launcher, str(good))

    def test_symlink_resolved(self):
        real = self.launcher("real")
        (self.root / "links").mkdir()
        os.symlink(str(real), str(self.root / "links" / "tidepool"))
        got = find_installation({"PATH": str(self.root / "links")}, self.lib)
        self.assertEqual(got.launcher, str(real))
        self.assertEqual(got.install_dir, str(real.parent))

    def test_quoted_paths(self):
        py = str(self.root / "it's here" / "py")
        lib = str(self.root / "a b'c" / "lib")
        p = write_launcher(self.root / "q" / "tidepool", py, lib)
        self.assertEqual(read_launcher(str(p)), (py, lib))

    def test_malformed(self):
        d = self.root / "m"
        d.mkdir()
        good = ["#!/bin/sh", MARK]
        line = "exec %s -I -c %s %s \"$@\"" % (q(self.py), q(PYCODE), q(self.lib))
        cases = {
            "no line 3": "\n".join(good) + "\n",
            "six words": "\n".join(good + ["exec %s -I -c %s \"$@\"" % (q(self.py), q(PYCODE))]),
            "no exec": "\n".join(good + [line[len("exec "):]]),
            "relative py": "\n".join(good + [line.replace(q(self.py), "py")]),
            "relative lib": "\n".join(good + [line.replace(q(self.lib), "lib")]),
            "bad quote": "\n".join(good + ["exec 'x"]),
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                (d / name).write_text(text)
                self.assertIsNone(read_launcher(str(d / name)))
        (d / "folder").mkdir()
        (d / "unreadable").write_text("\n".join(good + [line]))
        (d / "unreadable").chmod(0)
        (d / "binary").write_bytes(b"\xff\xfe\n\xff\n\xff\n")
        for name in ("folder", "binary", "missing"):
            with self.subTest(case=name):
                self.assertIsNone(read_launcher(str(d / name)))
        if os.geteuid() != 0:
            self.assertIsNone(read_launcher(str(d / "unreadable")))
        (d / "link").symlink_to(d / "unreadable")
        self.assertIsNone(read_launcher(str(d / "link")))

    def test_symlink_to_valid_launcher_refused(self):
        real = self.launcher("real")
        self.assertEqual(read_launcher(str(real)), (self.py, self.lib))
        link = self.root / "link"
        link.symlink_to(real)
        self.assertIsNone(read_launcher(str(link)))

    def test_relative_and_empty_path_entries_skipped(self):
        self.launcher("rel")
        cwd = os.getcwd()
        os.chdir(str(self.root))
        self.addCleanup(os.chdir, cwd)
        self.assertEqual(upgrade.launcher_candidates(
            {"PATH": os.pathsep.join(["", "rel", str(self.root / "x")])}),
            [str(self.root / "x" / "tidepool")])
        self.assertIsNone(find_installation({"PATH": "rel:", "TIDEPOOL_INSTALL_DIR": "rel"},
                                            self.lib))

    def test_realpath_comparison(self):
        self.launcher("a")
        os.symlink(str(self.root), str(self.root / "linked"))
        got = find_installation({"PATH": str(self.root / "a")},
                                str(self.root / "linked" / "lib"))
        self.assertIsNotNone(got)

    def test_candidates_dedupe(self):
        env = {"TIDEPOOL_INSTALL_DIR": "/a", "PATH": "/a:/a/:/b", "HOME": "/a"}
        self.assertEqual(upgrade.launcher_candidates(env),
                         ["/a/tidepool", "/b/tidepool", "/a/.local/bin/tidepool"])


class DownloadFailTest(World):
    def check(self, answer):
        self.serve({INSTALLER_URL: answer})
        before = snap(self.home)
        r = self.run_tp(["upgrade"])
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertFalse(self.inst_log.exists())
        self.assertEqual(snap(self.home), before)
        self.assertEqual(list(self.tmp.iterdir()), [])
        return r

    def test_curl_fails(self):
        r = self.check({"exit": 22, "stderr": "curl: (22) boom 404"})
        self.assertEqual(r.stderr, "tidepool: upgrade: could not download %s "
                         "(curl exit 22): curl: (22) boom 404\n" % INSTALLER_URL)

    def test_empty(self):
        r = self.check({"text": ""})
        self.assertEqual(r.stderr, "tidepool: upgrade: %s was empty; nothing was "
                         "installed\n" % INSTALLER_URL)

    def test_not_a_script(self):
        r = self.check({"text": "<html>captive</html>"})
        self.assertIn("is not the installer (it starts with: <html>", r.stderr)
        self.assertIn("nothing was installed", r.stderr)

    def test_no_curl(self):
        before = snap(self.home)
        r = self.run_tp(["upgrade"], PATH=str(self.root / "empty"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr, "tidepool: upgrade: curl was not found on PATH; "
                         "it is needed to download the installer\n")
        self.assertEqual(snap(self.home), before)
        self.assertFalse(self.inst_log.exists())


class FakePopen:
    waits = []
    calls = []

    def __init__(self, argv, **kw):
        FakePopen.calls.append(("init", argv, kw))
        self.pending = list(FakePopen.waits)

    def wait(self):
        item = self.pending.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def kill(self):
        FakePopen.calls.append(("kill",))

    def terminate(self):
        FakePopen.calls.append(("terminate",))

    def send_signal(self, sig):
        FakePopen.calls.append(("signal",))


class Shim:
    """The subprocess module, with Popen replaced (run() keeps the real one)."""
    Popen = FakePopen

    def __getattr__(self, name):
        return getattr(subprocess, name)


class InterruptTest(World):
    def run_it(self, waits):
        self.serve_fake_installer()
        FakePopen.waits, FakePopen.calls = waits, []
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(upgrade, "subprocess", Shim()), \
                mock.patch.dict(os.environ, self.env()), \
                mock.patch.object(tempfile, "tempdir", str(self.tmp)):
            rc = run_upgrade("main", self.env(), str(self.lib), out, err)
        return rc

    def test_keyboard_interrupt_waits(self):
        self.assertEqual(self.run_it([KeyboardInterrupt(), 130]), 130)
        self.assertEqual([c[0] for c in FakePopen.calls], ["init"])
        self.assertEqual(FakePopen.calls[0][1], [BASH, FakePopen.calls[0][1][1]])
        self.assertEqual(list(self.tmp.iterdir()), [])

    def test_signal_status(self):
        self.assertEqual(self.run_it([-15]), 143)


class EndToEndTest(World):
    def test_real_installer_updates_in_place(self):
        new = make_source(self.root / "new")
        init = new / "tidepool" / "__init__.py"
        init.write_text(init.read_text().replace(VERSION, "9.9.9"))
        tarball = make_tarball(new, self.root / "new.tar.gz", commit="0123456" + "a" * 33)
        self.serve({INSTALLER_URL: {"file": str(ROOT / "install.sh")},
                    "https://github.com/rappdw/tidepool/archive/main.tar.gz":
                        {"file": str(tarball)}})
        before = lib_and_py(self.launcher)
        r = self.run_tp(["upgrade"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("tidepool: updated tidepool 9.9.9+0123456 at %s\n" % self.launcher,
                      r.stdout)
        v = self.run_tp(["--version"])
        self.assertEqual(v.stdout, "tidepool 9.9.9+0123456\n")
        self.assertEqual(lib_and_py(self.launcher), before)
        self.assertEqual(list(self.tmp.iterdir()), [])


class CheckTest(World):
    def setUp(self):
        super().setUp()
        self.before = None

    def set_build(self, label):
        (self.lib / "tidepool" / "_build").write_text(label + "\n")

    def installed(self):
        return self.run_tp(["--version"]).stdout.split(" ", 1)[1].strip()

    def check(self, answers, stdout, status, args=(), calls=None):
        self.serve(answers)
        before = snap(self.home)
        r = self.run_tp(["upgrade", "--check"] + list(args))
        self.assertEqual(r.stdout, stdout, r.stderr)
        self.assertEqual(r.returncode, status, r.stderr)
        self.assertEqual(r.stderr, "")
        got = self.curl_calls()
        self.assertTrue(all("-o" not in c for c in got))
        if calls is not None:
            self.assertEqual([c[-1] for c in got], calls)
        self.assertEqual(snap(self.home), before)
        self.assertEqual(list(self.tmp.iterdir()), [])
        self.curl_log.unlink()

    def head(self, ref="main", sha=SHA1, version=VERSION, installed=None):
        return "installed: tidepool %s\navailable: tidepool %s at %s (commit %s)\n" % (
            installed or VERSION, version, ref, sha[:7])

    def test_release_up_to_date(self):
        self.check({commit("main"): {"text": SHA1 + "\n"},
                    version_at(SHA1): {"text": init_text(VERSION)},
                    commit("v" + VERSION): {"text": SHA1}},
                   self.head() + "up to date\n", 0,
                   calls=[commit("main"), version_at(SHA1), commit("v" + VERSION)])

    def test_release_behind(self):
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": init_text(VERSION)},
                    commit("v" + VERSION): {"text": SHA2}},
                   self.head() + "update available; run: tidepool upgrade\n", 10)

    def test_release_lookup_failed(self):
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": init_text(VERSION)}},
                   self.head() + "cannot tell whether an upgrade would change anything: "
                   "the commit of the release tag v%s could not be looked up\n" % VERSION, 1)

    def test_newer_version(self):
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": init_text("9.9.9")}},
                   self.head(version="9.9.9") + "update available; run: tidepool upgrade\n",
                   10, calls=[commit("main"), version_at(SHA1)])

    def test_label_matches(self):
        self.set_build("0123456")
        sha = "0123456" + "b" * 33
        self.check({commit("main"): {"text": sha}, version_at(sha): {"text": init_text(VERSION)}},
                   self.head(sha=sha, installed=VERSION + "+0123456") + "up to date\n", 0,
                   calls=[commit("main"), version_at(sha)])

    def test_label_differs(self):
        self.set_build("0123456")
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": init_text(VERSION)}},
                   self.head(installed=VERSION + "+0123456")
                   + "update available; run: tidepool upgrade\n", 10)

    def test_dirty(self):
        self.set_build("0123456.dirty")
        sha = "0123456" + "b" * 33
        self.check({commit("main"): {"text": sha}, version_at(sha): {"text": init_text(VERSION)}},
                   self.head(sha=sha, installed=VERSION + "+0123456.dirty")
                   + "update available; run: tidepool upgrade\n", 10)

    def test_commit_unknown_same_version(self):
        self.check({version_at("main"): {"text": init_text(VERSION)}},
                   "installed: tidepool %s\navailable: tidepool %s at main (commit unknown)\n"
                   "cannot tell whether an upgrade would change anything: the commit main "
                   "points to could not be looked up\n" % (VERSION, VERSION), 1,
                   calls=[commit("main"), version_at("main")])

    def test_commit_unknown_other_version(self):
        self.check({version_at("main"): {"text": init_text("9.9.9")}},
                   "installed: tidepool %s\navailable: tidepool 9.9.9 at main (commit unknown)\n"
                   "update available; run: tidepool upgrade\n" % VERSION, 10)

    def test_version_unreadable(self):
        self.check({commit("main"): {"text": SHA1}},
                   "installed: tidepool %s\navailable: unknown at main (the version at main "
                   "could not be downloaded (curl exit 22))\ncannot tell whether an upgrade "
                   "would change anything: the version at main could not be downloaded "
                   "(curl exit 22)\n" % VERSION, 1)
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": "x = 1\n"}},
                   "installed: tidepool %s\navailable: unknown at main (tidepool/__init__.py "
                   "at main has no readable __version__)\ncannot tell whether an upgrade "
                   "would change anything: tidepool/__init__.py at main has no readable "
                   "__version__\n" % VERSION, 1)

    def test_commit_lookup_not_a_sha(self):
        page = "<html>portal</html>"
        self.check({commit("main"): {"text": page},
                    version_at("main"): {"text": init_text(VERSION)}},
                   "installed: tidepool %s\navailable: tidepool %s at main (commit unknown)\n"
                   "cannot tell whether an upgrade would change anything: the commit main "
                   "points to could not be looked up\n" % (VERSION, VERSION), 1,
                   calls=[commit("main"), version_at("main")])

    def test_release_tag_ref(self):
        tag = "v" + VERSION
        self.check({commit(tag): {"text": SHA1}, version_at(SHA1): {"text": init_text(VERSION)}},
                   self.head(ref=tag) + "up to date\n", 0, args=["--ref", tag],
                   calls=[commit(tag), version_at(SHA1)])

    def test_ref_shown_in_hint(self):
        self.check({commit("build"): {"text": SHA1}, version_at(SHA1): {"text": init_text("9.9.9")}},
                   self.head(ref="build", version="9.9.9")
                   + "update available; run: tidepool upgrade --ref build\n", 10,
                   args=["--ref", "build"])

    def test_check_without_curl(self):
        r = self.run_tp(["upgrade", "--check"], PATH=str(self.root / "empty"))
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stdout, "")
        self.assertEqual(r.stderr, "tidepool: upgrade: curl was not found on PATH; it is "
                         "needed to look up the available version\n")

    def test_check_does_not_run_served_file(self):
        marker = self.root / "marker"
        text = 'open(%r, "w")\n__version__ = "9.9.9"\n' % str(marker)
        self.check({commit("main"): {"text": SHA1}, version_at(SHA1): {"text": text}},
                   self.head(version="9.9.9") + "update available; run: tidepool upgrade\n", 10)
        self.assertFalse(marker.exists())


class ParseTest(unittest.TestCase):
    def test_not_executed(self):
        with tempfile.TemporaryDirectory() as d:
            marker = os.path.join(d, "m")
            src = 'import os\nopen(%r, "w")\n__version__ = "1.2.3"\n' % marker
            self.assertEqual(parse_version_file(src.encode()), "1.2.3")
            self.assertFalse(os.path.exists(marker))

    def test_values(self):
        cases = [
            (b'__version__ = "1.0.0"\n__version__ = "2.0.0"\n', "2.0.0"),
            (b'__version__: str = "1.2.3"\n', None),
            (b"__version__ = 1\n", None),
            (b'__version__ = "1.2"\n', None),
            (b'__version__ = "1.2.3-rc"\n', None),
            (b"\xff\xfe = 1\n", None),
            (b"def (:\n", None),
            (b'\x00__version__ = "1.2.3"\n', None),
            (b"#" * 65537, None),
            (b'__version__ = "1.2.3"\n' + b"#" * (65537 - 22), None),
            (b'__version__ = "1.2.3"\n' + b"#" * (65536 - 22), "1.2.3"),
        ]
        for data, want in cases:
            with self.subTest(data=data[:30]):
                self.assertEqual(parse_version_file(data), want)


class DecideTest(unittest.TestCase):
    def run_decide(self, installed, ref, available, commit_, rel=None):
        calls = []

        def release(tag):
            calls.append(tag)
            return rel
        return decide(installed, ref, available, commit_, release)[0], calls

    def test_rules(self):
        cases = [
            # (installed, ref, V, C, release commit) -> status, calls
            (("1.0.0", "main", None, SHA1), CANNOT_TELL, []),
            (("1.0.0", "main", "1.1.0", None), UPDATE_AVAILABLE, []),
            (("1.1.0", "main", "1.0.0", None), UPDATE_AVAILABLE, []),
            (("1.0.0+0123456.dirty", "main", "1.0.0", SHA1), UPDATE_AVAILABLE, []),
            (("1.0.0+0123456", "main", "1.0.0", None), CANNOT_TELL, []),
            (("1.0.0+0123456.dirty", "main", "1.0.0", None), UPDATE_AVAILABLE, []),
            (("1.0.0+1111111", "main", "1.0.0", SHA1), UP_TO_DATE, []),
            (("1.0.0+0123456", "main", "1.0.0", SHA1), UPDATE_AVAILABLE, []),
            (("1.0.0", "v1.0.0", "1.0.0", None), UP_TO_DATE, []),
            (("1.0.0", "main", "1.0.0", None), CANNOT_TELL, []),
            (("1.0.0", "main", "1.0.0", SHA1, SHA1), UP_TO_DATE, ["v1.0.0"]),
            (("1.0.0", "main", "1.0.0", SHA1, SHA2), UPDATE_AVAILABLE, ["v1.0.0"]),
            (("1.0.0", "main", "1.0.0", SHA1, None), CANNOT_TELL, ["v1.0.0"]),
        ]
        for args, want, want_calls in cases:
            with self.subTest(args=args):
                status, calls = self.run_decide(*args)
                self.assertEqual((status, calls), (want, want_calls))

    def test_reasons_name_the_lookup(self):
        _, reason = decide("1.0.0", "main", "1.0.0", SHA1, lambda t: None)
        self.assertEqual(reason, "the commit of the release tag v1.0.0 could not be looked up")
        _, reason = decide("1.0.0", "build", "1.0.0", None, lambda t: None)
        self.assertEqual(reason, "the commit build points to could not be looked up")


class EnvTest(unittest.TestCase):
    def test_installer_env(self):
        inst = Installation("/h/bin/tidepool", "/h/bin", "/usr/bin/py", "/h/lib")
        env = upgrade.installer_env({"A": "1", "TIDEPOOL_LOCAL_INSTALL": "/x",
                                     "TIDEPOOL_REF": "old"}, inst, "build")
        self.assertEqual(env, {"A": "1", "TIDEPOOL_REF": "build",
                               "TIDEPOOL_PYTHON": "/usr/bin/py",
                               "TIDEPOOL_INSTALL_DIR": "/h/bin"})


if __name__ == "__main__":
    unittest.main()
