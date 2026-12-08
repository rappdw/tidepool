import ast
import random
import unittest
from pathlib import Path

from tidepool.groups import (
    GroupRule, basename, display_names, group_order, match_group, normalise_path,
    parse_group_path, pattern_problem,
)

ROOT = Path(__file__).resolve().parent.parent


def R(path, *patterns):
    return GroupRule(tuple(path.split("/")), tuple(patterns))


class MatchTest(unittest.TestCase):
    def test_basename_pattern(self):
        rules = [R("a", "proj*")]
        self.assertEqual(match_group(rules, "/home/user/dev/project"), ("a",))
        self.assertEqual(match_group(rules, "/home/proj/other"), ())

    def test_path_pattern(self):
        rules = [R("a", "/home/*/dev/x")]
        self.assertEqual(match_group(rules, "/home/user/dev/x"), ("a",))
        self.assertEqual(match_group(rules, "/home/user/dev/y"), ())

    def test_star_crosses_slash(self):
        self.assertEqual(match_group([R("a", "/home/*/dev/*")], "/home/user/dev/a/b"), ("a",))

    def test_case_sensitive(self):
        self.assertEqual(match_group([R("a", "sandy")], "/x/Sandy"), ())

    def test_trailing_slash_and_root(self):
        rules = [R("a", "x", "/home/user/dev/x")]
        self.assertEqual(match_group(rules, "/home/user/dev/x/"), ("a",))
        self.assertEqual(match_group([R("r", "/")], "/"), ("r",))
        self.assertEqual(match_group([R("r", "/")], "/x"), ())

    def test_first_section_wins_both_orders(self):
        a, b = R("a", "proj*"), R("b", "project")
        self.assertEqual(match_group([a, b], "/x/project"), ("a",))
        self.assertEqual(match_group([b, a], "/x/project"), ("b",))

    def test_nested_does_not_outrank_parent(self):
        p, c = R("sandy", "sandy*"), R("sandy/ui", "sandy-ui")
        self.assertEqual(match_group([p, c], "/x/sandy-ui"), ("sandy",))
        self.assertEqual(match_group([c, p], "/x/sandy-ui"), ("sandy", "ui"))

    def test_patterns_within_section_are_alternatives(self):
        rules = [R("a", "one", "two")]
        self.assertEqual(match_group(rules, "/x/two"), ("a",))
        self.assertEqual(match_group(rules, "/x/one"), ("a",))

    def test_rule_without_patterns_matches_nothing(self):
        self.assertEqual(match_group([R("a")], "/x/a"), ())


class HelperTest(unittest.TestCase):
    def test_parse_group_path(self):
        self.assertEqual(parse_group_path("sandy/ui"), ("sandy", "ui"))
        for bad in ("", "a//b", "/a", "a/", ".a", "-a", "a b", "x" * 65):
            with self.subTest(bad=bad):
                self.assertIsNone(parse_group_path(bad))
        self.assertEqual(parse_group_path("x" * 64), ("x" * 64,))

    def test_pattern_problem(self):
        self.assertIsNone(pattern_problem("a*"))
        self.assertIsNone(pattern_problem("/a/b"))
        self.assertIsNone(pattern_problem("*/b"))
        self.assertIsNotNone(pattern_problem("a/b"))
        self.assertIsNotNone(pattern_problem("a\x01"))

    def test_paths(self):
        self.assertEqual(normalise_path("/a//b/"), "/a/b")
        self.assertEqual(normalise_path("/"), "/")
        self.assertEqual(basename("/a/b/"), "b")
        self.assertEqual(basename("/"), "/")


class OrderTest(unittest.TestCase):
    def test_tree_order(self):
        self.assertEqual(group_order([R("b/x"), R("a"), R("b")]),
                         [("b",), ("b", "x"), ("a",)])

    def test_implied_ancestors(self):
        self.assertEqual(group_order([R("a/b/c")]), [("a",), ("a", "b"), ("a", "b", "c")])

    def test_duplicates_once(self):
        self.assertEqual(group_order([R("a"), R("a")]), [("a",)])


def names(*sessions, mode="workspace"):
    return display_names(list(sessions), mode)


class NamesTest(unittest.TestCase):
    def test_workspace_basename(self):
        self.assertEqual(names(("host-a", "s1", "/home/user/x"),
                               ("host-a", "s2", "/home/user/y")), ["x", "y"])

    def test_same_path_two_hosts_gets_host(self):
        got = names(("host-a", "s1", "/home/user/dev/sandy"),
                    ("host-b", "s2", "/Users/user/dev/sandy"),
                    ("host-b", "s3", "/Users/user/dev/other"))
        self.assertEqual(got, ["sandy @ host-a", "sandy @ host-b", "other"])

    def test_same_host_same_basename_widens(self):
        self.assertEqual(names(("host-a", "s1", "/home/user/a/proj"),
                               ("host-a", "s2", "/home/user/b/proj")),
                         ["a/proj", "b/proj"])

    def test_suffix_path(self):
        self.assertEqual(names(("host-a", "s1", "/a/proj"), ("host-a", "s2", "/x/a/proj")),
                         ["/a/proj", "a/proj"])

    def test_widening_then_host(self):
        got = names(("host-a", "s1", "/home/user/a/proj"), ("host-a", "s2", "/home/user/b/proj"),
                    ("host-b", "s3", "/home/user/a/proj"), ("host-b", "s4", "/home/user/b/proj"))
        self.assertEqual(got, ["a/proj @ host-a", "b/proj @ host-a",
                               "a/proj @ host-b", "b/proj @ host-b"])

    def test_same_host_same_path_two_sandboxes_level2(self):
        self.assertEqual(names(("host-a", "s1", "/x/proj"), ("host-a", "s2", "/x/proj")),
                         ["proj @ host-a [s1]", "proj @ host-a [s2]"])

    def test_slug_mode(self):
        self.assertEqual(names(("host-a", "alpha-1", "/x/a"), ("host-a", "beta-2", "/x/b"),
                               mode="slug"), ["alpha-1", "beta-2"])

    def test_slug_same_on_two_hosts(self):
        self.assertEqual(names(("host-c", "alpha-1111aaaa", "/x"),
                               ("host-d", "alpha-1111aaaa", "/y"), mode="slug"),
                         ["alpha-1111aaaa @ host-c", "alpha-1111aaaa @ host-d"])

    def test_crafted_collision_resolves(self):
        got = names(("host-a", "s1", "/p/x @ host-b"), ("host-b", "s2", "/p/x"),
                    ("host-c", "s3", "/p/x"))
        self.assertEqual(len(set(got)), 3, got)

    def test_root_and_trailing_slash(self):
        self.assertEqual(names(("host-a", "s1", "/"), ("host-a", "s2", "/home/user/p/")),
                         ["/", "p"])

    def test_order_independent(self):
        base = [("host-a", "s1", "/a/proj"), ("host-a", "s2", "/x/a/proj"),
                ("host-b", "s3", "/a/proj"), ("host-b", "s4", "/q"),
                ("host-b", "s5", "/a/proj")]
        want = dict(zip([(h, s) for h, s, _ in base], display_names(base, "workspace")))
        rnd = random.Random(5)
        for _ in range(20):
            shuffled = base[:]
            rnd.shuffle(shuffled)
            got = dict(zip([(h, s) for h, s, _ in shuffled],
                           display_names(shuffled, "workspace")))
            self.assertEqual(got, want)

    def test_unique_property(self):
        rnd = random.Random(0)
        for _ in range(200):
            sess = []
            for i in range(rnd.randint(1, 8)):
                depth = rnd.randint(1, 4)
                path = "/" + "/".join(rnd.choice("abc") if j < depth - 1 else "proj"
                                      for j in range(depth))
                sess.append((rnd.choice(["host-a", "host-b", "host-c"]), "s%d" % i, path))
            for mode in ("workspace", "slug"):
                got = display_names(sess, mode)
                self.assertEqual(len(set(got)), len(got), (sess, got))

    def test_unknown_mode_raises(self):
        with self.assertRaises(ValueError):
            display_names([], "nope")


class PurityTest(unittest.TestCase):
    def test_groups_imports_no_io(self):
        tree = ast.parse((ROOT / "tidepool" / "groups.py").read_text())
        allowed = {"__future__", "collections", "dataclasses", "fnmatch", "re", "typing"}
        imports, used = set(), set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                imports.add(n.module)
            elif isinstance(n, ast.Name):
                used.add(n.id)
            elif isinstance(n, ast.Attribute):
                used.add(n.attr)
        self.assertLessEqual(imports, allowed)
        self.assertEqual(used & {"open", "print", "now", "environ", "time"}, set())
