# Step 01: Parse one host's print-state

Planned 2026-12-07 against `build` at `9edc6c2`. The step can be planned as briefed;
no rule of `CLAUDE.md` or convention of `PLAN.md` is relaxed. No decision in section 2
of `docs/DESIGN.md` is affected, and no open question in section 5 is needed.

## 1. Outcome

A `tidepool` package exists. `python3 -m tidepool` prints usage. The module
`tidepool/printstate.py` holds one pure function, `parse_print_state(raw: bytes)`,
that turns the raw stdout bytes of one host's `sandy --print-state light` into a
`HostState` (the host's attachable sessions, the daemon sessions it could not make
attachable with the reason, whether Docker was reachable, and the advisory `host_id`)
or raises a `PrintStateError` subclass that says precisely what was wrong: not one
JSON document (with the first bytes received, escaped and bounded), an unsupported
`schema_version` (naming received and supported), or a document whose shape breaks
sandy's schema 4 (naming the field). It does no I/O. Recorded fixtures, all derived
from sandy's spec until Dan supplies real output, live under
`tests/fixtures/print-state/`.

## 2. Findings

### What was read

- `docs/DESIGN.md`, `docs/SANDY-CONTRACTS.md`, `CLAUDE.md`, `PLAN.md`, the gate
  (`Makefile`, `tests/test_python_floor.py`) and the CI workflow. There is no package
  yet; `tests/` holds only the Python-floor guard. No earlier step plans exist (this
  step depends on none).
- Sandy's `SPEC_INTROSPECTION.md`, fetched on 2026-12-07 from
  `https://raw.githubusercontent.com/rappdw/sandy/main/SPEC_INTROSPECTION.md`, at
  sandy `main` commit `e6564970016fc13ba2b05b6728d13963d1912a7b` (committed
  2026-12-07T05:21:10Z), 1353 lines, sha256 `0d21e866150421d3bd703e1f697e0745615f31ceb40afc67f47b5fca4ffbf47c`. Its `--print-schema`
  sample is from sandy 2.12.0; `current_schema_version` is 4. Sections read:
  "Invocation", "Stream contract (guaranteed, 1.7.0)", "`--print-state`" (the full
  example and every field note), "Light mode", "Known consumers", "Schema versioning",
  "Open questions".

### What the spec says that the parser depends on

1. **Stream contract.** stdout is exactly one JSON document, stderr empty, for
   `--print-state` in both modes. A shell's start-up output before sandy runs is
   outside the contract ("Honest bound"). A strict parser may read stdout directly.
   The spec does not say whether the document ends with a newline; the parser must
   accept JSON whitespace around the document (RFC 8259 allows it).
2. **Light mode** (`--print-state light`) keeps the full shape but: `installed_images`
   is `[]`; `size_bytes` is `null`; `image_stale` is **absent** from each
   `running_containers[]` entry; `dangling_images`, `orphaned_containers`,
   `proxy_image_created`, `proxy_image_src`, `proxy_image_epoch` are `null`;
   `cross_session_inbound.user_settings` and `.workspace_settings` are
   `{"value": null, "status": "not_computed"}`; `sizes_computed` is `false`. Every
   other field is as in full mode. Any argument other than `light` gives full mode, so
   a full-mode document must also parse (it differs only in fields tidepool ignores).
3. **`running_containers` is `null`, not `[]`, when `docker_reachable` is `false`.**
   The spec says so twice: the `orphan_networks` note ("`null` when `docker_reachable`
   is `false` (matches the `running_containers: null` convention)") and open question
   3 ("return `"running_containers": null` with a `"docker_reachable": false` flag").
   Light mode derives both from one `docker ps`, whose exit status is the reachability
   signal.
4. **`sandbox` / `daemon` / `attached_clients`** are on every `running_containers[]`
   entry in both modes. `sandbox` is the join key to `sandboxes[].name`. `daemon` is a
   JSON bool. `attached_clients` is an int for daemon entries and `null` for others;
   `0` is a true value (during a `--start`, up to about 5 s before ready).
5. **`workspace_path` is `null` (never `""`) for a legacy sandbox** with no
   `WORKSPACE.json` marker; `workspace_exists` is then `null` too.
6. **`agents`** is marker-derived: `null` means the marker is absent, predates the
   field, or is unreadable (`marker.state` says which). A current sandy never writes it
   as a deliberate `null`. tidepool shows `null` as unknown and does not read `marker`
   in this step.
7. **`host_id` / `host_id_source`**: string or `null` each; advisory label only.
8. **`started_at`** is ISO-8601 UTC in the example (`2026-04-20T14:00:00Z`); the spec
   gives no further format guarantee for it. `updated_at` is ISO-8601 or `null`.
   `created_at`/`last_used_at` are `YYYY-MM-DDTHH:MM:SSZ`.
9. **Versioning.** Additive fields appear without a bump; consumers ignore unknown
   fields and gate on field presence. Schema 4 arrived in sandy 2.6.0, so every field
   above is present in any schema-4 document.

### Differences between the spec and `docs/SANDY-CONTRACTS.md`

| Point | `SANDY-CONTRACTS.md` says | The spec says | Effect on this step |
|---|---|---|---|
| `docker_reachable: false` | "the container list below is empty" | `running_containers` is `null` | Parser accepts `null` (and, defensively, `[]`) when `false`. The contracts doc is corrected in this step (Files). |
| `workspace_path` | not mentioned as nullable | `null` for a legacy sandbox | A daemon session on such a sandbox cannot be attached by `--workspace`; it is reported as unattachable, not dropped. Contracts doc gains a line. |
| Light-mode omissions | "light mode omits fields such as `image_stale` and `size_bytes`" | `image_stale` is absent; `size_bytes` is present as `null` | None for the parser (neither is read). Contracts doc wording corrected. |
| Full example | abridged | many more fields (`approvals`, `lock_*`, `marker`, `claude_sessions`, …) | Ignored as unknown/unused fields; the spec-example fixture carries them to prove that. |
| Version read at | 2.12.1-dev | 2.12.0 sample, `main` at `e6564970` | Same schema 4; no field tidepool reads changed. |

Nothing the step needs is missing from sandy's contracts, so no D2 negotiation is
raised. tidepool is not yet registered as a known consumer in sandy's spec; that is an
outward action for the operator, not a step (see Out of scope).

### Python behaviour checked (Python 3.13 here; all features exist in 3.9)

Run in this sandbox with `python3 -I`:

- `json.loads('\n {"a":1}\n\n')` succeeds: surrounding JSON whitespace is accepted.
- `json.loads('{"a":1} x')` raises `JSONDecodeError("Extra data …", pos=8)`; trailing
  form feed or U+00A0 also raise "Extra data". Good: trailing noise is rejected.
- `json.loads('\x1b]0;t\x07{"a":1}')` and `json.loads('')` raise "Expecting value".
- `json.loads('﻿{…}')` raises "Unexpected UTF-8 BOM" when given a `str`.
  **Dead end:** passing `bytes` to `json.loads` auto-detects UTF-16/32 and would accept
  input sandy never produces. Decode explicitly with `raw.decode("utf-8")` (strict) and
  pass the `str`.
- **`json.loads('{"a":NaN}')` succeeds by default** (also `Infinity`, `-Infinity`),
  which is not JSON. Pass `parse_constant=` a function that raises `ValueError`. That
  raises plain `ValueError`, not `JSONDecodeError`, so catch `ValueError` (the parent
  of `JSONDecodeError`) and also `RecursionError` (deeply nested input) and
  `UnicodeDecodeError` (a `ValueError` subclass too).
- `isinstance(True, int)` is `True`: every integer check must exclude `bool`
  (`schema_version: true` must not read as 1, `attached_clients: false` is not 0).
- `argparse.ArgumentParser(prog="tidepool").format_usage()` gives
  `usage: tidepool [-h]\n`. Without `prog`, `python3 -m tidepool` would print
  `__main__.py` as the program name.

### Not checkable here

Real `sandy --print-state light` output from Dan's hosts (no SSH or sandy here, by
rule). Fixtures are built from the spec instead; a Mac check compares them with real
output (Verification, "For Dan").

## 3. Files

| File | Purpose |
|---|---|
| `tidepool/__init__.py` | Package marker. A one-line docstring; nothing else (no version constant yet, that is step 08's). |
| `tidepool/__main__.py` | `python3 -m tidepool`: `raise SystemExit(main())` with `main` from `tidepool.cli`. |
| `tidepool/cli.py` | `main(argv=None) -> int`: an `argparse` parser with `prog="tidepool"` and no subcommands yet. |
| `tidepool/printstate.py` | The parser: data classes, error classes, `parse_print_state`, `escape_head`. Standard library only (`json`, `dataclasses`, `typing`). No I/O, no logging, no printing. |
| `tests/test_printstate.py` | Parser tests (section 6). |
| `tests/test_cli.py` | `python3 -m tidepool` tests. |
| `tests/fixtures/README.md` | Provenance of every fixture: spec-derived, from which document and commit, what was sanitised, light-mode rules applied; to be replaced or joined by real samples from Dan. |
| `tests/fixtures/print-state/light-spec-example.json` | The spec's full `--print-state` example converted to light mode and sanitised (exact content below). |
| `tests/fixtures/print-state/light-two-sessions.json` | A Linux host with two daemon sessions, one stopped sandbox, and a non-daemon container whose sandbox does exist. |
| `tests/fixtures/print-state/light-no-sessions.json` | Docker reachable, `running_containers: []`. |
| `tests/fixtures/print-state/light-docker-unreachable.json` | `docker_reachable: false`, `running_containers: null`. |
| `tests/fixtures/print-state/light-unattachable.json` | One good daemon session, one daemon session with no `sandboxes[]` entry, one daemon session whose sandbox has `workspace_path: null`. |
| `docs/SANDY-CONTRACTS.md` | Correct the three points in the differences table: `docker_reachable: false` gives `running_containers: null`; `workspace_path` may be `null` (legacy sandbox, then `workspace_exists` is `null`); light mode drops `image_stale` and reports `size_bytes` as `null`. Add "re-read at sandy `main` `e6564970`, 2026-12-07" to the header line. Change nothing else. |

`README.md` and `docs/DESIGN.md` do not change: nothing a user runs changes yet
(`python3 -m tidepool` only prints usage), and no design decision changes.

### Fixture content

All five are spec-derived. Sanitising rules: host labels `host-a`/`host-b`; user
`user`; macOS paths under `/Users/user/`, Linux under `/home/user/`; sandbox slugs are
`<basename>-<8 hex>` with made-up hex. Every file ends with one newline. Pretty-printed
with 2-space indent is fine; parsing does not depend on layout.

**`light-spec-example.json`** (macOS host). The spec's example verbatim except:
`sandy_home` → `/Users/user/.sandy`; `host_id` → `host-a`; every `/Users/<user>/…`
→ `/Users/user/…`; elided values (`"sha256:abc..."`, `"2026-04-15T..."`,
`"sha256:9f2c…"`, `"abc123..."`) replaced with complete placeholders; then light-mode
rules applied (Findings 2). The result, which the implementer writes exactly:

```json
{
  "schema_version": 4,
  "sandy_home": "/Users/user/.sandy",
  "host_id": "host-a",
  "host_id_source": "hostname",
  "installed_images": [],
  "sandboxes": [
    {
      "name": "zork-3dfda686",
      "path": "/Users/user/.sandy/sandboxes/zork-3dfda686",
      "workspace_path": "/Users/user/dev/foo/zork",
      "workspace_exists": true,
      "created_version": "0.11.2",
      "last_used_version": "0.11.4",
      "created_at": "2026-04-15T10:00:00Z",
      "last_used_at": "2026-04-20T14:45:00Z",
      "size_bytes": null,
      "feature_entries": {"notify": {"state": "started", "restarts": 0, "last_exit_code": null, "last_restart_at": null, "executable_present": true, "path": "/opt/sandy/features/notify/relay", "state_dir": "/Users/user/.sandy/sandboxes/zork-3dfda686/feature-state/notify"}},
      "agents": ["claude"],
      "image": {"name": "sandy-claude-code", "id": "sha256:0000000000000000000000000000000000000000000000000000000000000002", "project_layer": false},
      "agent_args_files": {"claude": false, "gemini": false, "codex": false, "opencode": false, "grok": false, "mirror": false},
      "features": ["notify"],
      "feature_problems": [],
      "agent_args": {},
      "agent_args_composed": {},
      "agent_wrappers": {},
      "claude_sessions": {"declared": [], "status": null},
      "marker": {"state": "present", "sandy_version": "2.7.0", "launched_at": "2026-04-20T14:00:00Z"},
      "cross_session_inbound": {
        "pinned": {"value": "accept", "source": "feature:notify", "status": "ok"},
        "user_settings": {"value": null, "status": "not_computed"},
        "workspace_settings": {"value": null, "status": "not_computed"}
      },
      "lock_held": true,
      "lock_holder_pid": "48211",
      "lock_holder_alive": true
    }
  ],
  "approvals": [
    {
      "workspace_hash": "0123456789abcdef",
      "workspace_path_hint": "/Users/user/dev/foo/zork",
      "approved_keys_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
      "approved_at": "2026-04-15T10:00:00Z"
    }
  ],
  "dockerfile_approvals": [
    {
      "workspace_hash": "0123456789abcdef",
      "workspace_path_hint": "/Users/user/dev/foo/zork",
      "context_sha256": "2222222222222222222222222222222222222222222222222222222222222222",
      "approved_at": "2026-04-16T09:30:00Z"
    }
  ],
  "docker_reachable": true,
  "running_containers": [
    {
      "id": "abc123",
      "name": "sandy-zork-3dfda686",
      "image": "sandy-full",
      "started_at": "2026-04-20T14:00:00Z",
      "sandbox": "zork-3dfda686",
      "daemon": true,
      "attached_clients": 1,
      "updated_at": "2026-04-20T13:30:00Z"
    },
    {
      "id": "def456",
      "name": "sandy-quux-99999999",
      "image": "sandy-claude-code",
      "started_at": "2026-04-20T13:00:00Z",
      "sandbox": "quux-99999999",
      "daemon": false,
      "attached_clients": null,
      "updated_at": null
    }
  ],
  "orphan_networks": 0,
  "dangling_images": null,
  "orphaned_containers": null,
  "proxy_image_created": null,
  "proxy_image_src": null,
  "proxy_image_epoch": null,
  "sizes_computed": false
}
```

The other four use the same full per-entry shape as above (every sandbox entry carries
the same set of keys as `zork-3dfda686`, with plausible values, so unknown fields are
exercised everywhere), with these entries and values that matter:

**`light-two-sessions.json`** (Linux host): `host_id: "host-b"`,
`host_id_source: "env"`, `docker_reachable: true`, `orphan_networks: 0`.

| sandboxes[] `name` | `workspace_path` | `workspace_exists` | `agents` | `last_used_at` |
|---|---|---|---|---|
| `alpha-1111aaaa` | `/home/user/dev/alpha` | `true` | `["claude"]` | `2026-11-30T09:00:00Z` |
| `beta-2222bbbb` | `/home/user/dev/beta` | `true` | `null` (with `marker.state: "present"`, `sandy_version: "2.6.0"`) | `2026-11-29T18:00:00Z` |
| `gamma-3333cccc` | `/home/user/dev/gamma` | `false` | `["claude", "codex"]` | `2026-10-01T12:00:00Z` |

| running_containers[] `name` | `sandbox` | `daemon` | `attached_clients` | `started_at` | `updated_at` |
|---|---|---|---|---|---|
| `sandy-alpha-1111aaaa` | `alpha-1111aaaa` | `true` | `0` | `2026-12-01T08:00:00Z` | `null` |
| `sandy-gamma-3333cccc` | `gamma-3333cccc` | `false` | `null` | `2026-12-01T07:00:00Z` | `null` |
| `sandy-beta-2222bbbb` | `beta-2222bbbb` | `true` | `2` | `2026-12-02T10:15:00Z` | `2026-12-03T04:00:00Z` |

(The non-daemon entry sits between the two daemon entries on purpose: the output must
keep `running_containers[]` order, alpha then beta.)

**`light-no-sessions.json`**: `host_id: "host-a"`, `docker_reachable: true`,
`running_containers: []`, `orphan_networks: 0`, the same three sandboxes as
`light-two-sessions.json` (macOS paths `/Users/user/dev/...` instead).

**`light-docker-unreachable.json`**: as `light-no-sessions.json` but
`docker_reachable: false`, `running_containers: null`, `orphan_networks: null`.

**`light-unattachable.json`**: `host_id: null`, `host_id_source: null`,
`docker_reachable: true`. Sandboxes: `alpha-1111aaaa` (as above) and
`legacy-4444dddd` with `workspace_path: null`, `workspace_exists: null`,
`agents: null`, `marker: {"state": "absent", "sandy_version": null, "launched_at": null}`.
Running, in this order: `sandy-alpha-1111aaaa` (daemon, `attached_clients: 1`),
`sandy-orphan-5555eeee` (`sandbox: "orphan-5555eeee"`, daemon, `attached_clients: 0`,
no `sandboxes[]` entry), `sandy-legacy-4444dddd` (daemon, `attached_clients: null`).

`tests/fixtures/README.md` states, for each file: "spec-derived from sandy
`SPEC_INTROSPECTION.md` at commit `e6564970` (2026-12-07), light-mode rules applied,
sanitised; not yet compared with real output". When Dan supplies a real sample, it is
added as `light-real-<hostkind>.json` after sanitising, not by editing these.

## 4. Interfaces

All in `tidepool/printstate.py`. Use `from __future__ import annotations` and
`typing.Optional`/`Tuple`; frozen dataclasses.

```python
SUPPORTED_SCHEMA_VERSION = 4
HEAD_LIMIT = 64          # bytes of raw output kept in a not-JSON error

@dataclass(frozen=True)
class Session:
    """A running daemon session that can be attached by workspace path."""
    sandbox: str                     # running_containers[].sandbox == sandboxes[].name
    container: Optional[str]         # running_containers[].name
    workspace_path: str              # never None here
    workspace_exists: Optional[bool]
    agents: Optional[Tuple[str, ...]]  # None = unknown; () is a real empty list
    attached_clients: Optional[int]  # None = unknown; 0 is real
    started_at: Optional[str]        # verbatim from sandy (UTC ISO-8601)
    updated_at: Optional[str]        # verbatim
    last_used_at: Optional[str]      # verbatim, from the sandboxes[] entry

NO_SANDBOX_ENTRY = "no-sandbox-entry"
WORKSPACE_UNKNOWN = "workspace-unknown"
DUPLICATE_SESSION = "duplicate-session"

@dataclass(frozen=True)
class Unattachable:
    """A running daemon session tidepool cannot attach to, and why."""
    sandbox: str
    container: Optional[str]
    reason: str                      # one of the three constants above
    message: str                     # one human sentence, see section 5
    attached_clients: Optional[int]
    started_at: Optional[str]
    updated_at: Optional[str]

@dataclass(frozen=True)
class HostState:
    schema_version: int              # always SUPPORTED_SCHEMA_VERSION today
    host_id: Optional[str]
    host_id_source: Optional[str]
    docker_reachable: bool
    sessions: Tuple[Session, ...]           # running_containers[] order
    unattachable: Tuple[Unattachable, ...]  # running_containers[] order

class PrintStateError(Exception):
    kind: str        # "not-json" | "unsupported-schema" | "bad-shape"
    message: str     # == str(error)

class NotJSONError(PrintStateError):        # kind "not-json"
    received_bytes: int                     # len(raw)
    head: str                               # escape_head(raw)
    detail: str                             # e.g. the JSONDecodeError msg with line/col

class UnsupportedSchemaError(PrintStateError):  # kind "unsupported-schema"
    received: object                        # the JSON value received, or None if absent
    supported: int                          # SUPPORTED_SCHEMA_VERSION

class ShapeError(PrintStateError):          # kind "bad-shape"
    path: str                               # e.g. "running_containers[2].daemon"

def parse_print_state(raw: bytes) -> HostState: ...
def escape_head(raw: bytes, limit: int = HEAD_LIMIT) -> str: ...
```

`kind` is a class attribute on each subclass; the others are set in `__init__`, which
also calls `super().__init__(message)`. Step 02 will turn a `PrintStateError` into a
host error entry using `kind` and `message`; nothing else needs to be stable.

`tidepool/cli.py`:

```python
def build_parser() -> argparse.ArgumentParser   # prog="tidepool", description one line
def main(argv: Optional[Sequence[str]] = None) -> int
```

Command-line surface after this step:

| Invocation | stdout | stderr | exit |
|---|---|---|---|
| `python3 -m tidepool` | nothing | the usage line (`usage: tidepool [-h]`) and one line saying no commands exist yet | 2 |
| `python3 -m tidepool -h` / `--help` | argparse help, starting `usage: tidepool` | nothing | 0 |
| `python3 -m tidepool anything` | nothing | argparse's error (`tidepool: error: unrecognized arguments: anything`) | 2 |

No config, environment variable or file is read.

## 5. Behaviour and edge cases

Order of checks in `parse_print_state`, each failing fast:

1. **Bytes to text.** `raw.decode("utf-8")` (strict). `UnicodeDecodeError` →
   `NotJSONError`. A UTF-8 BOM decodes to `﻿`, which `json.loads` then rejects:
   also `NotJSONError`. Do not strip anything.
2. **Text to one JSON value.** `json.loads(text, parse_constant=_reject_constant)`.
   Any `ValueError` (includes `JSONDecodeError`) or `RecursionError` → `NotJSONError`.
   JSON whitespace (space, tab, LF, CR) before and after the document is accepted
   because `json.loads` accepts it; nothing else is. **Never** search for `{`, strip a
   prefix, split lines, or retry on a substring: noise anywhere means the host is
   reported with its first bytes.
3. **Empty output** (`raw == b""`) is a `NotJSONError` with
   `detail == "empty output"`. Whitespace-only output falls out of step 2 as
   "Expecting value".
4. **Top level must be a JSON object.** Otherwise `ShapeError(path="$")`.
5. **`schema_version` first**, before any other field, so a future schema with a
   different shape reports the version, not a shape error. It must be an `int` (not
   `bool`) equal to 4. Anything else, including absent, `null`, `"4"`, `4.0`, `true`,
   `5` → `UnsupportedSchemaError(received=<value or None>)`. Message:
   `sandy --print-state reported schema_version 5; tidepool supports schema_version 4`,
   where the received value is rendered with `json.dumps` (so `"4"` shows quoted and
   absent shows `missing`: `… reported no schema_version; tidepool supports schema_version 4`).
6. **Fields read, with types.** Unknown fields anywhere are ignored. "Absent" and
   `null` are both `None` for nullable fields. A present value of the wrong type is a
   `ShapeError` naming the path and what was expected, e.g.
   `running_containers[1].daemon: expected true or false, got null`.

   | Field | Accepts | Absent / `null` |
   |---|---|---|
   | `host_id`, `host_id_source` | string | `None` |
   | `docker_reachable` | bool | `ShapeError`: sandy defines it as non-null, and the meaning of the session list depends on it |
   | `sandboxes` | list of objects | `ShapeError` |
   | `sandboxes[i].name` | non-empty string, unique within the list | `ShapeError` (duplicate → `ShapeError` at the second one's path, "duplicate sandbox name …") |
   | `running_containers` | list of objects; `null` | see 7 |
   | `running_containers[i].daemon` | bool | `ShapeError` (checked on every entry) |
   | `running_containers[i].sandbox` | non-empty string (checked on daemon entries only) | `ShapeError` |
   | `running_containers[i].name` | string (daemon entries) | `None` |
   | `running_containers[i].attached_clients` | int, not bool (daemon entries) | `None` |
   | `running_containers[i].started_at`, `.updated_at` | string (daemon entries) | `None` |
   | `sandboxes[i].workspace_path` | non-empty string (joined entries only) | `None` → unattachable, see 9; `""` → `ShapeError` (spec says never `""`) |
   | `sandboxes[i].workspace_exists` | bool (joined entries) | `None` |
   | `sandboxes[i].agents` | list of strings (joined entries) | `None`; `[]` → `()` |
   | `sandboxes[i].last_used_at` | string (joined entries) | `None` |

   Fields of non-daemon containers other than `daemon`, and fields of sandboxes no
   daemon session joins to (other than `name`), are not validated: tidepool does not
   use them and must not fail a host over them.
7. **`docker_reachable` and `running_containers` together.**
   - `true` with a list: parse the list.
   - `true` with `null` or absent: `ShapeError(path="running_containers")`, since sandy
     reports `null` only when Docker is unreachable.
   - `false` with `null`, absent, or `[]`: `HostState(docker_reachable=False,
     sessions=(), unattachable=())`. `[]` is accepted because
     `SANDY-CONTRACTS.md` described it that way and it carries the same meaning.
   - `false` with a non-empty list: `ShapeError(path="running_containers")`,
     "docker_reachable is false but running_containers is not empty". Never guess
     which one is right.
   - A host with `docker_reachable: false` must be distinguishable from a reachable
     host with no sessions by the `docker_reachable` field alone; the parser never
     folds the two together.
8. **Sessions.** Walk `running_containers` in order. Skip `daemon: false` entries
   entirely (not sessions, not unattachable), even when their sandbox has an entry.
   For each daemon entry, look up `sandbox` in a dict of `sandboxes[]` by `name`.
9. **Unattachable**, in `running_containers[]` order, each with one `message`:
   - no `sandboxes[]` entry → `NO_SANDBOX_ENTRY`,
     `"daemon session orphan-5555eeee is running but sandy lists no sandbox for it"`.
   - entry has `workspace_path` `null`/absent → `WORKSPACE_UNKNOWN`,
     `"daemon session legacy-4444dddd is running but sandy does not know its workspace path"`.
   - a second (or later) daemon entry for a sandbox already yielding a session or an
     unattachable entry → `DUPLICATE_SESSION`,
     `"daemon session alpha-1111aaaa is listed more than once; only the first is used"`.
     This keeps (host, sandbox) unique for step 02's key (D10).
10. **No normalising.** Timestamps and strings are carried verbatim; agents become a
    tuple in sandy's order. Do not convert times or check their format here (step 02
    owns the document's timestamps; renderers own display, D15).
11. **`escape_head(raw, limit=64)`**: take `raw[:limit]`; map each byte: `\` →
    `\\`, `\n` → `\n`, `\r` → `\r`, `\t` → `\t`, other bytes 0x20–0x7E → the
    character, every other byte → `\xHH` (two lowercase hex digits). If
    `len(raw) > limit`, append `...`. The result is pure printable ASCII, at most
    `4 * limit + 3` characters, and is deterministic. Escape bytes, not decoded
    characters, so invalid UTF-8 and a split multi-byte character at the cut are both
    safe.
12. **`NotJSONError` message**: exactly
    `f"output is not a single JSON document ({detail}); received {n} bytes, starting: {head}"`,
    where `detail` is the decoder's message (`str(exc)`, e.g.
    `Expecting value: line 1 column 1 (char 0)`), `"not valid UTF-8"` for a decode
    error, `"empty output"` for `b""`, or `"nested too deeply"` for
    `RecursionError`. For `b""` the head is the empty string.
13. **Purity.** No printing, logging, environment, clock or file access in
    `printstate.py`. The same bytes always give an equal result (frozen dataclasses
    compare by value).

## 6. Tests

All tests use `unittest`; fixtures are read from
`Path(__file__).resolve().parent / "fixtures" / "print-state"`. A small helper in
`tests/test_printstate.py` loads a fixture as a dict so tests can mutate it and
`json.dumps(...).encode()` it; noise cases prefix or suffix fixture bytes. No fake
executables are needed in this step. Every proof below runs the real parser on real
bytes; the inputs are spec-derived fixtures standing in for real sandy output (the
only fake), which the Mac check in section 7 closes.

`tests/test_printstate.py`:

| Criterion (brief, or added) | Tests | Proof against |
|---|---|---|
| Valid schema-4 output yields one session per `daemon: true` entry, joined to its sandbox for the workspace path; non-daemon containers are not sessions | `test_spec_example_yields_the_daemon_session` (whole `HostState` equals an expected literal: one `Session` for `zork-3dfda686` with `/Users/user/dev/foo/zork`, `attached_clients=1`, `agents=("claude",)`, `unattachable=()`); `test_two_sessions_in_container_order` (alpha then beta, all fields equal expected literals); `test_non_daemon_container_is_not_a_session_even_with_a_sandbox` (gamma absent from both tuples); `test_non_daemon_without_sandbox_is_not_reported` (quux absent from both tuples) | spec-derived fixtures, real parser |
| Unknown fields are ignored | `test_unknown_fields_ignored_everywhere`: add `"future_field": {"x": [1]}` at top level, in every sandbox and container entry of `light-two-sessions`, and assert the result equals the unmodified parse; plus the spec-example fixture itself (dozens of unread fields) | mutated fixture |
| `null` is unknown, not a default | `test_null_agents_is_none_not_claude` (beta: `agents is None`); `test_empty_agents_is_empty_tuple` (mutation `[]` → `()`, not `None`); `test_zero_attached_clients_is_distinct_from_null` (alpha `0`, beta `2`, and a mutation to `null` gives `None`; assert `0` result `is not None` and `!=` the null result); `test_null_optional_fields_come_through_as_none` (`host_id`, `host_id_source`, `workspace_exists`, `started_at`, `updated_at`, `last_used_at` set to `null` each give `None`); `test_absent_optional_fields_are_none` (same fields deleted) | mutated fixture |
| A `schema_version` other than 4 names received and supported | `test_schema_version_5_names_both` (error is `UnsupportedSchemaError`, `received == 5`, `supported == 4`, `"5"` and `"4"` in message); `test_schema_version_checked_before_shape` (`{"schema_version": 5}` alone gives the version error, not `ShapeError`); `test_schema_version_wrong_types` (subtests: absent, `null`, `"4"`, `4.0`, `true`, `3` all raise `UnsupportedSchemaError`; `true` proves the bool exclusion) | constructed input |
| Not exactly one JSON document gives a parse error with the first bytes, escaped and bounded; no searching inside the noise | `test_banner_before_json` (`b"Welcome to host-b\n" + fixture`); `test_osc_title_escape_before_json` (`b"\x1b]0;user@host-b: ~\x07" + fixture`, asserts `head` starts with `\\x1b]0;user@host-b: ~\\x07{`); `test_trailing_text_after_json` (`fixture + b"logout\n"`); `test_two_documents` (`fixture + fixture`); `test_empty_output` (`b""`: `received_bytes == 0`, `head == ""`, detail `empty output`); `test_whitespace_only`; `test_invalid_utf8`; `test_bom_before_json`; `test_nan_is_not_json` (`{"schema_version": NaN}` raises `NotJSONError`); `test_deep_nesting_is_not_json` (`b"[" * 100000`); `test_head_is_bounded` (10 000 noise bytes: `len(head) <= 4*64+3`, ends with `...`, `received_bytes == 10000`); `test_escape_head_exact` (one input covering `\\`, `\n`, `\r`, `\t`, `\x00`, `\x7f`, `\xff`, printable text, compared to an exact expected string; and a 64-byte input has no `...`, 65 bytes has); every not-JSON test asserts `isinstance(err, NotJSONError)`, `err.kind == "not-json"`, and that `err.head` appears in `str(err)` | constructed input around real fixture bytes |
| Surrounding JSON whitespace is accepted (added) | `test_leading_and_trailing_whitespace_accepted` (`b"\n  " + fixture + b"\r\n\n"` parses equal to the bare fixture) | constructed input |
| `docker_reachable: false` is reported as such, distinct from no sessions | `test_docker_unreachable_reported` (`docker_reachable is False`, no sessions); `test_no_sessions_is_reachable` (`docker_reachable is True`, no sessions); `test_unreachable_and_no_sessions_differ` (the two `HostState`s are unequal); `test_unreachable_with_empty_list_accepted`; `test_unreachable_with_containers_is_shape_error`; `test_reachable_with_null_containers_is_shape_error`; `test_docker_reachable_null_is_shape_error` | spec-derived fixtures and mutations |
| A daemon container with no `sandboxes[]` entry is reported, not dropped | `test_daemon_without_sandbox_is_unattachable` (`light-unattachable`: `orphan-5555eeee` in `unattachable` with `reason == NO_SANDBOX_ENTRY`, `attached_clients == 0`, container name, and its sandbox name in `message`); `test_good_session_survives_beside_unattachable` (alpha still in `sessions`) | spec-derived fixture |
| A daemon session whose sandbox has no workspace path is reported (added) | `test_null_workspace_path_is_unattachable` (`legacy-4444dddd`, `WORKSPACE_UNKNOWN`); `test_empty_workspace_path_is_shape_error` | fixture and mutation |
| Duplicate daemon entries keep (host, sandbox) unique (added) | `test_duplicate_daemon_entry_reported_once` (alpha's container appended again: one `Session`, one `Unattachable` with `DUPLICATE_SESSION`) | mutation |
| Wrong types are precise shape errors (added) | `test_shape_errors_name_the_field`, subtests each asserting `ShapeError` and exact `path`: top level is a list (`$`); `sandboxes` missing; `sandboxes[0].name` is `7`; duplicate sandbox name (`sandboxes[1].name`); `running_containers[0].daemon` is `"true"`; `running_containers[0].sandbox` missing on a daemon entry; `attached_clients` is `true`; `attached_clients` is `"1"`; `agents` is `"claude"`; `agents` is `["claude", 1]`; `started_at` is `0` | mutations |
| Unused fields of unused entries do not fail a host (added) | `test_unused_entries_not_validated` (non-daemon container with `attached_clients: "x"` and `sandbox: 5`, and an unjoined sandbox with `agents: 5`, still parse) | mutation |
| The parser is pure and deterministic (added) | `test_same_bytes_same_result` (two parses compare equal); `test_printstate_imports_no_io` (source of `tidepool/printstate.py` read and `ast`-walked: imports are a subset of `{"__future__", "dataclasses", "json", "typing"}`) | real source |
| Fixtures are sanitised (added, CLAUDE.md rule) | `test_fixtures_use_placeholder_paths_and_hosts`: every fixture parses without error; every string in every fixture that starts with `/Users/` or `/home/` starts with `/Users/user/` or `/home/user/`; every non-null `host_id` matches `host-[a-z]` | real fixture files |

`tests/test_cli.py` (runs the real interpreter with `subprocess.run([sys.executable,
"-m", "tidepool", ...], cwd=<repo root>, capture_output=True, text=True,
timeout=30)`; no `PATH` change needed since nothing external is run):

| Criterion | Tests | Proof against |
|---|---|---|
| `python3 -m tidepool` runs and prints usage | `test_no_arguments_prints_usage` (exit 2, stderr starts `usage: tidepool`, stdout empty); `test_help_exits_zero` (exit 0, stdout starts `usage: tidepool`); `test_unknown_argument_is_an_error` (exit 2, `tidepool: error:` in stderr) | real interpreter and package |
| `main()` is callable in-process (added, for later steps) | `test_main_without_arguments_returns_2` (`main([])` returns `2`, with stderr captured through `contextlib.redirect_stderr` and starting `usage: tidepool`); `test_main_help_exits_zero` (`main(["--help"])` raises `SystemExit` with code `0`, argparse's own behaviour, stdout captured) | real code |

`tests/test_python_floor.py` is not edited; it already covers the new files.

## 7. Verification

From the repository root:

```sh
make check                                  # whole gate; all tests pass, none skipped
python3 -m unittest tests.test_printstate tests.test_cli -v
python3 -m tidepool; echo "exit=$?"         # usage on stderr, exit=2
python3 -m tidepool --help; echo "exit=$?"  # help on stdout, exit=0
python3 -I -c "import ast,sys; ast.parse(open('tidepool/printstate.py').read(), feature_version=(3,9))"
git status --short                          # only the files in section 3
grep -rnE '/Users/[a-z]|/home/[a-z]' tests/fixtures | grep -vE '/Users/user/|/home/user/'   # no output
```

The verifier should also try a mutation of its own choosing in a scratch copy, for
example making the parser strip everything before the first `{`, or treating
`docker_reachable: false` like an empty list, and see the named tests go red.

**For Dan (a Mac check for step 09's list).** From a checkout of this branch on the
Mac, for each host kind (the Mac itself, the Spark, the Proxmox VM; replace `host-a`
with the SSH alias):

```sh
ssh host-a '~/.local/bin/sandy --print-state light' > /tmp/ps-host-a.json
python3 -c 'import sys; from tidepool.printstate import parse_print_state as p; s = p(open(sys.argv[1], "rb").read()); print(s.docker_reachable); [print(x.sandbox, x.workspace_path, x.attached_clients) for x in s.sessions]; [print("UNATTACHABLE", u.message) for u in s.unattachable]' /tmp/ps-host-a.json
```

Expected: `True`, then one line per `sandy --start` session running on that host
(slug, workspace path, attached-client count), and no `UNATTACHABLE` lines unless a
legacy sandbox is running. A `NotJSONError` here means that host's non-interactive
shell prints something before sandy; note the `starting:` text, which step 03 needs.
Then send one sample per host kind, with real host, user and path names replaced, so
it can be committed as `tests/fixtures/print-state/light-real-<kind>.json`.

## 8. Deviations

- **`docs/SANDY-CONTRACTS.md` is corrected** (three points, section 2 table), because
  it disagreed with sandy's spec on `running_containers` when Docker is unreachable,
  omitted that `workspace_path` can be `null`, and misdescribed `size_bytes` in light
  mode. Sandy's spec is the authority the contracts doc itself names. No section 2
  decision changes. The implementer makes the edit; the planner is limited to
  `steps/` and `docs/DESIGN.md`.
- **The brief's "attachable sessions" is split in two**: `sessions` (attachable) and
  `unattachable` (running daemon sessions that cannot be attached, with a reason). The
  brief only names the no-sandbox-entry case; `workspace_path: null` and duplicate
  daemon entries are added because both follow from the spec and from D10.
- **`docker_reachable: false` with `running_containers: []`** is accepted although the
  spec says `null`, to match what the contracts doc promised; it means the same.

`docs/DESIGN.md` is not changed.

## 9. Out of scope

- The merged multi-host document, host aliases, sorting across hosts, the document's
  `schema_version` and generation time, timestamp normalisation: step 02.
- SSH, the remote command line, the `~/.local/bin/sandy` path, timeouts, "sandy not
  found", the bash-5 message, and the config file: step 03. This step only provides
  the bytes-to-result function step 03 calls.
- `sandy --print-version` probing, `marker` interpretation, live status (D22).
- `tidepool --version`, subcommands, any user documentation change.
- Registering tidepool as a known consumer in sandy's spec (an issue in
  `rappdw/sandy`): outward, so the operator's to do once `rappdw/tidepool` exists.
- Rejecting duplicate JSON object keys: `json.loads` keeps the last; sandy never
  emits duplicates, and no acceptance criterion needs it.
