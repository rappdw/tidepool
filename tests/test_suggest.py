import unittest
from fnmatch import fnmatchcase

from tidepool.groups import GroupRule, basename, match_group
from tidepool.suggest import (
    FOLDER, SPLIT, STEM, Cluster, cluster_patterns, folder_key, propose,
    stem, taken_names, unique_name,
)
from tidepool.survey import survey

from tests.test_survey import fixture_results

PAD = ["/h/u/p%d/q%d" % (i, i) for i in range(4)]
TOOLS = GroupRule(("tools",), ("tidepool", "/opt/*/tools-*"))
RESEARCH = GroupRule(("research",), ())


def paths_of(results=None):
    return [w.path for w in survey(results or fixture_results()).workspaces]


def prop(paths, rules=(), ungrouped="misc"):
    return propose(sorted(paths), list(rules), ungrouped)


class FixtureTest(unittest.TestCase):
    def setUp(self):
        self.paths = paths_of()
        self.p = propose(self.paths, [TOOLS, RESEARCH], "misc")

    def test_proposal(self):
        self.assertEqual(list(self.p.clusters), [
            Cluster("forge", FOLDER, "dev/forge",
                    ("/Users/user/dev/forge/cli", "/home/user/dev/forge/api",
                     "/home/user/dev/forge/web"),
                    ("/Users/user/dev/forge/cli", "/home/user/dev/forge/api",
                     "/home/user/dev/forge/web"),
                    ("*/dev/forge/* would also catch /Users/user/dev/forge/web/old, "
                     "so exact paths are used",)),
            Cluster("acme", FOLDER, "work/acme",
                    ("/home/user/work/acme/app", "/home/user/work/acme/sandy-ui",
                     "/home/user/work/acme/site"),
                    ("*/work/acme/*",), ()),
            Cluster("sandy", STEM, "sandy",
                    ("/Users/user/dev/sandy", "/home/user/dev/sandy",
                     "/home/user/dev/sandy-plugins", "/home/user/dev/sandy-ui"),
                    ("sandy", "sandy-plugins", "/home/user/dev/sandy-ui"),
                    ("sandy-ui would also catch /home/user/work/acme/sandy-ui, "
                     "so exact paths are used",)),
        ])
        self.assertEqual(self.p.ungrouped, (
            "/Users/user/dev/forge/web/old", "/Users/user/scratch",
            "/home/user/dev/blog", "/home/user/dev/notes",
            "/home/user/dev/recipes", "/home/user/dev/zork"))
        self.assertEqual(self.p.unplaceable, ())
        self.assertEqual(self.p.grouped, 1)

    def test_patterns_catch_exactly_members(self):
        for c in self.p.clusters:
            with self.subTest(c.name):
                caught = {p for p in self.paths for pat in c.patterns
                          if fnmatchcase(p if "/" in pat else basename(p), pat)}
                self.assertEqual(caught, set(c.workspaces))


class CandidateTest(unittest.TestCase):
    def test_grouped_left_out(self):
        p = prop(["/home/user/dev/tidepool", "/home/user/x/a", "/home/user/x/b"],
                 [TOOLS])
        self.assertEqual(p.grouped, 1)
        for c in p.clusters:
            self.assertNotIn("/home/user/dev/tidepool", c.workspaces)
        self.assertNotIn("/home/user/dev/tidepool", p.ungrouped)


class ClusterTest(unittest.TestCase):
    def test_folder_key_table(self):
        for path, key in [
            ("/home/user/dev/forge/api", ("dev", "forge")),
            ("/Users/user/dev/x", ("dev",)),
            ("/srv/proj/a", ("srv", "proj")),
            ("/home/user/scratch", ()),
            ("/root/a/b", ("a",)),
            ("/x", ()),
            ("/", ()),
        ]:
            with self.subTest(path):
                self.assertEqual(folder_key(path), key)

    def test_flat_more_than_half(self):
        # 4 of 8 under (dev,): exactly half is not flat.
        dev = ["/home/user/dev/%s" % n for n in ("aaa", "bbb", "ccc", "ddd")]
        other = ["/home/user/o%d/p" % i for i in range(4)]
        p = prop(dev + other)
        self.assertEqual([c.key for c in p.clusters if c.kind == FOLDER], ["dev"])
        # 5 of 9 is flat.
        p = prop(dev + ["/home/user/dev/eee"] + [
            "/home/user/o%d/p" % i for i in range(4)])
        self.assertEqual([c for c in p.clusters if c.kind == FOLDER], [])

    def test_flat_folder_still_gives_stem_clusters(self):
        p = prop(["/home/user/dev/sandy", "/home/user/dev/sandy-ui",
                  "/home/user/dev/zork", "/home/user/dev/blog"])
        self.assertEqual([(c.kind, c.key) for c in p.clusters], [(STEM, "sandy")])

    def test_one_basename_two_hosts_not_a_cluster(self):
        p = prop(["/home/user/dev/p", "/Users/user/dev/p", "/home/user/x/z"])
        self.assertEqual(p.clusters, ())

    def test_stem_rule(self):
        self.assertEqual(stem("sandy-ui"), "sandy")
        self.assertEqual(stem("sandy_x"), "sandy")
        self.assertIsNone(stem("go-x"))
        self.assertIsNone(stem(".dotfiles"))
        self.assertEqual(stem("Sandy"), "Sandy")
        p = prop(["/a/b1/Sandy", "/a/b2/sandy", "/a/b3/sandy-x"])
        self.assertEqual([(c.key, len(c.workspaces)) for c in p.clusters],
                         [("sandy", 2)])

    def test_clean_folder_pattern(self):
        p = prop(["/home/user/work/acme/a", "/home/user/work/acme/b"] + PAD)
        (c,) = p.clusters
        self.assertEqual((c.patterns, c.notes), (("*/work/acme/*",), ()))

    def test_order_folder_then_stem(self):
        p = prop(["/home/user/w/zeta/a", "/home/user/w/zeta/b",
                  "/home/user/w/alpha/c", "/home/user/w/alpha/d",
                  "/home/user/q/mmm-1", "/home/user/r/mmm-2"])
        self.assertEqual([(c.kind, c.name) for c in p.clusters],
                         [(FOLDER, "alpha"), (FOLDER, "zeta"), (STEM, "mmm")])


class PatternTest(unittest.TestCase):
    def test_folder_overcatch_deeper_path(self):
        allp = ["/h/d/f/a", "/h/d/f/b", "/h/d/f/b/old"]
        pats, notes, dropped = cluster_patterns(
            FOLDER, "d/f", ["/h/d/f/a", "/h/d/f/b"], allp, [])
        self.assertEqual(pats, ("/h/d/f/a", "/h/d/f/b"))
        self.assertEqual(notes, ("*/d/f/* would also catch /h/d/f/b/old, "
                                 "so exact paths are used",))
        self.assertEqual(dropped, ())

    def test_basename_shared_with_grouped_workspace(self):
        rules = [GroupRule(("tools",), ("/x/y/*",))]
        allp = ["/a/b/foo-1", "/a/b/foo-2", "/x/y/foo-1"]
        pats, notes, _ = cluster_patterns(
            STEM, "foo", ["/a/b/foo-1", "/a/b/foo-2"], allp, rules)
        self.assertEqual(pats, ("/a/b/foo-1", "foo-2"))
        self.assertEqual(notes, ("foo-1 would also catch /x/y/foo-1 (in group "
                                 "tools), so exact paths are used",))

    def test_and_k_more(self):
        allp = ["/a/foo-1", "/a/foo-2", "/b/foo-1", "/c/foo-1", "/d/foo-1"]
        _, notes, _ = cluster_patterns(STEM, "foo", ["/a/foo-1", "/a/foo-2"], allp, [])
        self.assertEqual(notes, ("foo-1 would also catch /b/foo-1 and 2 more, "
                                 "so exact paths are used",))

    def test_glob_path_dropped(self):
        allp = ["/h/d/x/a[1]", "/h/d/x/b"]
        pats, _, dropped = cluster_patterns(FOLDER, "d/x", allp, allp, [])
        self.assertEqual((pats, dropped), (("*/d/x/*",), ()))
        allp = ["/h/p/a[1]", "/h/q/a[1]x", "/h/p/aa-b"]
        pats, notes, dropped = cluster_patterns(
            STEM, "aa", ["/h/p/a[1]", "/h/p/aa-b"], allp, [])
        self.assertEqual(dropped, (("/h/p/a[1]",
                                    "contains * ? or [, so no pattern can name it"),))
        self.assertEqual(pats, ("aa-b",))
        self.assertEqual(notes, ("a[1] cannot be written as a pattern, so exact "
                                 "paths are used",))

    def test_control_char_unplaceable(self):
        p = prop(["/h/a/ok-1", "/h/b/ok-2", "/h/c/bad\nname"])
        self.assertEqual(p.unplaceable, (
            ("/h/c/bad\nname", "has a control character, so it cannot be written "
                               "in tidepool.conf"),))
        self.assertNotIn("/h/c/bad\nname", p.ungrouped)

    def test_hash_basename_uses_exact_path(self):
        allp = ["/h/a/#tmp", "/h/b/#tmp-2", "/h/c/#tmp-3"]
        pats, notes, _ = cluster_patterns(STEM, "tmp", allp[:2], allp, [])
        self.assertEqual(pats, ("/h/a/#tmp", "/h/b/#tmp-2"))
        self.assertEqual(len(notes), 2)
        self.assertTrue(notes[0].startswith("#tmp cannot be written"))

    def test_whitespace_question_mark(self):
        allp = ["/h/a/my proj", "/h/b/other"]
        pats, _, _ = cluster_patterns(STEM, "my", ["/h/a/my proj"], allp, [])
        self.assertEqual(pats, ("my?proj",))
        allp = ["/h/a/my proj", "/h/a/my-proj"]
        pats, notes, dropped = cluster_patterns(
            STEM, "my", ["/h/a/my proj"], allp, [])
        self.assertEqual(pats, ())
        self.assertEqual(dropped, (("/h/a/my proj",
                                    "/h/a/my?proj would also catch /h/a/my-proj"),))

    def test_cluster_below_two_after_drops_is_dropped(self):
        p = prop(["/h/p/abc[1]", "/h/q/abc-2"])
        self.assertEqual(p.clusters, ())
        self.assertEqual(p.unplaceable[0][0], "/h/p/abc[1]")
        self.assertEqual(p.ungrouped, ("/h/q/abc-2",))

    def test_earlier_group_claims(self):
        rules = [GroupRule(("first",), ("foo-1",))]
        pats, _, dropped = cluster_patterns(
            STEM, "foo", ["/a/foo-1", "/a/foo-2"], ["/a/foo-1", "/a/foo-2"], rules)
        self.assertEqual(pats, ("foo-2",))
        self.assertEqual(dropped, (("/a/foo-1",
                                    "group first comes first and claims it"),))


class NameTest(unittest.TestCase):
    def forge(self, rules, ungrouped="misc", extra=()):
        paths = ["/h/u/d/forge/a", "/h/u/d/forge/b"] + PAD + list(extra)
        return [c.name for c in prop(paths, rules, ungrouped).clusters]

    def test_configured_name_gets_suffix(self):
        self.assertEqual(self.forge([GroupRule(("forge",), ("zzz",))]), ["forge-2"])

    def test_ancestor_is_taken(self):
        self.assertEqual(self.forge([GroupRule(("forge", "x"), ("zzz",))]),
                         ["forge-2"])

    def test_ungrouped_name_taken(self):
        paths = ["/a/p/misc-1", "/a/q/misc-2"]
        self.assertEqual([c.name for c in prop(paths).clusters], ["misc-2"])
        self.assertEqual([c.name for c in prop(paths, ungrouped="other").clusters],
                         ["misc"])
        paths = ["/a/p/other-1", "/a/q/other-2"]
        self.assertEqual([c.name for c in prop(paths, ungrouped="other").clusters],
                         ["other-2"])

    def test_sanitised(self):
        # a folder with a space is not usable as a key
        p = prop(["/h/u/my proj/a", "/h/u/my proj/b"] + PAD)
        self.assertEqual([c for c in p.clusters if c.kind == FOLDER], [])
        p = prop(["/h/u/v1.0~old/a", "/h/u/v1.0~old/b"] + PAD)
        self.assertEqual([c.name for c in p.clusters], ["v1.0-old"])

    def test_cut_to_64(self):
        long = "a" * 70
        p = prop(["/h/u/%s/a" % long, "/h/u/%s/b" % long] + PAD)
        self.assertEqual(p.clusters[0].name, "a" * 64)
        self.assertEqual(unique_name("a" * 64, {"a" * 64}), "a" * 62 + "-2")

    def test_taken_names(self):
        self.assertEqual(taken_names([GroupRule(("a", "b"), ())], "misc"),
                         {"a", "a/b", "misc"})

    def test_two_proposals_distinct(self):
        p = prop(["/h/u/a/forge/x", "/h/u/a/forge/y", "/h/u/b/forge/z",
                  "/h/u/b/forge/w", "/h/u/q/r"])
        self.assertEqual(len({c.name for c in p.clusters}), len(p.clusters))


if __name__ == "__main__":
    unittest.main()
