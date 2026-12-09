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

When a real sample is supplied, sanitise it and add it as `light-real-<hostkind>.json`
rather than editing these.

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
