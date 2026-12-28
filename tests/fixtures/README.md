# Fixtures

## print-state/

Every file below is: spec-derived from sandy `SPEC_INTROSPECTION.md` at commit
`e6564970` (2026-12-07), light-mode rules applied, sanitised; not yet compared with
real output. Hosts are `host-a`/`host-b`, user is `user`, paths are under
`/Users/user/` or `/home/user/`, slugs have made-up hex.

| File | Content |
|---|---|
| `light-spec-example.json` | The spec's full example (macOS host), converted to light mode. |
| `light-two-sessions.json` | Linux host: two daemon sessions, one non-daemon container, three sandboxes. |
| `light-no-sessions.json` | Docker reachable, `running_containers: []`. |
| `light-docker-unreachable.json` | `docker_reachable: false`, `running_containers: null`. |
| `light-unattachable.json` | One good daemon session, one with no sandbox entry, one with `workspace_path: null`. |
| `light-container-path.json` | Step 15, spec-derived from sandy `dd72a4c` (not real output), placeholders only. One host (`host-a`), sixteen daemon sessions whose `container_workspace_path` is each of: a path, `/`, `null`, absent, and eleven refused values (relative, `..`, `.`, empty component, trailing `/`, C0 and C1 control characters, a number, a list, a lone surrogate, the empty string), plus a spaced path; and one non-daemon container whose odd value is ignored. Expected values in `steps/15-container-paths.md` 6.1. |
| `light-activity.json` | Step 14: one host (`host-a`), eleven daemon sessions with `activity` as each of: `waiting`, `working`, `idle`, `ended`, `null`, absent, an empty object, unknown values, a string (malformed), a bad `subagents_active`, an unreadable `since`; plus one non-daemon container whose `activity` is ignored. Times are against a document `generated_at` of `2026-12-07T12:00:00Z`. **Built from rappdw/sandy#685 and its comments (shape fixed for sandy 2.14.0), not from real output**: sandy has not shipped the field. |

When a real sample is supplied, sanitise it and add it as `light-real-<hostkind>.json`
rather than editing these.


Step 14 regenerated, additively: `merge/document-six-hosts.json` and `merge/document-grouped.json` gain `"activity": null` on each session; `iterm/layout-grouped.json` and `iterm/layout-misc.json` gain `"title"` on each tab. No other line changed.

## merge/

| File | Content |
|---|---|
| `document-six-hosts.json` | Golden tidepool document (`docs/DESIGN.md` 3.1), with `generated_at` fixed at `2026-12-07T12:00:00Z`. |

Built from six inputs, in this order: `host-c` from `light-two-sessions.json`;
`host-a` from `light-spec-example.json`; `host-d` from `light-unattachable.json`;
`host-e` from the noisy bytes `\x1b]0;user@host-e: ~\x07{"schema_version": 4}\n`
(a `not-json` failure); `host-f` from `light-docker-unreachable.json`; `host-g` from
`{"schema_version": 5}` (an `unsupported-schema` failure).

Regenerate only when the document format changes on purpose, and review the diff.
Regenerated in step 05: `group`, `display_name` on each session and a top-level `groups`
were added (additive; no other line changed).

| File | Content |
|---|---|
| `document-grouped.json` | Step 05 golden: `host-c` (`light-two-sessions.json`), `host-a` (`light-spec-example.json`), `host-d` (`light-unattachable.json`) with groups `work` (`alpha`) and `work/foo` (`/Users/*/dev/foo/*`), at `2026-12-07T12:00:00Z`. |

## gather/

| File | Content |
|---|---|
| `bash5-advice.txt` | Sandy's bash-5 advice as stderr (exit 1), approximated from sandy's `bash5 guard` script (2026-12-07): the first two lines are sandy's text with a sample version, the rest a sanitised stand-in for the macOS install hints. Not real output. |

## list/

| File | Content |
|---|---|
| `six-hosts.stdout.txt`, `six-hosts.stderr.txt` | Expected `tidepool list` output for `merge/document-six-hosts.json` at UTC-5. Written by hand from the step 03 plan, not generated; do not regenerate to make a test pass. Gained the NAME column in step 05 (rewritten by hand from that plan). |
| `grouped.stdout.txt` | Expected `tidepool list` output for `merge/document-grouped.json` at UTC-5 (group blocks). Hand-written from the step 05 plan. |

## iterm/

| File | Content |
|---|---|
| `profiles-grouped.json`, `layout-grouped.json` | Step 06 goldens: `tidepool.iterm.render_iterm` applied to `merge/document-grouped.json` with `tidepool_command=["/usr/local/bin/tidepool"]`, no `--config`, and UTC for the badge time, written with `dumps_json`. Generated once and reviewed by hand against `docs/DESIGN.md` 3.5 (groups `work` then `work/foo`, both `(0, 122, 255)`; `beta` last, no tab colour, tag `tidepool/no group`). Do not regenerate to make a test pass. |

## readme/

| File | Content |
|---|---|
| `tidepool.conf` | The README's worked-example config, byte-equal to its one example `ini` block (checked by `tests/test_docs.py`). |
| `host-a.json`, `host-b.json`, `mac.json` | Minimal schema-4 `--print-state light` documents (only the fields tidepool reads) behind the README's `console` examples. Invented: not derived from sandy's spec and not real output. |

Changing any of these means updating the README's examples (the test compares them byte for byte).

## start/

Inputs and golden results for `tidepool start`'s config edit (`tests/test_confedit.py`).
Placeholders only. The goldens were written by hand from the rule in
`steps/10-start-a-session.md` 5.4, not generated by the code under test.

| File | Content |
|---|---|
| `tidepool.conf` | Comments, blank lines, a continuation line, a comment inside a value's run, a group without `match`. |
| `sandy.expected` | The file after adding `/home/user/dev/tidepool` to `[group sandy]`: one line after the last continuation line. |
| `research.expected` | The file after adding `/home/user/dev/notes` to `[group research]`, which had no `match`: `match = ...` directly after the header. |
| `picker-host.json` | Step 12, invented, placeholders only. One host's `--print-state light` with the workspace-list edge cases (a duplicate path with a trailing slash, the Docker time form, a tie, null and unreadable times, a non-daemon container, and sandboxes that must not be offered). Expected result in `steps/12-workspace-picker.md` 5.6. |

## groups/

Step 11, invented, placeholders only (hosts `host-a`, `host-b`, `host-m`, user `user`). Minimal schema-4 documents with one unknown field (`path`) per sandbox.

| File | Content |
|---|---|
| `host-a.json` | Linux, Docker reachable. Sandboxes `sandy`, `sandy-ui`, `sandy-plugins`, `notes` (no `last_used_at`), `recipes`, `forge/api`, `forge/web`, `tidepool`, `zork` under `/home/user/dev`, plus `gone` (`workspace_exists: false`) and a legacy sandbox with a `null` path. Running: `sandy`, `sandy-ui`, `notes`, `tidepool`. |
| `host-b.json` | Linux, `docker_reachable: false`, `running_containers: null`, and sandboxes `sandy-ui` (the same path as host-a, newer), `blog` and three under `/home/user/work/acme`. |
| `host-m.json` | macOS paths: `forge/cli`, `forge/web/old`, `sandy`, `scratch` under `/Users/user`. All four running. |
| `tidepool.conf` | The configuration for the tests: hosts `host-a`, `host-b`, `host-m`, `host-c` (the tests make host-c unreachable) and groups `tools` and `research`. |
| `suggest.stdout.txt` | The expected `tidepool groups --suggest` stdout. Written by hand from the step 11 plan (5.2 to 5.6), not generated; do not regenerate to make a test pass. |
| `assist-accept.conf`, `assist-rename.conf`, `assist-split.conf`, `assist-merge.conf` | The expected configuration after each `--assist` pty run (`tests/test_assist_pty.py`). Written by hand from the plan (5.5, 5.8). |

`iterm/layout-misc.json` is `layout-grouped.json` with the ungrouped `beta` tab in the `misc` tab group and that group appended (colour `142, 142, 147`). Written by hand from the step 11 plan (4.7).

`readme/host-b.json` and `readme/mac.json` gained sandboxes that are not running (`forge/api`, `forge/web` on host-b, `forge/cli` on the Mac) for the README's `tidepool groups --suggest` example; no other README output changes.

Step 15 regenerated the merge goldens `merge/document-six-hosts.json` and `merge/document-grouped.json` additively: one `"container_workspace_path": null` line after `"activity": null` on every session.

## restart/

Step 20, `tidepool restart` (`tests/test_sandycmd.py`, `tests/test_restart*.py`). Spec-derived from sandy `v2.16.0` (`docs/SANDY-CONTRACTS.md` section 4), not real output; placeholders only. Each file is one line.

| File | Content |
|---|---|
| `schema-2.16.json` | `--print-schema`: `schema_version` 4, `sandy.version` `2.16.0`, `cli_flags` with `--print-state`, `--start`, `--restart`, `--update-sessions`, `--restore-sessions`; the `sub_options` are those sandy 2.16.0's script emits. |
| `schema-2.15.json` | `2.15.1`: no `--restart` or `--restore-sessions`, no `sub_options`. |
| `schema-label-old.json` | `sandy.version` `2.15.0` with 2.16.0's `sub_options` (supported: membership, not version). |
| `schema-label-new-no-subopts.json` | `sandy.version` `2.17.0`, the commands present, no `sub_options` (unsupported). |
| `schema-no-json.json` | `--update-sessions` without `--json`. |
| `schema-no-workspace.json` | `--restart` with `["--json"]` only. |
| `schema-v5.json` | `schema_version` 5. |
| `state-host-a.json` | `--print-state light`: daemon sessions `web-1a2b3c4d` (working since 13:02Z, one client) and `api-5e6f7a8b` (activity `null`), a daemon container `gone-0000aaaa` with no sandbox entry, and a non-daemon container. |
| `state-host-b.json` | One daemon session `web-1a2b3c4d`, with no `activity` key (an older sandy). |
| `state-empty.json` | Docker reachable, no containers. |
| `build-ok.json` | `--update-sessions --dry-run --json`: `current`, `built`, `held_back`, `skipped` (one image twice). |
| `build-failed.json` | `current` and a `failed` `sandy-codex`. |
| `build-unknown.json` | One `result` tidepool does not know. |
| `build-empty.json` | `results: []`. |
| `restart-restarted.json`, `restart-no-session.json`, `restart-refused.json`, `restart-failed.json`, `restart-unknown.json` | `--restart --json`: one result each (`restarted`, `no_session`, `refused`, `failed`, `rebooted`). |
| `restart-two.json` | Two results (unreadable for one workspace). |

## restore/

Step 22, `tidepool restore` (`tests/test_restore*.py`). Spec-derived from sandy `v2.16.0` (identical at `v2.17.0`; `docs/SANDY-CONTRACTS.md` sections 4.1 and 4.4), not real output; placeholders only. Each file is one line. `restart/schema-2.16.json`, `schema-2.15.json`, `schema-label-new-no-subopts.json`, `schema-v5.json` and `state-host-a.json` are reused.

| File | Content |
|---|---|
| `schema-no-yes.json`, `schema-no-dry-run.json`, `schema-no-json.json` | As `restart/schema-2.16.json`, with `--restore-sessions` lacking that one sub-option. |
| `plan-mixed.json` | `--restore-sessions --dry-run --json`: a `failed` record object, `restore`, `take_over`, `already_running`, `skip`. |
| `plan-two.json` | Two `restore`. |
| `plan-empty.json` | `results: []`. |
| `plan-already.json` | One `already_running`. |
| `plan-skip-only.json` | One `skip`. |
| `plan-outcome-value.json` | One `restored` (an outcome value in a plan). |
| `plan-unknown.json` | One `restore` and one `migrate`. |
| `plan-bad-entry.json` | `results: [42]`. |
| `run-mixed.json` | `--restore-sessions --yes --json`: the record object, `restored`, `taken_over`, `already_running`, `skipped`. |
| `run-two.json` | Two `restored`. |
| `run-skipped.json` | `restored` and `skipped` (`approval pending: dockerfile`). |
| `run-planned-value.json` | One `restore` (a plan value in a run). |
| `run-unknown.json` | One `resurrected`. |
| `run-empty.json` | `results: []`. |
