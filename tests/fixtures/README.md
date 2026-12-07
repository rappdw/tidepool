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
