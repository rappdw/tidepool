import ast
import copy
import json
import shlex
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tidepool import iterm
from tidepool.groups import GroupRule
from tidepool.iterm import (PALETTE, attach_argv, command_line, dumps_json,
                            interp_escape, profile_guid, render_iterm)
from tidepool.merge import HostResult, build_document
from tidepool.printstate import parse_print_state

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
CMD = ["/usr/local/bin/tidepool"]
UTC = timezone.utc


def grouped():
    return json.loads((FIX / "merge" / "document-grouped.json").read_text("utf-8"))


def session(host="host-a", sandbox="s-1", path="/home/user/dev/s", group=(),
            name=None, clients=0, started="2026-12-01T08:00:00Z"):
    return {"host": host, "sandbox": sandbox, "workspace_path": path,
            "workspace_exists": True, "agents": None, "attached_clients": clients,
            "started_at": started, "updated_at": None, "last_used_at": None,
            "container": None, "group": list(group),
            "display_name": name or sandbox}


def doc(sessions, groups=(), generated="2026-12-07T12:00:00Z"):
    return {"schema_version": 1, "generated_at": generated, "hosts": [],
            "sessions": sessions, "groups": [{"path": list(g)} for g in groups]}


def render(d, **kw):
    kw.setdefault("tidepool_command", CMD)
    return render_iterm(d, **kw)


class GuidTest(unittest.TestCase):
    def test_spot_values(self):
        self.assertEqual(profile_guid("host-c", "alpha-1111aaaa"),
                         "tidepool-44dac37e-c41b-5247-a3dd-4773bffa7772")
        self.assertEqual(profile_guid("host-d", "alpha-1111aaaa"),
                         "tidepool-52c3ba15-fbb7-5d34-835b-5f0a96c0bd9a")
        self.assertEqual(profile_guid("host-a", "zork-3dfda686"),
                         "tidepool-c36e569c-0cc3-5e04-8274-7db59fb2c193")
        self.assertEqual(profile_guid("host-c", "beta-2222bbbb"),
                         "tidepool-576546b3-e683-5dee-ac43-b319110896e9")

    def test_stable_across_calls_and_documents(self):
        d = grouped()
        first = {(t["host"], t["sandbox"]): t["guid"]
                 for t in render(d).layout["tabs"]}
        d2 = copy.deepcopy(d)
        d2["sessions"].reverse()
        for s in d2["sessions"]:
            s["display_name"] = "other " + s["sandbox"]
            s["group"] = []
        again = {(t["host"], t["sandbox"]): t["guid"]
                 for t in render(d2).layout["tabs"]}
        self.assertEqual(first, again)
        self.assertEqual(len(first), 4)

    def test_same_sandbox_two_hosts_differs(self):
        self.assertNotEqual(profile_guid("host-c", "alpha-1111aaaa"),
                            profile_guid("host-d", "alpha-1111aaaa"))

    def test_prefix(self):
        r = render(grouped())
        for p in r.profiles["Profiles"]:
            self.assertTrue(p["Guid"].startswith("tidepool-"))
        self.assertEqual(r.layout["guid_prefix"], "tidepool-")


class GoldenTest(unittest.TestCase):
    def rendered(self):
        return render(grouped(), config_path=None)

    def test_profiles_golden(self):
        want = (FIX / "iterm" / "profiles-grouped.json").read_text("utf-8")
        self.assertEqual(dumps_json(self.rendered().profiles), want)

    def test_layout_golden(self):
        want = (FIX / "iterm" / "layout-grouped.json").read_text("utf-8")
        self.assertEqual(dumps_json(self.rendered().layout), want)

    def test_only_documented_keys(self):
        # Provenance (docs/DESIGN.md 3.5; iTerm2 source ITAddressBookMgr.h and
        # color.py read 2026-12-08; Dynamic Profiles docs for Guid, Name,
        # Custom Command, Command).
        documented = {"Name", "Guid", "Tags", "Badge Text",
                      "Use Custom Tab Title", "Custom Tab Title",
                      "Custom Command", "Command", "Semantic History",
                      "Dynamic Profile Parent Name",
                      "Use Tab Color", "Use Tab Color (Light)", "Use Tab Color (Dark)",
                      "Tab Color", "Tab Color (Light)", "Tab Color (Dark)"}
        colour = {"Red Component", "Green Component", "Blue Component",
                  "Alpha Component", "Color Space"}
        for p in self.rendered().profiles["Profiles"]:
            self.assertLessEqual(set(p), documented)
            for k in ("Tab Color", "Tab Color (Light)", "Tab Color (Dark)"):
                if k in p:
                    self.assertEqual(set(p[k]), colour)

    def test_key_order(self):
        p = self.rendered().profiles["Profiles"][0]
        self.assertEqual(list(p), ["Name", "Guid", "Tags", "Badge Text",
                                   "Use Custom Tab Title", "Custom Tab Title",
                                   "Custom Command", "Command", "Semantic History",
                                   "Use Tab Color", "Use Tab Color (Light)",
                                   "Use Tab Color (Dark)", "Tab Color",
                                   "Tab Color (Light)", "Tab Color (Dark)"])

    def test_parent_profile_named_on_every_profile(self):
        d = doc([session(), session(sandbox="s-2", group=("g",))], groups=[("g",)])
        self.assertTrue(all("Dynamic Profile Parent Name" not in p
                            for p in render(d).profiles["Profiles"]))
        profiles = render(d, parent_profile="My Dark").profiles["Profiles"]
        self.assertEqual([p["Dynamic Profile Parent Name"] for p in profiles],
                         ["My Dark", "My Dark"])
        self.assertEqual(list(profiles[0])[9], "Dynamic Profile Parent Name")

    def test_ungrouped_has_no_tab_colour(self):
        beta = self.rendered().profiles["Profiles"][-1]
        self.assertFalse([k for k in beta if "Tab Color" in k])
        self.assertEqual(beta["Tags"], ["tidepool/no group"])

    def test_bad_schema_refused(self):
        for v in (2, True, None):
            d = grouped()
            d["schema_version"] = v
            with self.assertRaises(ValueError):
                render(d)


class LayoutTest(unittest.TestCase):
    def names(self, d):
        return [g["name"] for g in render(d).layout["groups"]]

    def test_nested_after_parent(self):
        d = doc([session(sandbox="c1", group=("c",)),
                 session(sandbox="b1", group=("a", "b")),
                 session(sandbox="a1", group=("a",))],
                groups=[("a",), ("a", "b"), ("c",)])
        r = render(d)
        self.assertEqual(self.names(d), ["a", "a/b", "c"])
        self.assertEqual([t["group"] for t in r.layout["tabs"]],
                         ["a", "a/b", "c"])
        self.assertEqual(r.layout["groups"][1]["path"], ["a", "b"])

    def test_ungrouped_last(self):
        d = doc([session(sandbox="u1"), session(sandbox="g1", group=("g",))],
                groups=[("g",)])
        self.assertEqual([t["sandbox"] for t in render(d).layout["tabs"]],
                         ["g1", "u1"])

    def test_empty_groups_left_out(self):
        d = doc([session(group=("b",))], groups=[("a",), ("b",)])
        self.assertEqual(self.names(d), ["b"])

    def test_unknown_group_paths_sorted_after(self):
        d = doc([session(sandbox="z", group=("z",)), session(sandbox="m", group=("m",)),
                 session(sandbox="k", group=("k",))], groups=[("k",)])
        self.assertEqual(self.names(d), ["k", "m", "z"])

    def test_document_order_within_group(self):
        d = doc([session(sandbox="b", group=("g",)), session(sandbox="a", group=("g",))],
                groups=[("g",)])
        self.assertEqual([t["sandbox"] for t in render(d).layout["tabs"]], ["b", "a"])

    def test_colours_by_top_level(self):
        paths = [("g%d" % i,) for i in range(9)] + [("g0", "sub")]
        d = doc([session(sandbox="s%d" % i, group=p) for i, p in enumerate(paths)],
                groups=paths)
        cols = {g["name"]: g["color"] for g in render(d).layout["groups"]}
        rgb = lambda t: {"r": t[0], "g": t[1], "b": t[2]}
        self.assertEqual(cols["g0"], rgb(PALETTE[0]))
        self.assertEqual(cols["g1"], rgb(PALETTE[1]))
        self.assertEqual(cols["g0/sub"], cols["g0"])
        self.assertEqual(cols["g8"], rgb(PALETTE[0]))

    def test_skipped_session_leaves_no_tab_or_empty_group(self):
        d = doc([session(path="/home/user/a\nb", group=("g",))], groups=[("g",)])
        r = render(d)
        self.assertEqual(r.layout["groups"], [])
        self.assertEqual(r.layout["tabs"], [])
        self.assertEqual(r.profiles, {"Profiles": []})


class ProfileTest(unittest.TestCase):
    def two_host_results(self):
        out = []
        for alias, f in (("host-c", "light-two-sessions.json"),
                         ("host-a", "light-spec-example.json")):
            out.append(HostResult(alias, state=parse_print_state(
                (FIX / "print-state" / f).read_bytes())))
        return out

    def test_name_is_display_name(self):
        names = {}
        for mode in ("workspace", "slug"):
            d = build_document(self.two_host_results(),
                               datetime(2026, 12, 7, tzinfo=UTC), display_name=mode)
            names[mode] = [p["Name"] for p in render(d).profiles["Profiles"]]
        self.assertIn("alpha", names["workspace"][0])
        self.assertIn("alpha-1111aaaa", names["slug"][0])
        self.assertNotEqual(names["workspace"], names["slug"])

    def test_name_falls_back_to_sandbox(self):
        s = session(sandbox="raw-1")
        del s["display_name"]
        self.assertEqual(render(doc([s])).profiles["Profiles"][0]["Name"], "raw-1")

    def test_tags_full_path(self):
        d = doc([session(group=("a", "b"))], groups=[("a", "b")])
        self.assertEqual(render(d).profiles["Profiles"][0]["Tags"], ["tidepool/a/b"])

    def test_ungrouped_tag(self):
        self.assertEqual(render(doc([session()])).profiles["Profiles"][0]["Tags"],
                         ["tidepool/no group"])

    def test_no_badge(self):
        # An empty badge, not a missing one: a missing key would inherit the
        # parent profile's badge.
        for c in (0, 2, None):
            p = render(doc([session(clients=c)])).profiles["Profiles"][0]
            self.assertEqual(p["Badge Text"], "")

    def test_unknown_time_not_passed(self):
        p = render(doc([session(started=None)])).profiles["Profiles"][0]
        self.assertNotIn("--started-at", p["Command"])

    def test_attached_marked_in_name_not_title(self):
        p = render(doc([session(clients=2, name="proj")])).profiles["Profiles"][0]
        self.assertEqual(p["Name"], "proj (attached)")
        self.assertEqual(p["Custom Tab Title"], "host-a:proj")

    def test_zero_and_unknown_not_marked(self):
        for c in (0, None):
            p = render(doc([session(clients=c, name="proj")])).profiles["Profiles"][0]
            self.assertEqual(p["Name"], "proj")

    def test_tab_title_is_host_and_name(self):
        p = render(doc([session(name="proj")])).profiles["Profiles"][0]
        self.assertIs(p["Use Custom Tab Title"], True)
        self.assertEqual(p["Custom Tab Title"], "host-a:proj")

    def test_tab_title_drops_host_suffix(self):
        for name, want in [("proj @ host-a", "host-a:proj"),
                           ("proj @ host-a [proj-1234abcd]", "host-a:proj [proj-1234abcd]"),
                           ("proj @ host-ab", "host-a:proj @ host-ab")]:
            with self.subTest(name=name):
                p = render(doc([session(name=name)])).profiles["Profiles"][0]
                self.assertEqual(p["Custom Tab Title"], want)

    def test_tab_title_escaped(self):
        p = render(doc([session(name="a\\b(x)")])).profiles["Profiles"][0]
        self.assertEqual(p["Custom Tab Title"], "host-a:a\\\\b(x)")

    def test_path_carried_into_command(self):
        # iTerm2 starts a profile's command with only the system PATH, so a
        # local sandy would not find docker (seen on Dan's Mac, 2026-12-09).
        r = render(doc([session(name="proj")]), path_env="/opt/bin:/usr/bin")
        cmd = r.profiles["Profiles"][0]["Command"]
        self.assertTrue(cmd.startswith(
            "/usr/bin/env PATH=/opt/bin:/usr/bin /usr/local/bin/tidepool attach "), cmd)
        self.assertEqual(r.layout["path"], "/opt/bin:/usr/bin")

    def test_path_with_spaces_quoted(self):
        r = render(doc([session()]), path_env="/a b/bin:/usr/bin")
        cmd = r.profiles["Profiles"][0]["Command"]
        self.assertTrue(cmd.startswith("/usr/bin/env 'PATH=/a b/bin:/usr/bin' "), cmd)

    def test_no_path_no_env_prefix(self):
        for p in (None, ""):
            r = render(doc([session()]), path_env=p)
            self.assertTrue(r.profiles["Profiles"][0]["Command"].startswith(
                "/usr/local/bin/tidepool attach "))
            self.assertNotIn("path", r.layout)

    def test_unusable_path_dropped_not_session(self):
        for p in ("/a\x1b/bin", "/a$$b/bin", "/a\n/bin"):
            with self.subTest(path=p):
                r = render(doc([session()]), path_env=p)
                self.assertEqual(len(r.profiles["Profiles"]), 1)
                self.assertNotIn("PATH=", r.profiles["Profiles"][0]["Command"])
                self.assertNotIn("path", r.layout)
                self.assertEqual(r.skipped, [])

    def test_semantic_history_runs_tidepool_open(self):
        # Keys from iTerm2's iTermSemanticHistoryPrefsController.m (action,
        # text; "raw command"), read 2026-12-09.
        d = doc([session(host="host-b", path="/home/user/dev/my proj")])
        p = render(d, path_env="/opt/bin:/usr/bin",
                   config_path="/c/t.conf").profiles["Profiles"][0]
        self.assertEqual(p["Semantic History"], {
            "action": "raw command",
            "text": "/usr/bin/env PATH=/opt/bin:/usr/bin /usr/local/bin/tidepool open "
                    "--config=/c/t.conf -- host-b '/home/user/dev/my proj' \\1"})

    def test_semantic_history_without_path(self):
        p = render(doc([session()])).profiles["Profiles"][0]
        self.assertEqual(p["Semantic History"]["text"],
                         "/usr/local/bin/tidepool open -- host-a /home/user/dev/s \\1")

    def test_workspace_with_backslash_one_skipped(self):
        # iTerm2 would substitute the clicked text into it.
        r = render(doc([session(path="/home/user/a\\1b")]))
        self.assertEqual(r.profiles["Profiles"], [])
        self.assertEqual(len(r.skipped), 1)

    def test_tab_colour_in_every_mode(self):
        # A mode-less colour key alone makes iTerm2 turn off a parent's
        # separate light/dark colours (iTermDynamicProfileManager.m).
        d = doc([session(group=("a",))], groups=[("a",)])
        p = render(d).profiles["Profiles"][0]
        for suffix in ("", " (Light)", " (Dark)"):
            self.assertIs(p["Use Tab Color" + suffix], True)
            self.assertEqual(p["Tab Color" + suffix], p["Tab Color"])

    def test_name_backslash_escaped(self):
        p = render(doc([session(name="a\\b")])).profiles["Profiles"][0]
        self.assertEqual(p["Name"], "a\\\\b")

    def test_control_char_never_reaches_profiles(self):
        r = render(doc([session(name="a\x1bb")]))
        self.assertNotIn("\x1b", json.dumps(r.profiles))
        self.assertEqual(len(r.skipped), 1)


class CommandTest(unittest.TestCase):
    S = session(host="host-c", sandbox="alpha-1111aaaa", path="/home/user/dev/alpha",
                name="alpha @ host-c")

    def test_argv_exact(self):
        self.assertEqual(
            command_line(attach_argv(["/usr/local/bin/tidepool"], self.S)),
            "/usr/local/bin/tidepool attach --placeholder '--name=alpha @ host-c' "
            "--started-at=2026-12-01T08:00:00Z --attached-clients=0 "
            "-- host-c /home/user/dev/alpha")

    def test_config_passed_as_equals_form(self):
        argv = attach_argv(CMD, self.S, "/tmp/my conf")
        self.assertEqual(argv[1:3], ["attach", "--config=/tmp/my conf"])
        self.assertEqual(argv[3], "--placeholder")

    def test_optional_fields_omitted(self):
        s = session(started=None, clients=None)
        argv = attach_argv(CMD, s)
        self.assertEqual(argv, CMD + ["attach", "--placeholder", "--name=s-1", "--",
                                      "host-a", "/home/user/dev/s"])

    def test_round_trip_awkward_paths(self):
        for path in ("/w/with space", "/w/it's", '/w/say "hi"', "/w/$x", "/w/back\\slash",
                     "/w/(paren)", "/w/-dash", "/w/héllo", "/w/\\(1+1)"):
            with self.subTest(path=path):
                s = session(path=path, name="n\\(x)")
                argv = attach_argv(CMD, s)
                line = command_line(argv)
                back = shlex.split(line.replace("\\\\", "\\"))
                self.assertEqual(back, argv)
                self.assertNotIn("\\(", line.replace("\\\\", ""))

    def test_control_char_and_double_dollar_skipped(self):
        d = doc([session(sandbox="ok", name="ok"),
                 session(sandbox="nl", path="/w/a\nb"),
                 session(sandbox="dd", path="/w/$$X$$"),
                 session(sandbox="tab", path="/w/\tx")])
        r = render(d)
        self.assertEqual([t["sandbox"] for t in r.layout["tabs"]], ["ok"])
        self.assertEqual(len(r.skipped), 3)
        self.assertIn("host-a: nl: workspace /w/a\\x0ab cannot be put in an iTerm2 "
                      "command; no profile written", r.skipped[0])
        for m in r.skipped:
            self.assertNotIn("\n", m)

    def test_double_dollar_in_name_skipped(self):
        r = render(doc([session(name="a$$b")]))
        self.assertEqual(r.profiles["Profiles"], [])
        self.assertEqual(len(r.skipped), 1)


class PureTest(unittest.TestCase):
    def test_iterm_imports_pure(self):
        tree = ast.parse((ROOT / "tidepool" / "iterm.py").read_text("utf-8"))
        allowed = {"__future__", "dataclasses", "datetime", "json", "re", "shlex",
                   "typing", "uuid", "tidepool.listing", "tidepool.utctime",
                   "tidepool.containerpath"}
        mods = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                mods.update(a.name for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                mods.add(n.module)
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
                self.assertNotIn(n.func.id, ("open", "print"))
        self.assertLessEqual(mods, allowed)

    def test_interp_escape(self):
        self.assertEqual(interp_escape("a\\b"), "a\\\\b")
        self.assertTrue(iterm.GUID_PREFIX)


if __name__ == "__main__":
    unittest.main()
