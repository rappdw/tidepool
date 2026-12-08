import re
import unittest
from pathlib import Path

from tidepool.config import ConfigError, parse_config
from tidepool.groups import GroupRule

ROOT = Path(__file__).resolve().parent.parent


def cfg(text):
    return parse_config("[host h]\n" + text, "x.conf")


class GroupConfigTest(unittest.TestCase):
    def test_design_groups_example_parses(self):
        design = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
        sec = design.split("### 3.2", 1)[1]
        block = re.findall(r"```ini\n(.*?)```", sec, re.S)[1]
        c = parse_config("[host h]\n" + block, "x.conf")
        self.assertEqual(c.display_name, "workspace")
        self.assertEqual(c.groups, (
            GroupRule(("sandy", "ui"), ("sandy-ui",)),
            GroupRule(("sandy",), ("sandy", "tidepool", "/home/*/dev/sandy-*")),
            GroupRule(("research",), ()),
        ))

    def test_display_name_default_and_values(self):
        self.assertEqual(parse_config("[host h]\n", "x").display_name, "workspace")
        self.assertEqual(parse_config("[host h]\n", "x").groups, ())
        for v in ("slug", "workspace"):
            self.assertEqual(cfg("[tidepool]\ndisplay_name = %s\n" % v).display_name, v)

    def test_group_order_is_file_order(self):
        c = cfg("[group b]\nmatch = x\n[group a]\nmatch = y\n")
        self.assertEqual([g.path for g in c.groups], [("b",), ("a",)])

    def test_multiline_match_split(self):
        c = cfg("[group a]\nmatch = p q\n    r\n  */s*\n")
        self.assertEqual(c.groups[0].patterns, ("p", "q", "r", "*/s*"))

    def test_group_section_spacing(self):
        self.assertEqual(cfg("[group  a]\nmatch = x\n").groups[0].path, ("a",))

    def test_problems(self):
        cases = [
            ("[group]\n", "section [group] needs a group name: [group NAME]"),
            ("[group ]\n", "section [group ] needs a group name: [group NAME]"),
            ("[group a//b]\n", "[group a//b]: 'a//b' is not a valid group name (parts "
             "separated by /, each of letters, digits and _ . + -, not starting with . "
             "+ or -, at most 64 characters)"),
            ("[group .a]\n", "[group .a]: '.a' is not a valid group name (parts "
             "separated by /, each of letters, digits and _ . + -, not starting with . "
             "+ or -, at most 64 characters)"),
            ("[group %s]\n" % ("x" * 65), "[group %s]: %r is not a valid group name "
             "(parts separated by /, each of letters, digits and _ . + -, not starting "
             "with . + or -, at most 64 characters)" % ("x" * 65, "x" * 65)),
            ("[group a]\n[group  a]\n", "group a is configured twice"),
            ("[group a]\nhosts = x\n", "[group a]: unknown key hosts"),
            ("[group a]\nmatch =\n", "[group a]: match needs at least one pattern"),
            ("[group a]\nmatch = a\x01b\n",
             "[group a]: pattern 'a\\x01b' contains a control character"),
            ("[group a]\nmatch = dev/x\n",
             "[group a]: pattern 'dev/x' contains / so it must start with / or * "
             "(it is matched against the whole workspace path)"),
            ("[tidepool]\ndisplay_name = Slug\n",
             "[tidepool]: display_name must be workspace or slug, not 'Slug'"),
            ("[tidepool]\ndisplay_name = a b\n",
             "[tidepool]: display_name must be workspace or slug, not 'a b'"),
            ("[tidepool]\nfoo = 1\n", "[tidepool]: unknown key foo"),
            ("[group a b]\n", "unknown section [group a b]"),
        ]
        for text, problem in cases:
            with self.subTest(text=text):
                with self.assertRaises(ConfigError) as cm:
                    cfg(text)
                self.assertEqual(str(cm.exception), "x.conf: " + problem)
