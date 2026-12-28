"""The user documentation is tested: README examples run, its commands parse, and the
Mac check list is complete and well formed.

Fakes: the fake `ssh` and local sandy of tests/fakes, in a temporary HOME, serve the
invented fixtures in tests/fixtures/readme. The real `tidepool` CLI, argument parser and
config loader are exercised. The Mac checks themselves cannot run here.
"""

import contextlib
import io
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tidepool.cli import build_parser
from tidepool.config import load_config

from tests.fakes import FakeHosts

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
MAC_CHECKS = ROOT / "docs" / "MAC-CHECKS.md"
FIXTURES = ROOT / "tests" / "fixtures" / "readme"

SANDY_OPTIONS = {"--attach", "--workspace", "--print-state", "--print-version",
                 "--start", "--stop", "--update-sessions"}

# Every Mac check of the earlier steps, by source token:
#   01.7, 02.7, 03.7.N, 04.7.N, 05.7: steps/01..05 section 7 ("For Dan" / checks);
#   06.Mn: steps/06 section 7.2; 07.Kn: steps/07 section 7.2; 08.In: steps/08 section 7.1;
#   10.Sn: steps/10 section 7.2; 11.Gn: steps/11 section 7.2; 12.Wn: steps/12 section 7.3;
#   15.Mn: steps/15 section 6.4; 16.Mn: steps/16 section 6.4;
#   17.Mn: steps/17 section 6.4; 18.Mn: steps/18 section 6.4;
#   19.Mn: steps/19 section 6.4; 20.Mn: steps/20 section 6.4;
#   21.Mn: steps/21 section 6.4; 22.Mn: steps/22 section 6.4;
#   D23: docs/DESIGN.md D23 and section 5 item 5; Q6, Q9: section 5 items 6 and 9.
REQUIRED = (
    ["01.7", "02.7", "05.7", "D23", "Q6", "Q9"]
    + ["03.7.%d" % i for i in range(1, 6)]
    + ["04.7.%d" % i for i in range(1, 7)]
    + ["06.M%d" % i for i in range(1, 10)]
    + ["07.K%d" % i for i in range(1, 9)]
    + ["08.I%d" % i for i in range(1, 8)]
    + ["10.S%d" % i for i in range(1, 8)]
    + ["11.G%d" % i for i in range(1, 5)]
    + ["12.W1", "12.W2"]
    + ["13.Q1", "13.Q2"]
    + ["14.M1", "14.M2", "14.M3", "14.M4"]
    + ["15.M1", "15.M2"]
    + ["16.M1", "16.M2"]
    + ["17.M1", "17.M2"]
    + ["18.M%d" % i for i in range(1, 7)]
    + ["19.M%d" % i for i in range(1, 7)]
    + ["20.M%d" % i for i in range(1, 6)]
    + ["21.M%d" % i for i in range(1, 4)]
    + ["22.M%d" % i for i in range(1, 8)]
)


def read(path):
    return path.read_text(encoding="utf-8")


def fences(text):
    """(info, lines, first_line_number) of every fenced block."""
    out = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        if stripped.startswith("```"):
            indent = len(lines[i]) - len(stripped)
            info = stripped[3:].strip()
            body = []
            start = i + 2
            i += 1
            while i < len(lines) and lines[i].strip() != "```":
                body.append(lines[i][indent:] if lines[i][:indent].strip() == ""
                            else lines[i])
                i += 1
            out.append((info, body, start))
        i += 1
    return out


def prose_lines(text):
    """(line number, text) of the lines outside fences."""
    out = []
    infence = False
    for n, line in enumerate(text.split("\n"), 1):
        if line.lstrip().startswith("```"):
            infence = not infence
            continue
        if not infence:
            out.append((n, line))
    return out


def inline_spans(text):
    spans = []
    for n, line in prose_lines(text):
        for m in re.finditer(r"`([^`]+)`", line):
            spans.append((n, m.group(1)))
    return spans


def console_commands(text):
    """[(command, expected output text)] from the `console` blocks, in order."""
    out = []
    for info, body, start in fences(text):
        if info != "console":
            continue
        cur = None
        for line in body:
            if line.startswith("$ "):
                cur = [line[2:], []]
                out.append(cur)
            elif cur is not None:
                cur[1].append(line)
            else:
                raise AssertionError("console block line %d has output before a command"
                                     % start)
    return [(c, ("\n".join(o) + "\n") if o else "") for c, o in out]


def option_strings():
    parser = build_parser()
    subs = {}
    for action in parser._actions:
        if action.__class__.__name__ == "_SubParsersAction":
            subs = dict(action.choices)
    top = set(parser._option_string_actions)
    per = {name: set(p._option_string_actions) for name, p in subs.items()}
    return top, per


def command_words(line):
    """Words after the program of a command line, or None if it is not one."""
    line = line.strip()
    if line.startswith("$ "):
        line = line[2:]
    words = shlex.shlex(line, posix=True, punctuation_chars=True)
    words.whitespace_split = True
    toks = list(words)
    while toks and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]):
        toks = toks[1:]
    if toks and toks[0] == "time":
        toks = toks[1:]
    if toks[:1] == ["tidepool"]:
        toks = toks[1:]
    elif toks[:3] == ["python3", "-m", "tidepool"]:
        toks = toks[3:]
    else:
        return None
    for i, t in enumerate(toks):
        if re.fullmatch(r"[|&;<>()]+", t):
            toks = toks[:i]
            break
    return toks


class ReadmeExamplesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(README)
        cls.examples = console_commands(cls.text)

    def test_console_commands_are_tidepool(self):
        self.assertTrue(self.examples)
        for cmd, _ in self.examples:
            self.assertTrue(cmd == "tidepool" or cmd.startswith("tidepool "), cmd)

    def test_examples_cover_every_command(self):
        cmds = [c for c, _ in self.examples]
        self.assertIn("tidepool list", cmds)
        self.assertIn("tidepool list --display-name slug", cmds)
        self.assertIn("tidepool iterm", cmds)
        self.assertIn("tidepool --version", cmds)
        self.assertTrue(any(c.startswith("tidepool attach --placeholder") for c in cmds))
        listed = [o for c, o in self.examples if c == "tidepool list"][0]
        self.assertIn("will displace it (the last attach wins)", listed)

    def test_console_examples_match_output(self):
        with FakeHosts() as fh:
            for alias in ("host-a", "host-b"):
                fh.add_remote(alias, stdout_file="tests/fixtures/readme/%s.json" % alias)
            fh.add_local_sandy(stdout_file="tests/fixtures/readme/mac.json")
            conf = fh.home / ".sandy" / "tidepool.conf"
            conf.parent.mkdir(parents=True)
            shutil.copyfile(str(FIXTURES / "tidepool.conf"), str(conf))
            env = fh.env(TZ="UTC")
            for cmd, expected in self.examples:
                with self.subTest(command=cmd):
                    argv = shlex.split(cmd)
                    self.assertEqual(argv[0], "tidepool")
                    r = subprocess.run(
                        [sys.executable, "-m", "tidepool"] + argv[1:], cwd=str(ROOT),
                        env=env, stdin=subprocess.DEVNULL, capture_output=True,
                        text=True, timeout=60)
                    actual = (r.stdout + r.stderr).replace(str(fh.home), "/Users/user")
                    self.assertEqual(r.returncode, 0, actual)
                    self.assertEqual(actual, expected,
                                     "README shows:\n%s\nactual:\n%s" % (expected, actual))

    def test_example_config_is_the_fixture(self):
        want = read(FIXTURES / "tidepool.conf")
        blocks = ["\n".join(b) + "\n" for info, b, _ in fences(self.text) if info == "ini"]
        self.assertEqual(blocks.count(want), 1)

    def test_times_note(self):
        self.assertIn("local time", self.text)
        self.assertIn("UTC", self.text)


class ReadmeCommandsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(README)

    def parse(self, words):
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                build_parser().parse_args(words)
        except SystemExit as e:
            if e.code not in (0, None):
                return err.getvalue() or "exit %r" % (e.code,)
            if e.code == 0 and not ({"--help", "-h", "--version"} & set(words)):
                return "exited 0 unexpectedly"
        return None

    def test_command_lines_parse(self):
        checked = 0
        for path in (README, MAC_CHECKS):
            for info, body, start in fences(read(path)):
                if info not in ("sh", "console"):
                    continue
                for k, line in enumerate(body):
                    if info == "console" and not line.startswith("$ "):
                        continue
                    words = command_words(line)
                    if words is None:
                        continue
                    checked += 1
                    problem = self.parse(words)
                    self.assertIsNone(problem, "%s:%d: %s: %s" % (
                        path.name, start + k, line, problem))
        self.assertGreater(checked, 10)

    def test_inline_commands_name_real_options(self):
        top, per = option_strings()
        n = 0
        for line_no, span in inline_spans(self.text):
            if not span.startswith("tidepool "):
                continue
            n += 1
            words = span.split()[1:]
            sub = None
            for w in words:
                if not w.startswith(("-", "[", "{", ".")) and w.isidentifier():
                    sub = w
                    break
            if sub is not None:
                self.assertIn(sub, per, "README:%d: %s: not a subcommand" % (line_no, span))
            allowed = per[sub] if sub else top
            for opt in re.findall(r"--[a-z][a-z-]*", span):
                self.assertIn(opt, allowed, "README:%d: %s" % (line_no, span))
        self.assertGreater(n, 3)

    def test_option_spans_are_real(self):
        top, per = option_strings()
        every = set(top).union(*per.values()) | SANDY_OPTIONS
        n = 0
        for line_no, span in inline_spans(self.text):
            if not span.startswith("--"):
                continue
            n += 1
            opt = re.match(r"--[A-Za-z0-9-]+", span).group(0)
            self.assertIn(opt, every, "README:%d: %s" % (line_no, span))
        self.assertGreater(n, 3)

    def test_ini_blocks_load(self):
        n = 0
        for info, body, start in fences(self.text):
            if info != "ini":
                continue
            n += 1
            text = "\n".join(body) + "\n"
            if "[host " not in text:
                text += "\n[host host-x]\n"
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / "tidepool.conf"
                path.write_text(text)
                try:
                    load_config(str(path))
                except Exception as e:  # report which block
                    self.fail("README ini block at line %d: %s" % (start, e))
        self.assertGreaterEqual(n, 2)

    def test_environment_names_exist(self):
        source = read(ROOT / "install.sh")
        for p in (ROOT / "tidepool").rglob("*.py"):
            source += read(p)
        for name in set(re.findall(r"TIDEPOOL_[A-Z_]+", self.text)):
            self.assertIn(name, source, name)


class ReadmeContentTest(unittest.TestCase):
    def test_last_attach_wins_stated(self):
        text = read(README)
        headings = [l for l in text.split("\n") if l.startswith("#")]
        self.assertTrue(any("last attach wins" in h.lower() for h in headings), headings)
        paragraphs, cur = [], []
        for _, line in prose_lines(text):
            if line.strip():
                cur.append(line)
            elif cur:
                paragraphs.append(" ".join(cur))
                cur = []
        if cur:
            paragraphs.append(" ".join(cur))
        self.assertTrue(any("last attach wins" in p.lower() and "displace" in p.lower()
                            for p in paragraphs))


class TroubleshootingTest(unittest.TestCase):
    def test_named_kinds_and_messages_exist_in_the_code(self):
        text = read(README)
        section = text.split("\n## Troubleshooting", 1)[1].split("\n## ", 1)[0]
        source = "".join(read(p) for p in (ROOT / "tidepool").rglob("*.py"))
        source = re.sub(r'"\s*\n\s*f?"', "", source)  # adjacent string literals
        kinds = set(re.findall(r'(?:kind = |_err\(\s*host,\s*)"([a-z-]+)"', source))
        named = [m.group(1) for m in re.finditer(r"^- `([a-z]+(?:-[a-z]+)*)`", section, re.M)]
        self.assertGreaterEqual(len(named), 6)
        for kind in named:
            self.assertIn(kind, kinds, kind)
        for fragment in ("no answer within", "starting:", "ssh could not reach the host (exit 255)",
                         "sandy not found at", "sandy exited with status",
                         "Docker is not reachable on this host; its sessions are unknown",
                         "tidepool supports schema_version"):
            self.assertIn(fragment, section, fragment)
            self.assertIn(fragment, source, fragment)


def check_sections(text):
    """[(id, title, lines)] for each `### ID. Title` section."""
    out = []
    cur = None
    for line in text.split("\n"):
        if line.startswith("## ") or line.startswith("### "):
            cur = None
            m = re.match(r"^### ([A-Z][0-9]+)\. (\S.*)$", line)
            if m:
                cur = (m.group(1), m.group(2), [])
                out.append(cur)
            continue
        if cur is not None:
            cur[2].append(line)
    return out


def source_tokens(section_lines):
    for line in section_lines:
        if line.startswith("**Source:**"):
            return [t.strip().strip("`") for t in line[len("**Source:**"):].split(",")
                    if t.strip()]
    return []


class MacChecksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = read(MAC_CHECKS)
        cls.checks = check_sections(cls.text)

    def test_every_check_is_complete(self):
        ids = [c[0] for c in self.checks]
        self.assertEqual(len(ids), len(set(ids)), "duplicate IDs")
        self.assertEqual(len(ids), 90)
        for cid, _, lines in self.checks:
            with self.subTest(check=cid):
                for marker in ("**Source:**", "**Run:**", "**Expect:**"):
                    self.assertTrue(any(l.startswith(marker) for l in lines),
                                    "%s lacks %s" % (cid, marker))
                body = "\n".join(lines)
                run = body.index("**Run:**")
                after = body[run:]
                self.assertTrue(
                    "```" in after or re.search(r"^\d+\. ", after, re.M),
                    "%s: Run has neither a fenced block nor numbered clicks" % cid)
                self.assertTrue(source_tokens(lines), cid)

    def test_sources_cover_every_earlier_check(self):
        have = set()
        for _, _, lines in self.checks:
            have.update(source_tokens(lines))
        self.assertEqual(sorted(set(REQUIRED) - have), [])

    def test_source_tokens_known(self):
        known = set(REQUIRED) | {"new"}
        for cid, _, lines in self.checks:
            for t in source_tokens(lines):
                self.assertIn(t, known, "%s: %s" % (cid, t))

    def test_results_table_matches_checks(self):
        head = self.text.index("\n## Results")
        rows = []
        for line in self.text[head:].split("\n"):
            m = re.match(r"^\|\s*([A-Z][0-9]+)\s*\|", line)
            if m:
                rows.append(m.group(1))
        self.assertEqual(rows, [c[0] for c in self.checks])

    def test_placeholders_are_uppercase(self):
        for info, body, start in fences(self.text):
            for k, line in enumerate(body):
                self.assertIsNone(re.search(r"<[a-z][a-z _-]*>", line),
                                  "line %d: %s" % (start + k, line))

    def test_h1_script_compares_fixtures(self):
        # the comparison script of check H1 runs on two fixtures and prints rows
        h1 = [c for c in self.checks if c[0] == "H1"][0]
        blocks = fences("\n".join(h1[2]))
        script = None
        for _, body, _ in blocks:
            joined = "\n".join(body)
            if "python3 -" in joined and "<<'EOF'" in joined:
                script = joined
        self.assertIsNotNone(script)
        code = script.split("<<'EOF'\n", 1)[1].rsplit("\nEOF", 1)[0]
        fx = ROOT / "tests" / "fixtures" / "print-state"
        r = subprocess.run(
            [sys.executable, "-", str(fx / "light-two-sessions.json"),
             str(fx / "light-spec-example.json")],
            input=code, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("schema_version 4", r.stdout)
        self.assertIn("running_containers.started_at", r.stdout)


if __name__ == "__main__":
    unittest.main()
