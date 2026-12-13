"""Step 16: a Cmd-clicked document on a remote host is copied, then opened (D33).

The fake ssh (tests.fakes) runs the real /bin/sh on this machine in exec mode,
so the "remote" file system is a temporary folder. No real ssh, open or
osascript runs.
"""

import contextlib
import hashlib
import io
import json
import os
import shlex
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import tidepool.cli
import tidepool.openfile
import tidepool.remotedoc as rd
from tidepool.config import ConfigError
from tests.fakes import FakeHosts
from tests.test_list_cli import pid_gone, run_tidepool

AWKWARD = [
    "a b.docx", "it's.docx", 'q"x.pdf', "$(touch PWNED).docx",
    "`touch PWNED2`.docx", "a;b&c|d.pdf", "back\\slash.pdf", "*.pdf", "\u00e9.docx",
]


class Base(unittest.TestCase):
    def setUp(self):
        self.fh = FakeHosts()
        self.addCleanup(self.fh.__exit__, None, None, None)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ws = self.root / "ws"
        (self.ws / "docs").mkdir(parents=True)
        self.tmpdir = self.root / "tmpdir"
        self.tmpdir.mkdir()
        self.fh.add_remote_home("host-b", with_sandy=False)
        self.cfg = self.fh.write_config("[host host-b]\n\n[host mac]\nlocal = yes\n")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.code_log = self.root / "code.log"
        self.nlog = self.root / "notify.log"
        self.open_log = self.root / "open.log"
        for name, var in (("code", "CODE_LOG"), ("osascript", "NOTIFY_LOG")):
            f = self.bin / name
            f.write_text(
                "#!%s\nimport json, os, sys\n"
                "open(os.environ[%r], 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n"
                % (sys.executable, var))
            f.chmod(f.stat().st_mode | stat.S_IXUSR)
        self.opener = self.root / "opener"
        self.opener.write_text(
            "#!%s\nimport json, os, sys\n"
            "p = sys.argv[1]\n"
            "rec = {'argv': sys.argv[1:], 'mode': oct(os.stat(p).st_mode & 0o777),\n"
            "       'data': open(p, 'rb').read().decode('latin1')}\n"
            "open(os.environ['OPEN_LOG'], 'a').write(json.dumps(rec) + '\\n')\n"
            % sys.executable)
        self.opener.chmod(0o755)

    def write(self, rel, data=None):
        p = self.ws / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(rel.encode("utf-8") if data is None else data)
        return p

    def env(self, **extra):
        kw = dict(TMPDIR=str(self.tmpdir), CODE_LOG=str(self.code_log),
                  NOTIFY_LOG=str(self.nlog), OPEN_LOG=str(self.open_log))
        kw.update(extra)
        e = self.fh.env(**kw)
        e["PATH"] = os.pathsep.join([str(self.fh.bin_dir), str(self.bin), "/usr/bin:/bin"])
        return e

    def sub(self, host, text, *extra, env=None, cfg=None):
        return run_tidepool(["open", "--config", cfg or self.cfg] + list(extra)
                            + ["--", host, str(self.ws), text], env or self.env())

    def run_main(self, text, *extra, host="host-b", timeout=None, env=None, cfg=None):
        argv = ["open", "--config", cfg or self.cfg] + list(extra) + [
            "--", host, str(self.ws), text]
        out, err = io.StringIO(), io.StringIO()
        patches = [mock.patch.dict(os.environ, env or self.env(), clear=True),
                   mock.patch.object(tidepool.openfile, "OPEN_COMMAND", str(self.opener))]
        if timeout is not None:
            patches.append(mock.patch.object(rd, "COPY_TIMEOUT", timeout))
        with contextlib.ExitStack() as st:
            for p in patches:
                st.enter_context(p)
            st.enter_context(contextlib.redirect_stdout(out))
            st.enter_context(contextlib.redirect_stderr(err))
            status = tidepool.cli.main(argv)
        return status, out.getvalue(), err.getvalue()

    def dest(self, path, alias="host-b"):
        h = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:16]
        return self.tmpdir / "tidepool-open" / alias / h / os.path.basename(str(path))

    def opens(self):
        if not self.open_log.exists():
            return []
        return [json.loads(x) for x in self.open_log.read_text().splitlines()]

    def notified(self):
        if not self.nlog.exists():
            return []
        return [json.loads(x)[-1] for x in self.nlog.read_text().splitlines()]

    def code_calls(self):
        if not self.code_log.exists():
            return []
        return [json.loads(x) for x in self.code_log.read_text().splitlines()]

    def leftovers(self):
        return [p for p in (self.tmpdir / "tidepool-open").rglob(".tidepool-copy-*")]


class OpenTest(Base):
    def test_relative_docx_copied_and_opened(self):
        f = self.write("docs/r.docx")
        status, _, err = self.run_main("docs/r.docx")
        self.assertEqual(status, 0, err)
        d = self.dest(f)
        h = hashlib.sha256(str(f).encode()).hexdigest()[:16]
        self.assertEqual(d, self.tmpdir / "tidepool-open" / "host-b" / h / "r.docx")
        self.assertEqual(self.opens(), [{"argv": [str(d)], "mode": "0o444",
                                         "data": "docs/r.docx"}])
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o444)
        for p in (d.parent, d.parent.parent, d.parent.parent.parent):
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o700)
        self.assertEqual(self.leftovers(), [])
        self.assertEqual(self.code_calls(), [])

    def test_absolute_host_path_copied(self):
        f = self.write("docs/abs.docx")
        status, _, err = self.run_main(str(f))
        self.assertEqual(status, 0, err)
        self.assertEqual(self.opens()[0]["data"], "docs/abs.docx")

    def test_mapped_container_path_copied(self):
        f = self.write("out/r.pptx")
        status, _, err = self.run_main("/home/sandy/dev/proj/out/r.pptx:3",
                                       "--container-path=/home/sandy/dev/proj")
        self.assertEqual(status, 0, err)
        self.assertEqual(self.opens()[0]["argv"], [str(self.dest(f))])
        argv = self.fh.log()[-1]["argv"]
        self.assertEqual(shlex.split(argv[-1])[4], str(f))

    def test_three_spellings_one_destination(self):
        f = self.write("out/same.pdf")
        for text, extra in (("out/same.pdf", []), (str(f), []),
                            ("/home/sandy/dev/proj/out/same.pdf",
                             ["--container-path=/home/sandy/dev/proj"])):
            status, _, err = self.run_main(text, *extra)
            self.assertEqual(status, 0, err)
        self.assertEqual({tuple(o["argv"]) for o in self.opens()}, {(str(self.dest(f)),)})
        self.assertEqual(len(self.opens()), 3)


class ArgvTest(Base):
    def test_exact_argv(self):
        f = self.write("docs/it's a.docx")
        status, _, err = self.run_main("docs/it's a.docx")
        self.assertEqual(status, 0, err)
        want = list(rd.COPY_SSH_OPTIONS) + [
            "host-b", "/bin/sh -c " + shlex.quote(rd.REMOTE_SCRIPT)
            + " tidepool-copy " + shlex.quote(str(f)) + " 100000000"]
        self.assertEqual(self.fh.log()[-1]["argv"], want)

    def test_awkward_names(self):
        for name in AWKWARD:
            with self.subTest(name=name):
                f = self.write("docs/" + name)
                dest = rd.copy_document("host-b", str(f), 100, self.env())
                self.assertEqual(Path(dest).read_bytes(), ("docs/" + name).encode("utf-8"))
                last = self.fh.log()[-1]["argv"][-1]
                self.assertEqual(shlex.split(last), [
                    "/bin/sh", "-c", rd.REMOTE_SCRIPT, "tidepool-copy", str(f),
                    "100000000"])
        for where in (self.ws, self.ws / "docs", self.fh.home, self.fh.root / "homes" / "host-b",
                      Path.cwd()):
            self.assertEqual(list(where.glob("PWNED*")), [])

    def test_limit_in_argv(self):
        cfg = self.fh.write_config("[host host-b]\n\n[open]\nmax_document_mb = 2\n")
        self.write("docs/l.docx")
        status, _, err = self.run_main("docs/l.docx", cfg=cfg)
        self.assertEqual(status, 0, err)
        self.assertEqual(shlex.split(self.fh.log()[-1]["argv"][-1])[-1], "2000000")


class UnchangedTest(Base):
    def test_local_document(self):
        f = self.write("docs/Plan.docx")
        r = self.sub("mac", "docs/Plan.docx", "--print")
        self.assertEqual(r.stdout, "/usr/bin/open %s\n" % f)
        self.assertEqual(self.fh.log(), [])

    def test_remote_non_document(self):
        f = self.write("src/x.py")
        r = self.sub("host-b", "src/x.py:4")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.code_calls(), [["--remote", "ssh-remote+host-b", "-g",
                                              "%s:4" % f]])
        self.assertEqual(self.fh.log(), [])

    def test_url(self):
        for host in ("host-b", "mac"):
            r = self.sub(host, "https://example.com/r.docx", "--print")
            self.assertEqual(r.stdout, "/usr/bin/open https://example.com/r.docx\n")
        self.assertEqual(self.fh.log(), [])

    def test_local_missing_document(self):
        r = self.sub("mac", "docs/none.docx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("no such file", r.stderr)
        self.assertEqual(self.fh.log(), [])


class FailTest(Base):
    def assert_failed(self, text, message, *, dest=None, extra_env=None):
        r = self.sub("host-b", text, env=self.env(**(extra_env or {})))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertEqual(r.stderr.strip(), "tidepool: " + message)
        self.assertEqual(self.notified(), [message])
        self.assertEqual(self.code_calls(), [])
        self.assertEqual(self.opens(), [])
        if dest is not None:
            self.assertFalse(dest.exists())
            self.assertEqual(list(dest.parent.iterdir()), [])
        return r

    def test_missing(self):
        f = self.ws / "docs" / "nope.docx"
        self.assert_failed("docs/nope.docx", "open: host-b:%s: no such file" % f,
                           dest=self.dest(f))

    def test_directory(self):
        (self.ws / "d.docx").mkdir()
        f = self.ws / "d.docx"
        self.assert_failed("d.docx", "open: host-b:%s is a folder, not a file" % f,
                           dest=self.dest(f))

    def stale(self, dest):
        dest.parent.mkdir(parents=True)
        dest.write_text("stale")

    def test_unreachable(self):
        self.cfg = self.fh.write_config("[host host-z]\n")
        dest = self.dest(self.ws / "a.docx", alias="host-z")
        self.stale(dest)
        r = self.sub("host-z", "a.docx", cfg=self.cfg)
        self.assertFalse(dest.exists())
        self.assertEqual(list(dest.parent.iterdir()), [])
        self.assertEqual(r.returncode, 1)
        self.assertIn("ssh could not reach host-z (exit 255): ssh: Could not resolve "
                      "hostname host-z", r.stderr)
        self.assertEqual(len(self.notified()), 1)

    def scripted(self, **sc):
        self.fh.add_remote("host-b", **sc)
        f = self.ws / "a.docx"
        return f

    def test_other_exit(self):
        f = self.scripted(exit=1, stderr="boom")
        self.assert_failed("a.docx", "open: copying host-b:%s failed (exit 1): boom" % f,
                           dest=self.dest(f))

    def test_not_regular(self):
        os.symlink("/dev/null", str(self.ws / "n.pdf"))
        f = self.ws / "n.pdf"
        self.assert_failed("n.pdf", "open: host-b:%s is not a regular file" % f,
                           dest=self.dest(f))

    def test_unreadable_exit(self):
        f = self.scripted(exit=6)
        self.assert_failed("a.docx", "open: host-b:%s cannot be read" % f)

    def test_no_size_exit(self):
        f = self.scripted(exit=8)
        self.assert_failed("a.docx", "open: host-b:%s: its size could not be read" % f)

    def test_timeout(self):
        self.fh.add_remote("host-b", sleep=30)
        dest = self.dest(self.ws / "a.docx")
        self.stale(dest)
        t0 = time.time()
        status, _, err = self.run_main("a.docx", timeout=1)
        self.assertEqual(status, 1)
        self.assertLess(time.time() - t0, 10)
        msg = "open: copying host-b:%s did not finish within 1 seconds" % (self.ws / "a.docx")
        self.assertIn(msg, err)
        self.assertEqual(self.notified(), [msg])
        self.assertEqual(self.opens(), [])
        self.assertTrue(pid_gone(self.fh.log()[0]["pid"]))
        self.assertFalse(dest.exists())
        self.assertEqual(list(dest.parent.iterdir()), [])

    def test_too_large_remote_check(self):
        cfg = self.fh.write_config("[host host-b]\n\n[open]\nmax_document_mb = 1\n")
        f = self.write("big.pdf", b"")
        os.truncate(str(f), 1_000_001)
        r = self.sub("host-b", "big.pdf", cfg=cfg)
        msg = ("open: host-b:%s is larger than 1 MB, the limit ([open] "
               "max_document_mb in tidepool.conf)" % f)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(r.stderr.strip(), "tidepool: " + msg)
        self.assertEqual(self.notified(), [msg])
        self.assertFalse(self.dest(f).exists())

    def test_exactly_at_limit(self):
        cfg = self.fh.write_config("[host host-b]\n\n[open]\nmax_document_mb = 1\n")
        f = self.write("ok.pdf", b"")
        os.truncate(str(f), 1_000_000)
        status, _, err = self.run_main("ok.pdf", cfg=cfg)
        self.assertEqual(status, 0, err)
        self.assertEqual(len(self.opens()[0]["data"]), 1_000_000)

    def test_unwritable_destination(self):
        f = self.write("w.docx")
        root = self.tmpdir / "tidepool-open"
        root.mkdir(mode=0o700)
        (root / "host-b").write_text("in the way")
        r = self.sub("host-b", "w.docx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("open: cannot write the copy of host-b:%s to " % f, r.stderr)
        self.assertEqual(len(self.notified()), 1)
        self.assertEqual(self.fh.log(), [])

    def test_root_not_private(self):
        self.write("w.docx")
        target = self.root / "elsewhere"
        target.mkdir()
        os.symlink(str(target), str(self.tmpdir / "tidepool-open"))
        r = self.sub("host-b", "w.docx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not a folder of yours; remove it and try again", r.stderr)
        self.assertEqual(self.fh.log(), [])
        self.assertEqual(list(target.iterdir()), [])

    def test_root_checked_before_cleanup(self):
        self.write("w.docx")
        target = self.root / "elsewhere"
        old = target / "host-a" / "OLD"
        old.mkdir(parents=True)
        (old / "x.pdf").write_text("old")
        age = time.time() - 3 * 86400
        os.utime(str(old), (age, age))
        os.symlink(str(target), str(self.tmpdir / "tidepool-open"))
        r = self.sub("host-b", "w.docx")
        self.assertEqual(r.returncode, 1)
        self.assertIn("is not a folder of yours; remove it and try again", r.stderr)
        self.assertTrue((old / "x.pdf").exists())

    def test_tmpdir_missing(self):
        self.write("w.docx")
        r = self.sub("host-b", "w.docx", env=self.env(TMPDIR=str(self.root / "gone")))
        self.assertEqual(r.returncode, 1)
        self.assertIn("open: cannot write the copy of host-b:", r.stderr)
        self.assertEqual(self.fh.log(), [])


class FetchTest(Base):
    def run_fetch(self, stdout, exit=0, limit=1000, **sc):
        self.fh.add_remote("host-b", stdout=stdout, exit=exit, **sc)
        dest = self.root / "out" / "h" / "f.pdf"
        dest.parent.mkdir(parents=True, exist_ok=True)
        ssh = str(self.fh.bin_dir / "ssh")
        with self.assertRaises(rd.CopyError) as cm:
            rd.fetch([ssh, "host-b", "x"], ssh, str(dest), limit, "host-b:/p/f.pdf",
                     "host-b", self.env())
        self.assertEqual(list(dest.parent.iterdir()), [])
        return cm.exception.message

    def test_header_over_limit(self):
        m = self.run_fetch("tidepool-copy 11\n" + "x" * 11, limit=10)
        self.assertIn("is larger than 0 MB", m)

    def test_stream_over_announced(self):
        m = self.run_fetch("tidepool-copy 3\nabcdef")
        self.assertIn("changed while it was copied", m)
        self.assertIn("expected 3", m)

    def test_stream_short(self):
        m = self.run_fetch("tidepool-copy 9\nabc")
        self.assertIn("got 3 bytes, expected 9", m)

    def test_stream_past_header_within_limit(self):
        m = self.run_fetch("tidepool-copy 4\n" + "x" * 8, limit=5)
        self.assertIn("is larger than", m)

    def test_banner_before_header(self):
        m = self.run_fetch("Welcome\ntidepool-copy 3\nabc")
        self.assertIn("host-b printed something before the file (first bytes: "
                      "Welcome\\ntidepool-copy 3\\nabc)", m)

    def test_empty_stream(self):
        m = self.run_fetch("")
        self.assertEqual(m, "open: host-b sent nothing for /p/f.pdf")

    def test_no_newline_within_64(self):
        m = self.run_fetch("y" * 65)
        self.assertIn("printed something before the file", m)

    def test_success_and_mode(self):
        self.fh.add_remote("host-b", stdout="tidepool-copy 3\nabc")
        dest = self.root / "o.pdf"
        ssh = str(self.fh.bin_dir / "ssh")
        rd.fetch([ssh, "host-b", "x"], ssh, str(dest), 10, "l", "host-b", self.env())
        self.assertEqual(dest.read_bytes(), b"abc")
        self.assertEqual(stat.S_IMODE(dest.stat().st_mode), 0o444)

    def test_rename_fails(self):
        self.fh.add_remote("host-b", stdout="tidepool-copy 3\nabc")
        dest = self.root / "adir"
        dest.mkdir()
        ssh = str(self.fh.bin_dir / "ssh")
        with self.assertRaises(rd.CopyError) as cm:
            rd.fetch([ssh, "host-b", "x"], ssh, str(dest), 10, "host-b:/p", "host-b",
                     self.env())
        self.assertIn("open: cannot write the copy of host-b:/p to", cm.exception.message)
        self.assertTrue(dest.is_dir())
        self.assertEqual(list(self.root.glob(".tidepool-copy-*")), [])
        self.assertEqual(list(dest.iterdir()), [])


class CopyTest(Base):
    def test_reopen_replaces(self):
        f = self.write("r.docx", b"one")
        self.assertEqual(self.run_main("r.docx")[0], 0)
        f.write_bytes(b"two!")
        self.assertEqual(self.run_main("r.docx")[0], 0)
        d = self.dest(f)
        self.assertEqual(d.read_bytes(), b"two!")
        self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o444)
        self.assertEqual(len(list(d.parent.iterdir())), 1)
        self.assertEqual([o["argv"] for o in self.opens()], [[str(d)], [str(d)]])

    def test_failed_reopen_removes_old_copy(self):
        f = self.write("r.docx", b"one")
        self.assertEqual(self.run_main("r.docx")[0], 0)
        self.assertTrue(self.dest(f).exists())
        f.unlink()
        status, _, err = self.run_main("r.docx")
        self.assertEqual(status, 1)
        self.assertIn("no such file", err)
        self.assertFalse(self.dest(f).exists())


class CleanupTest(Base):
    def test_old_removed_fresh_kept(self):
        root = self.tmpdir / "tidepool-open"
        now = time.time()
        for host, h, name, age in (("host-a", "OLDHASH", "x.pdf", 2 * 86400),
                                   ("host-a", "NEWHASH", "y.pdf", 3600)):
            d = root / host / h
            d.mkdir(parents=True)
            (d / name).write_text("x")
            os.utime(str(d), (now - age, now - age))
        (root / "host-b").mkdir()
        stray = root / "host-b" / "stray"
        stray.write_text("s")
        os.utime(str(stray), (now - 2 * 86400,) * 2)
        os.chmod(str(root), 0o700)
        r = self.sub("host-b", "missing.docx")
        self.assertEqual(r.returncode, 1)
        self.assertFalse((root / "host-a" / "OLDHASH").exists())
        self.assertFalse(stray.exists())
        self.assertTrue((root / "host-a" / "NEWHASH" / "y.pdf").exists())

    def test_function_level(self):
        root = self.root / "cp"
        root.mkdir()
        now = time.time()
        old = now - 3 * 86400
        target = self.root / "target"
        target.mkdir()
        (target / "keep").write_text("k")
        os.symlink(str(target), str(root / "toplink"))
        (root / "h1").mkdir()
        os.symlink(str(target), str(root / "h1" / "lnk"))
        os.utime(str(root / "h1" / "lnk"), (old, old), follow_symlinks=False)
        (root / "empty").mkdir()
        (root / "empty" / "gone").mkdir()
        os.utime(str(root / "empty" / "gone"), (old, old))
        n = rd.remove_old_copies(str(root), now)
        self.assertEqual(n, 2)
        self.assertTrue((target / "keep").exists())
        self.assertTrue(os.path.islink(str(root / "toplink")))
        self.assertFalse((root / "h1").exists())
        self.assertFalse((root / "empty").exists())
        self.assertEqual(rd.remove_old_copies(str(self.root / "nonexistent"), now), 0)

    def test_print_does_not_clean(self):
        root = self.tmpdir / "tidepool-open"
        d = root / "host-a" / "OLD"
        d.mkdir(parents=True)
        old = time.time() - 3 * 86400
        os.utime(str(d), (old, old))
        r = self.sub("host-b", "x.docx", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(d.exists())


class PrintTest(Base):
    def test_print_remote_document(self):
        self.write("docs/it's a.docx")
        p = self.ws / "docs" / "it's a.docx"
        r = self.sub("host-b", "docs/it's a.docx", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        self.assertEqual(len(lines), 3)
        ssh = str(self.fh.bin_dir / "ssh")
        self.assertEqual(lines[0], " ".join(
            shlex.quote(w) for w in rd.copy_argv(ssh, "host-b", str(p), 100000000)))
        dest = self.dest(p)
        self.assertEqual(lines[1], "copy to " + shlex.quote(str(dest)))
        self.assertEqual(lines[2], "/usr/bin/open " + shlex.quote(str(dest)))
        self.assertEqual(self.fh.log(), [])
        self.assertEqual(list(self.tmpdir.iterdir()), [])
        self.assertEqual(self.notified(), [])
        self.assertEqual(self.code_calls(), [])

    def test_print_path_with_space(self):
        self.write("docs/my report.docx")
        p = self.ws / "docs" / "my report.docx"
        r = self.sub("host-b", "docs/my report.docx", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = r.stdout.splitlines()
        dest = str(self.dest(p))
        self.assertEqual(lines[1], "copy to " + shlex.quote(dest))
        self.assertEqual(lines[2], "/usr/bin/open " + shlex.quote(dest))
        self.assertEqual(shlex.split(shlex.split(lines[0])[-1])[-2], str(p))
        self.assertEqual(self.fh.log(), [])

    def test_print_without_ssh(self):
        env = self.env()
        env["PATH"] = str(self.bin)
        r = self.sub("host-b", "x.docx", "--print", env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("ssh was not found on PATH", r.stderr)
        self.assertEqual(self.notified(), [])


class ConfigTest(unittest.TestCase):
    def _parse(self, text):
        from tidepool.config import load_config
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.conf")
            Path(p).write_text(text)
            return load_config(p)

    def test_default(self):
        self.assertEqual(self._parse("[host a]\n").max_document_mb, 100)
        self.assertEqual(self._parse("[host a]\n[open]\n").max_document_mb, 100)

    def test_valid(self):
        for raw, want in (("1", 1), ("100", 100), ("1024", 1024), (" 50 ", 50)):
            self.assertEqual(self._parse("[host a]\n[open]\nmax_document_mb = %s\n" % raw)
                             .max_document_mb, want)

    def test_invalid(self):
        for raw in ("0", "1025", "-1", "1.5", "abc", "", "1e3", "+5", "\u0661\u0662"):
            with self.subTest(raw=raw):
                with self.assertRaises(ConfigError) as cm:
                    self._parse("[host a]\n[open]\nmax_document_mb = %s\n" % raw)
                self.assertTrue(str(cm.exception).endswith(
                    ": [open]: max_document_mb must be a whole number of megabytes "
                    "from 1 to 1024, not %r" % raw), str(cm.exception))

    def test_unknown_key(self):
        with self.assertRaises(ConfigError) as cm:
            self._parse("[host a]\n[open]\nmax_mb = 5\n")
        self.assertTrue(str(cm.exception).endswith("[open]: unknown key max_mb"))

    def test_cli_config_error_exit_2(self):
        with FakeHosts() as fh:
            cfg = fh.write_config("[host host-b]\n[open]\nmax_document_mb = 0\n")
            r = run_tidepool(["open", "--config", cfg, "--", "host-b", "/w", "a.docx"],
                             fh.env())
            self.assertEqual(r.returncode, 2)
            self.assertIn("max_document_mb must be a whole number", r.stderr)
            self.assertEqual(fh.log(), [])


class PureTest(unittest.TestCase):
    def test_copies_root(self):
        self.assertEqual(rd.copies_root({"TMPDIR": "/t/"}), "/t/tidepool-open")
        for env in ({}, {"TMPDIR": ""}, {"TMPDIR": "rel/x"}):
            self.assertEqual(rd.copies_root(env), "/tmp/tidepool-open")

    def test_copy_destination(self):
        p = "/home/user/dev/p/r.docx"
        h = hashlib.sha256(p.encode()).hexdigest()[:16]
        self.assertEqual(rd.copy_destination("/r", "host-b", p), "/r/host-b/%s/r.docx" % h)
        rd.copy_destination("/r", "host-b", "/x/\udcff.docx")

    def test_remote_copy_command(self):
        self.assertEqual(
            rd.remote_copy_command("/a/b.docx", 5),
            "/bin/sh -c " + shlex.quote(rd.REMOTE_SCRIPT) + " tidepool-copy /a/b.docx 5")


class ScriptTest(unittest.TestCase):
    def run_cmd(self, path, limit):
        import subprocess
        return subprocess.run(["/bin/sh", "-c", rd.remote_copy_command(str(path), limit)],
                              capture_output=True)

    def test_script_outcomes(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            f = d / "f.pdf"
            f.write_bytes(b"hello")
            r = self.run_cmd(f, 100)
            self.assertEqual((r.returncode, r.stdout), (0, b"tidepool-copy 5\nhello"))
            self.assertEqual(self.run_cmd(f, 4).returncode, 7)
            self.assertEqual(self.run_cmd(d / "nope", 100).returncode, 3)
            self.assertEqual(self.run_cmd(d, 100).returncode, 4)
            self.assertEqual(self.run_cmd("/dev/null", 100).returncode, 5)
            for name in AWKWARD:
                with self.subTest(name=name):
                    g = d / name
                    g.write_bytes(name.encode("utf-8"))
                    r = self.run_cmd(g, 1000)
                    self.assertEqual(r.stdout, b"tidepool-copy %d\n%s" % (
                        len(name.encode("utf-8")), name.encode("utf-8")))
                    self.assertEqual(list(d.glob("PWNED*")), [])
                    self.assertEqual(list(Path.cwd().glob("PWNED*")), [])


if __name__ == "__main__":
    unittest.main()
