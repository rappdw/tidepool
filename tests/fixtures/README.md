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
