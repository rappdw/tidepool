import os
import re
import tempfile
import unittest
from pathlib import Path

from tidepool.config import (
    Config, ConfigError, config_path, load_config, parse_config,
)
from tidepool.hosts import Host

ROOT = Path(__file__).resolve().parent.parent


class ConfigPathTest(unittest.TestCase):
    def test_path_defaults_to_sandy_home(self):
        self.assertEqual(
            config_path(None, {"SANDY_HOME": "/x/sh", "HOME": "/x/h"}),
            "/x/sh/tidepool.conf")

    def test_path_falls_back_to_home_when_sandy_home_unset_or_empty(self):
        for env in ({"HOME": "/x/h"}, {"HOME": "/x/h", "SANDY_HOME": ""}):
            with self.subTest(env=env):
                self.assertEqual(config_path(None, env), "/x/h/.sandy/tidepool.conf")

    def test_cli_value_beats_env_beats_default(self):
        env = {"TIDEPOOL_CONFIG": "/e/c", "SANDY_HOME": "/x/sh", "HOME": "/x/h"}
        self.assertEqual(config_path("/cli/c", env), "/cli/c")
        self.assertEqual(config_path(None, env), "/e/c")
        env["TIDEPOOL_CONFIG"] = ""
        self.assertEqual(config_path(None, env), "/x/sh/tidepool.conf")
        self.assertEqual(config_path("", env), "/x/sh/tidepool.conf")


class ParseTest(unittest.TestCase):
    def test_example_in_design_parses(self):
        design = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
        sec = design.split("### 3.2", 1)[1]
        block = re.search(r"```ini\n(.*?)```", sec, re.S).group(1)
        cfg = parse_config(block, "x.conf")
        self.assertEqual(cfg.hosts, (
            Host("host-a"),
            Host("host-b", sandy="/opt/sandy/bin/sandy"),
            Host("mac", local=True),
        ))
        self.assertEqual(cfg.timeout, 10.0)

    def test_defaults(self):
        cfg = parse_config("[host a]\n", "x")
        self.assertEqual(cfg.hosts, (Host("a", local=False, sandy="~/.local/bin/sandy"),))
        self.assertEqual(cfg.timeout, 10.0)

    def test_timeout_is_read(self):
        self.assertEqual(parse_config("[tidepool]\ntimeout = 2.5\n[host a]\n", "x").timeout, 2.5)

    def test_host_order_is_file_order(self):
        cfg = parse_config("[host z]\n[host  b]\n[host m]\n", "x")
        self.assertEqual([h.alias for h in cfg.hosts], ["z", "b", "m"])

    def test_config_host_lookup(self):
        cfg = parse_config("[host z]\n[host b]\nlocal = on\n", "x")
        self.assertEqual(cfg.host("b"), Host("b", local=True))
        self.assertIsNone(cfg.host("nope"))

    def test_keys_are_case_insensitive(self):
        cfg = parse_config("[host a]\nLocal = TRUE\n", "x")
        self.assertTrue(cfg.hosts[0].local)


H = "[host a]\n"
PROBLEMS = [
    ("text before section", "oops\n[host a]\n",
     "line 1: text before the first [section]"),
    ("duplicate section", "[host a]\n[host a]\n",
     "line 2: section [host a] appears twice"),
    ("duplicate option", "[host a]\nlocal = no\nlocal = no\n",
     "line 3: key local appears twice in [host a]"),
    ("junk line", "[host a]\nlocal = no\njunk\n",
     "line 3: cannot parse 'junk'"),
    ("default keys", "[DEFAULT]\nlocal = yes\n[host a]\n",
     "[DEFAULT] is not supported; put keys in [tidepool] or a [host ALIAS] section"),
    ("unknown section", "[hosts a]\n", "unknown section [hosts a]"),
    ("capital Host", "[Host a]\n", "unknown section [Host a]"),
    ("alias with space", "[host a b]\n", "unknown section [host a b]"),
    ("no alias", "[host]\n", "section [host] needs an alias: [host ALIAS]"),
    ("blank alias", "[host ]\n", "section [host ] needs an alias: [host ALIAS]"),
    ("alias dash", "[host -oProxyCommand=x]\n",
     "[host -oProxyCommand=x]: '-oProxyCommand=x' is not a valid host alias "
     "(letters, digits, and _ . @ -, not starting with - or .)"),
    ("alias dot", "[host .a]\n",
     "[host .a]: '.a' is not a valid host alias "
     "(letters, digits, and _ . @ -, not starting with - or .)"),
    ("alias colon", "[host a:22]\n",
     "[host a:22]: 'a:22' is not a valid host alias "
     "(letters, digits, and _ . @ -, not starting with - or .)"),
    ("alias too long", "[host %s]\n" % ("a" * 254),
     "[host %s]: %r is not a valid host alias "
     "(letters, digits, and _ . @ -, not starting with - or .)" % ("a" * 254, "a" * 254)),
    ("same alias twice", "[host a]\n[host  a]\n", "host a is configured twice"),
    ("unknown host key", "[host a]\nport = 22\n", "[host a]: unknown key port"),
    ("unknown tidepool key", "[tidepool]\nretries = 3\n[host a]\n",
     "[tidepool]: unknown key retries"),
    ("bad local", "[host a]\nlocal = maybe\n",
     "[host a]: local must be yes or no, not 'maybe'"),
    ("empty sandy", "[host a]\nsandy =\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not ''"),
    ("relative sandy", "[host a]\nsandy = bin/sandy\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not 'bin/sandy'"),
    ("tilde alone", "[host a]\nsandy = ~/\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not '~/'"),
    ("tilde user", "[host a]\nsandy = ~bob/sandy\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not '~bob/sandy'"),
    ("trailing slash", "[host a]\nsandy = /opt/sandy/\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not '/opt/sandy/'"),
    ("control char", "[host a]\nsandy = /opt/s\x01andy\n",
     "[host a]: sandy must be a full path (absolute, or starting ~/), not '/opt/s\\x01andy'"),
    ("two locals", "[host a]\nlocal = yes\n[host b]\nlocal = yes\n[host c]\nlocal = yes\n",
     "only one host can be local; a and b both are"),
    ("timeout word", "[tidepool]\ntimeout = soon\n[host a]\n",
     "[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, "
     "not 'soon'"),
    ("timeout zero", "[tidepool]\ntimeout = 0\n[host a]\n",
     "[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, "
     "not '0'"),
    ("timeout big", "[tidepool]\ntimeout = 301\n[host a]\n",
     "[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, "
     "not '301'"),
    ("timeout nan", "[tidepool]\ntimeout = nan\n[host a]\n",
     "[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, "
     "not 'nan'"),
    ("timeout inf", "[tidepool]\ntimeout = inf\n[host a]\n",
     "[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, "
     "not 'inf'"),
    ("no hosts", "[tidepool]\ntimeout = 5\n",
     "no hosts configured; add a [host ALIAS] section"),
    ("empty file", "", "no hosts configured; add a [host ALIAS] section"),
]


class ProblemTest(unittest.TestCase):
    def test_each_problem_is_named(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "tidepool.conf")
            for label, text, problem in PROBLEMS:
                with self.subTest(label):
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(text)
                    with self.assertRaises(ConfigError) as cm:
                        load_config(path)
                    self.assertEqual(str(cm.exception), f"{path}: {problem}")
                    self.assertEqual(cm.exception.path, path)
                    self.assertEqual(cm.exception.problem, problem)

    def test_file_level_problems(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "nope.conf")
            with self.assertRaises(ConfigError) as cm:
                load_config(missing)
            self.assertEqual(
                str(cm.exception),
                f"{missing}: no such file; create it with one [host ALIAS] "
                "section per host (see README)")
            with self.assertRaises(ConfigError) as cm:
                load_config(tmp)
            self.assertEqual(str(cm.exception), f"{tmp}: is a directory, not a file")
            bad = os.path.join(tmp, "bad.conf")
            with open(bad, "wb") as f:
                f.write(b"[host a]\n\xff\xfe\n")
            with self.assertRaises(ConfigError) as cm:
                load_config(bad)
            self.assertEqual(str(cm.exception), f"{bad}: is not valid UTF-8")

    def test_load_config_reads_a_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "c.conf")
            with open(path, "w", encoding="utf-8") as f:
                f.write("[host a]\n")
            cfg = load_config(path)
            self.assertIsInstance(cfg, Config)
            self.assertEqual(cfg.path, path)


if __name__ == "__main__":
    unittest.main()
