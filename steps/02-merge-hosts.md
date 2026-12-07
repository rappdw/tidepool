# Step 02: Merge hosts into the tidepool document

Planned 2026-12-07 against `build` at `3300881` (branch `step-02-merge-hosts`). The
step can be planned as briefed. No rule of `CLAUDE.md` or convention of `PLAN.md` is
relaxed, no decision in section 2 of `docs/DESIGN.md` is affected, and no open
question in section 5 is needed.

The document's format (the brief's "written description ... in `docs/DESIGN.md`
section 3") **has already been written by the planner** as `docs/DESIGN.md` §3.1. It
is the contract for this step: the implementer codes to it and does not change it
except to fix a disagreement with this plan, which the verifier must then see
explained in the step report.

## 1. Outcome

`tidepool/merge.py` turns a sequence of per-host results (each a parsed `HostState`
from step 01, or an error) into one plain JSON-ready `dict`: tidepool's own document,
`schema_version` 1, described in `docs/DESIGN.md` §3.1. Every host appears as a host
entry (status `ok` or `error`); every attachable session appears once, keyed by (host
alias, sandbox name); `host_id` is a label on the host entry only; the generation time
and every time from sandy are UTC `YYYY-MM-DDTHH:MM:SSZ`. A small module
`tidepool/utctime.py` holds the strict time parsing and formatting. Serialising is a
fixed function, so the same input gives byte-identical output apart from
`generated_at`, proved against a golden file. Nothing a user runs changes yet.

## 2. Findings

### What was read

- `CLAUDE.md`, `PLAN.md` (conventions, briefs 02, 03, 05, 06), `docs/DESIGN.md`,
  `docs/SANDY-CONTRACTS.md`, `steps/01-parse-print-state.md`, and the code as merged:
  `tidepool/printstate.py`, `tidepool/cli.py`, `tests/test_printstate.py`,
  `tests/test_python_floor.py`, `tests/fixtures/` (README and five print-state
  fixtures), `Makefile`, `.github/workflows/check.yml`.
- The code matches step 01's plan. What this step builds on:
  `parse_print_state(raw: bytes) -> HostState`; `HostState(schema_version, host_id,
  host_id_source, docker_reachable, sessions, unattachable)`; `Session` and
  `Unattachable` are frozen dataclasses with timestamps carried **verbatim** (step 01
  left normalisation to this step); `PrintStateError` has `kind`
  (`not-json` | `unsupported-schema` | `bad-shape`) and `message` (== `str(err)`).
  The parser already guarantees at most one session or unattachable entry per sandbox
  per host (`DUPLICATE_SESSION`).
- Sandy's `SPEC_INTROSPECTION.md`, fetched again 2026-12-07 from
  `https://raw.githubusercontent.com/rappdw/sandy/main/SPEC_INTROSPECTION.md`. Sandy
  `main` is now `026143148d2d` (2026-12-07T18:48:56Z), but the file is byte-identical
  to what step 01 read (sha256 `0d21e866…bf47c`, 1353 lines). Nothing in the contracts
  changed.

### Timestamps from sandy are not format-guaranteed

- `created_at`/`last_used_at` are guaranteed `YYYY-MM-DDTHH:MM:SSZ`, whole seconds,
  UTC, since sandy 2.4.0 (spec, "State emitter"). Before 2.4.0 the GNU branch carried
  nanoseconds and a fake `Z` on local time; schema 4 began at 2.6.0, so that cannot
  reach the parser.
- `started_at` has **no format statement** beyond the example `2026-04-20T14:00:00Z`.
  The spec says running containers come from `docker ps --filter label=sandy --format
  json`; Docker's own `CreatedAt` in that output is not ISO-8601, so how sandy forms
  `started_at` cannot be confirmed from the spec. `updated_at` is "ISO-8601" from a
  label sandy writes.
- `docs/SANDY-CONTRACTS.md` records `started_at` as "ISO-8601, UTC". So tidepool
  accepts ISO-8601 in a strict grammar, converts any offset to UTC, and turns
  anything else into `null` (unknown) **with a warning on the host entry**. It never
  parses Docker's or any other format by guessing. If real output turns out not to be
  ISO-8601, that is a gap to negotiate with sandy (D2), not to scrape around; the Mac
  check in section 7 looks for it.

### Python behaviour checked (Python 3.13 here; only 3.9 features planned)

Run with `python3 -I` in this sandbox:

- `datetime.fromisoformat` is **a dead end**: its docstring here says "most ISO 8601
  formats", but that is 3.11 and later; Python 3.9's documentation says it accepts
  only what `isoformat()` emits (no `Z`, fraction of exactly 3 or 6 digits). Parse
  with a regular expression and the `datetime(...)` constructor instead.
- **`\d` in a `str` regex matches non-ASCII digits** (`re.fullmatch(r'\d', '١')`
  matched). Use `[0-9]` (or `re.ASCII`).
- **`strftime('%Y')` does not zero-pad years below 1000** on glibc
  (`datetime(5,1,1).strftime('%Y-...')` gave `5-01-01...`). Format with
  `"%04d-%02d-%02dT%02d:%02d:%02dZ" % (...)`, not `strftime`.
- `datetime(2026,2,30)` raises `ValueError`; second `60` raises `ValueError`
  (no leap seconds); `timezone(timedelta(hours=24))` raises `ValueError`;
  `datetime(1,1,1,0,0,tzinfo=+01:00).astimezone(timezone.utc)` raises
  `OverflowError`. Catch `(ValueError, OverflowError)` and return "not a time".
- `json.dumps({"a": "é"}, ensure_ascii=True)` gives the ASCII escape backslash-u-00e9 inside the quotes. With `indent=2`,
  `json.dumps` uses separators `(",", ": ")` on every version from 3.4, so the golden
  bytes are the same on 3.9 and 3.13.
- `JSONDecodeError`'s message `Expecting value: line 1 column 1 (char 0)` appears in
  the golden file (through step 01's `NotJSONError` message). It is unchanged across
  3.9–3.13; if CI on a future 3.x ever changes it, the golden test names it.

### Not checkable here

Real `sandy --print-state light` from Dan's hosts (no SSH or sandy here, by rule).
Especially the real form of `started_at`. Covered by a Mac check (section 7).

## 3. Files

| File | Change |
|---|---|
| `tidepool/utctime.py` | New. Strict ISO-8601 parsing and UTC formatting. Imports only `__future__`, `datetime`, `re`, `typing`. No clock. |
| `tidepool/merge.py` | New. `HostError`, `HostResult`, `build_document`, `dumps_document`, `DOCUMENT_SCHEMA_VERSION`. Imports only `__future__`, `dataclasses`, `datetime`, `json`, `typing`, `tidepool.printstate`, `tidepool.utctime`. No clock, no I/O. |
| `tests/test_utctime.py` | New. Section 6. |
| `tests/test_merge.py` | New. Section 6. |
| `tests/fixtures/merge/document-six-hosts.json` | New golden file, exact content in section 4.4. |
| `tests/fixtures/README.md` | Add a `## merge/` section: the golden file, the six inputs it is built from (table in 4.4), `generated_at` fixed at `2026-12-07T12:00:00Z`, and "regenerate only when the document format changes on purpose, and review the diff". |
| `docs/DESIGN.md` | §3.1 already written by the planner (see top). No further change unless a disagreement is found. |

Not changed: `tidepool/printstate.py`, `tidepool/cli.py`, `README.md` (no user-visible
command changes), `docs/SANDY-CONTRACTS.md`, every existing test.

## 4. Interfaces

### 4.1 `tidepool/utctime.py`

```python
from __future__ import annotations
from datetime import datetime
from typing import Optional

def parse_utc(text: str) -> Optional[datetime]: ...
def format_utc(moment: datetime) -> str: ...
def normalize_utc(text: Optional[str]) -> Optional[str]: ...
```

- `parse_utc`: `text` must fully match (`re.fullmatch`)
  `([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})`.
  Uppercase `T` and `Z` only; no space separator, no `+0000`, no missing seconds, no
  surrounding whitespace. Offset hours 00–23 and minutes 00–59. Build
  `datetime(y, mo, d, h, mi, s, tzinfo=tz)` (the fraction is ignored, i.e. truncated),
  then `.astimezone(timezone.utc)`. Returns an aware UTC `datetime`, or `None` if the
  grammar fails or the constructor/conversion raises `ValueError`/`OverflowError`.
  A non-`str` argument raises `TypeError`.
- `format_utc`: `moment` must be aware (`tzinfo` set and `utcoffset()` not `None`),
  else `ValueError("... must be timezone-aware ...")`. Convert to UTC, then return
  `"%04d-%02d-%02dT%02d:%02d:%02dZ"`; microseconds are dropped (truncated).
- `normalize_utc`: `None` → `None`; otherwise `format_utc(parse_utc(text))` or `None`
  when `parse_utc` gives `None`.

Examples the tests pin: `2026-04-20T14:00:00Z` → same; `2026-04-20T14:00:00.999999999Z`
→ `2026-04-20T14:00:00Z`; `2026-01-01T00:30:00+01:00` → `2025-12-31T23:30:00Z`;
`2026-04-20T09:00:00-05:00` → `2026-04-20T14:00:00Z`;
`2026-04-20T14:00:00+00:00` → `2026-04-20T14:00:00Z`; `None` → `None`. Each of these
→ `None`: `""`, `2026-04-20 14:00:00 -0700 PDT`, `2026-04-20T14:00:00` (no zone),
`2026-04-20T14:00Z`, `2026-04-20t14:00:00z`, `2026-04-20T14:00:00+0000`,
`2026-02-30T00:00:00Z`, `2026-04-20T14:00:60Z`, `2026-04-20T14:00:00+24:00`,
`0001-01-01T00:00:00+01:00` (overflow), `٢٠٢٦-04-20T14:00:00Z` (non-ASCII digits),
` 2026-04-20T14:00:00Z` (leading space), `2026-04-20T14:00:00.Z`.
`format_utc(datetime(5,1,1,tzinfo=timezone.utc))` → `0005-01-01T00:00:00Z`.

### 4.2 `tidepool/merge.py`

```python
from __future__ import annotations
DOCUMENT_SCHEMA_VERSION = 1

@dataclass(frozen=True)
class HostError:
    kind: str       # non-empty; open set (step 01's three kinds today, step 03 adds more)
    message: str    # non-empty; one human sentence

@dataclass(frozen=True)
class HostResult:
    alias: str                        # the SSH alias; non-empty
    state: Optional[HostState] = None
    error: Optional[HostError] = None

    @classmethod
    def from_output(cls, alias: str, raw: bytes) -> "HostResult": ...

def build_document(results: Sequence[HostResult], generated_at: datetime) -> Dict[str, Any]: ...
def dumps_document(document: Mapping[str, Any]) -> str: ...
```

- `HostError.__post_init__`: `kind` and `message` must each be a non-empty `str`,
  else `ValueError`.
- `HostResult.__post_init__`: `alias` must be a non-empty `str`; exactly one of
  `state` / `error` is not `None`; else `ValueError`. (`state` must be a `HostState`,
  `error` a `HostError`; otherwise `TypeError`.)
- `HostResult.from_output(alias, raw)`: `parse_print_state(raw)`; on success
  `HostResult(alias, state=...)`; on `PrintStateError` as `e`,
  `HostResult(alias, error=HostError(e.kind, e.message))`. Catches only
  `PrintStateError`. This is the single place step 03 turns bytes into a result;
  step 03 builds `HostError` directly for SSH/sandy failures.
- `build_document(results, generated_at)`: pure. Returns a fresh `dict` (fresh lists
  inside; callers may mutate without affecting later calls) with exactly the shape in
  `docs/DESIGN.md` §3.1 and the key order given there. `generated_at` goes through
  `format_utc` (so a naive datetime raises `ValueError`). Raises `ValueError` naming
  the alias if two results share an alias, and `ValueError` naming host and sandbox if
  two sessions share (alias, sandbox) (impossible from the parser, guarded for
  hand-built `HostState`s).
- `dumps_document(document)`: `json.dumps(document, indent=2, ensure_ascii=True,
  allow_nan=False) + "\n"`. No `sort_keys` (key order is the built order).

### 4.3 Document shape

As `docs/DESIGN.md` §3.1, exactly. Key order, for the implementer:

- top: `schema_version`, `generated_at`, `hosts`, `sessions`.
- host: `alias`, `status`, `error`, `host_id`, `host_id_source`, `docker_reachable`,
  `unattachable`, `warnings`.
- error: `kind`, `message`.
- unattachable: `sandbox`, `container`, `reason`, `message`, `attached_clients`,
  `started_at`, `updated_at`.
- session: `host`, `sandbox`, `workspace_path`, `workspace_exists`, `agents`,
  `attached_clients`, `started_at`, `updated_at`, `last_used_at`, `container`.

`agents` is a JSON list (from the tuple) or `null`. Strings other than times are
carried unchanged.

### 4.4 The golden file

`tests/fixtures/merge/document-six-hosts.json` is `dumps_document(build_document(R,
datetime(2026, 12, 7, 12, 0, 0, tzinfo=timezone.utc)))` where `R` is, in this order:

| alias | result | what it proves |
|---|---|---|
| `host-c` | `from_output` of `light-two-sessions.json` | label (`host_id` `host-b`) differs from alias; sessions sorted by sandbox |
| `host-a` | `from_output` of `light-spec-example.json` | hosts keep input order (not alphabetical) |
| `host-d` | `from_output` of `light-unattachable.json` | `alpha-1111aaaa` also on `host-c`: two sessions; unattachable sorted; `host_id` `null` |
| `host-e` | `from_output(b'\x1b]0;user@host-e: ~\x07{"schema_version": 4}\n')` | failed host with first bytes; others unaffected |
| `host-f` | `from_output` of `light-docker-unreachable.json` | Docker unreachable is `ok` with `docker_reachable: false`; same label `host-a` as another host |
| `host-g` | `from_output(b'{"schema_version": 5}\n')` | second failure kind |

The implementer writes this file **by hand from this plan**, not by running the new
code (the expected bytes were produced independently by the planner with a throwaway
prototype; sha256 of the file below, with its final newline,
`05317fe2c925e2360f80942c724efe1029669d6e53f0fd70c9f8859a6153edd7`, 4,062 bytes;
the block below, written to the file followed by one newline, has that hash):

```json
{
  "schema_version": 1,
  "generated_at": "2026-12-07T12:00:00Z",
  "hosts": [
    {
      "alias": "host-c",
      "status": "ok",
      "error": null,
      "host_id": "host-b",
      "host_id_source": "env",
      "docker_reachable": true,
      "unattachable": [],
      "warnings": []
    },
    {
      "alias": "host-a",
      "status": "ok",
      "error": null,
      "host_id": "host-a",
      "host_id_source": "hostname",
      "docker_reachable": true,
      "unattachable": [],
      "warnings": []
    },
    {
      "alias": "host-d",
      "status": "ok",
      "error": null,
      "host_id": null,
      "host_id_source": null,
      "docker_reachable": true,
      "unattachable": [
        {
          "sandbox": "legacy-4444dddd",
          "container": "sandy-legacy-4444dddd",
          "reason": "workspace-unknown",
          "message": "daemon session legacy-4444dddd is running but sandy does not know its workspace path",
          "attached_clients": null,
          "started_at": "2026-12-01T10:00:00Z",
          "updated_at": null
        },
        {
          "sandbox": "orphan-5555eeee",
          "container": "sandy-orphan-5555eeee",
          "reason": "no-sandbox-entry",
          "message": "daemon session orphan-5555eeee is running but sandy lists no sandbox for it",
          "attached_clients": 0,
          "started_at": "2026-12-01T09:00:00Z",
          "updated_at": null
        }
      ],
      "warnings": []
    },
    {
      "alias": "host-e",
      "status": "error",
      "error": {
        "kind": "not-json",
        "message": "output is not a single JSON document (Expecting value: line 1 column 1 (char 0)); received 41 bytes, starting: \\x1b]0;user@host-e: ~\\x07{\"schema_version\": 4}\\n"
      },
      "host_id": null,
      "host_id_source": null,
      "docker_reachable": null,
      "unattachable": [],
      "warnings": []
    },
    {
      "alias": "host-f",
      "status": "ok",
      "error": null,
      "host_id": "host-a",
      "host_id_source": "hostname",
      "docker_reachable": false,
      "unattachable": [],
      "warnings": []
    },
    {
      "alias": "host-g",
      "status": "error",
      "error": {
        "kind": "unsupported-schema",
        "message": "sandy --print-state reported schema_version 5; tidepool supports schema_version 4"
      },
      "host_id": null,
      "host_id_source": null,
      "docker_reachable": null,
      "unattachable": [],
      "warnings": []
    }
  ],
  "sessions": [
    {
      "host": "host-c",
      "sandbox": "alpha-1111aaaa",
      "workspace_path": "/home/user/dev/alpha",
      "workspace_exists": true,
      "agents": [
        "claude"
      ],
      "attached_clients": 0,
      "started_at": "2026-12-01T08:00:00Z",
      "updated_at": null,
      "last_used_at": "2026-11-30T09:00:00Z",
      "container": "sandy-alpha-1111aaaa"
    },
    {
      "host": "host-c",
      "sandbox": "beta-2222bbbb",
      "workspace_path": "/home/user/dev/beta",
      "workspace_exists": true,
      "agents": null,
      "attached_clients": 2,
      "started_at": "2026-12-02T10:15:00Z",
      "updated_at": "2026-12-03T04:00:00Z",
      "last_used_at": "2026-11-29T18:00:00Z",
      "container": "sandy-beta-2222bbbb"
    },
    {
      "host": "host-a",
      "sandbox": "zork-3dfda686",
      "workspace_path": "/Users/user/dev/foo/zork",
      "workspace_exists": true,
      "agents": [
        "claude"
      ],
      "attached_clients": 1,
      "started_at": "2026-04-20T14:00:00Z",
      "updated_at": "2026-04-20T13:30:00Z",
      "last_used_at": "2026-04-20T14:45:00Z",
      "container": "sandy-zork-3dfda686"
    },
    {
      "host": "host-d",
      "sandbox": "alpha-1111aaaa",
      "workspace_path": "/home/user/dev/alpha",
      "workspace_exists": true,
      "agents": [
        "claude"
      ],
      "attached_clients": 1,
      "started_at": "2026-12-01T08:00:00Z",
      "updated_at": null,
      "last_used_at": "2026-11-30T09:00:00Z",
      "container": "sandy-alpha-1111aaaa"
    }
  ]
}
```

(In the file, the `host-e` message contains the JSON escapes exactly as shown: `\\x1b`
in the file is the two characters `\x1b` after JSON decoding, because step 01's
`escape_head` produces a literal backslash.) If the implementer's output differs from
this file, the code is wrong or this plan is; the implementer must not "fix" the
golden file by regenerating it. A genuine plan error is reported in the step report,
with the diff.

## 5. Behaviour and edge cases

1. **Host entries for every result, in input order.** Step 03 must pass results in
   config order even though it gathers in parallel; the document never sorts hosts.
   (Decision taken here: config order is the operator's own ordering. Sorting by alias
   was the alternative.)
2. **Failed host** (`error` set): `status "error"`, `error {kind, message}`,
   `host_id`, `host_id_source`, `docker_reachable` all `null`, `unattachable []`,
   `warnings []`. It contributes no sessions. It never raises and never affects other
   hosts.
3. **Answered host** (`state` set): `status "ok"`, `error null`, `host_id` and
   `host_id_source` from the state (`None` → `null`), `docker_reachable` from the
   state (`false` is kept and is distinct from `true` with no sessions; it is not an
   error).
4. **Identity is the alias.** Sessions carry `host` = alias, never `host_id`. Two
   hosts with the same `host_id` (or both `null`) stay separate. The same `sandbox` on
   two aliases gives two session entries. No composite string key is emitted (it would
   need an escaping rule); renderers key on the pair.
5. **Session order:** hosts' input order, then `sandbox` by Python string comparison
   (code points, locale-independent). Not sandy's `running_containers[]` order, which
   follows `docker ps` and changes as containers start and stop; a stable order keeps
   later front ends (step 06 tabs) from reshuffling on refresh.
6. **Unattachable order:** `sorted(..., key=lambda u: u.sandbox)` (stable, so
   duplicate-session entries keep sandy's order after the first).
7. **Times.** Every time field of a session (`started_at`, `updated_at`,
   `last_used_at`) and of an unattachable entry (`started_at`, `updated_at`) goes
   through `normalize_utc`. When sandy gave a non-`null` value that does not parse,
   the field is `null` and the host gets one warning string, exactly
   `f"{sandbox}: {field} {shown} is not an ISO-8601 time; shown as unknown"`,
   where `shown` is `json.dumps(v if len(v) <= 64 else v[:64] + "...")` (default
   `ensure_ascii=True`, so control and non-ASCII characters are escaped and the text is
   bounded). Warnings are ordered: sessions in their output order, then unattachable
   entries in their output order; within one entry, fields in the order listed above.
   `null` from sandy is `null` with no warning.
8. **`generated_at`** is the caller's value, formatted by `format_utc`; the module
   never reads the clock. Step 03 will pass `datetime.now(timezone.utc)`.
9. **Validation raises, it does not report.** A duplicate alias or a non-`HostResult`
   in `results` is a programming error in the caller (the config loader rejects
   duplicate aliases in step 03), so it raises `ValueError`/`TypeError` rather than
   producing a host entry.
10. **Empty input** (`[]`) gives `{"schema_version": 1, "generated_at": ..., "hosts":
    [], "sessions": []}`. Whether zero configured hosts is a user error is step 03's
    call.
11. **No front-end data** (D9): no display names, groups, colours, GUIDs or short
    workspace names in the document. Step 05 adds group path and display name
    additively; step 06 derives GUIDs from (`host`, `sandbox`).
12. **Purity:** no printing, logging, environment, clock or file access in
    `merge.py` or `utctime.py`.

## 6. Tests

All `unittest`. Fixtures are read from `tests/fixtures/` relative to the test file.
**No fakes or fake executables are needed:** every input is the real step 01 parser
run on recorded spec-derived fixture bytes (the only stand-in for real sandy output,
closed by the Mac check), or a hand-built `HostResult`. Every proof below runs the
real merge and time code.

### `tests/test_merge.py`

| Criterion (brief, or added) | Tests | Proof against |
|---|---|---|
| Sessions keyed by (host alias, sandbox name); same sandbox on two hosts gives two sessions | `test_same_sandbox_on_two_hosts_is_two_sessions`: `host-c` ← two-sessions, `host-d` ← unattachable; exactly two entries with `sandbox == "alpha-1111aaaa"`, hosts `{"host-c","host-d"}`, and their `attached_clients` differ (0 and 1), proving neither overwrote the other. `test_same_fixture_under_two_aliases`: the same bytes under `host-x` and `host-y` give 4 sessions, pairs `(host, sandbox)` all distinct. `test_duplicate_session_in_hand_built_state_raises` | spec fixtures, real parser and merge |
| A failed host appears as a host entry with its error; the other hosts' sessions are all present | `test_failed_host_has_entry_and_others_survive`: three hosts, the middle one noisy bytes; its entry is `status "error"`, `error.kind "not-json"`, the message contains the escaped head `\x1b]0;`, the null/empty fields per 5.2; the session list equals the one built from the two good hosts alone. `test_every_failure_kind_passes_through` (subtests: `not-json`, `unsupported-schema`, `bad-shape` from real bytes, and a hand-built `HostError("unreachable", "...")` whose kind the merge does not know); `test_all_hosts_failed` (no sessions, every host entry present) | real parser on constructed bytes |
| The document carries `schema_version` and `generated_at` in UTC ISO-8601 with `Z` | `test_schema_version_is_1` (`doc["schema_version"] == 1` and is an `int` not `bool`); `test_generated_at_is_utc_z` (an aware datetime at `+05:30` with microseconds gives the UTC instant, whole seconds, trailing `Z`, matching `^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$`); `test_naive_generated_at_raises` | real code |
| Deterministic apart from the generation time; golden file | `test_matches_golden_file`: `dumps_document(build_document(R, 2026-12-07T12:00:00Z))` equals the file's text exactly (string equality, not parsed). `test_same_input_differs_only_in_generated_at`: two builds an hour apart; with `generated_at` removed the dicts are equal, and the dumps differ only on the `generated_at` line. `test_container_order_does_not_change_output`: two-sessions with `running_containers` reversed (dict mutation) gives an equal document. `test_host_order_is_input_order`: reversing `R` reverses `hosts` and regroups `sessions` by host accordingly, and within a host sandboxes are still sorted. `test_build_returns_fresh_objects` (mutating one result does not change the next) | real code, golden independently written |
| `host_id` is a label; identity is the alias (brief) | `test_host_id_is_label_alias_is_identity`: `host-a` ← spec-example and `host-f` ← docker-unreachable both have `host_id "host-a"` and stay two host entries; `host-c`'s entry has `host_id "host-b"` while its sessions say `host "host-c"`; no session entry has a `host_id` key; `host-d` with `host_id null` still has its sessions | spec fixtures |
| Duplicate aliases rejected (added) | `test_duplicate_alias_raises` (message names the alias) | real code |
| `HostResult` invariants (added) | `test_host_result_needs_exactly_one_of_state_or_error` (both / neither / empty alias → `ValueError`); `test_host_error_needs_kind_and_message`; `test_from_output_success_and_failure` (state equals `parse_print_state` of the same bytes; failure copies `kind` and `message` of the raised error) | real code |
| Docker unreachable is not an error and not "no sessions" (added) | `test_docker_unreachable_is_ok_and_distinct`: `host-f` entry `status "ok"`, `docker_reachable false`; a host from `light-no-sessions.json` has `docker_reachable true`; both have no sessions; the two host entries differ only in `alias` and `docker_reachable` (and `host_id` fields if any differ) | spec fixtures |
| Times normalised to UTC `Z`; bad times become unknown with a warning (added, D15) | `test_session_times_are_normalised`: mutate two-sessions so alpha's `started_at` is `2026-12-01T09:00:00.123456789+01:00` and beta's `updated_at` is `2026-12-03T04:00:00.5Z`; output `2026-12-01T08:00:00Z` and `2026-12-03T04:00:00Z`, no warnings. `test_unparseable_time_is_null_with_warning`: alpha's `started_at` `"2026-12-01 08:00:00 +0000 UTC"` → `null` and `warnings == ['alpha-1111aaaa: started_at "2026-12-01 08:00:00 +0000 UTC" is not an ISO-8601 time; shown as unknown']`; sessions still present. `test_long_bad_time_is_bounded_in_warning` (a 200-char value appears as its first 64 chars plus `...`). `test_unattachable_times_normalised` (orphan's `started_at` with `+00:00` → `Z`). `test_null_time_has_no_warning` | mutated fixtures through the real parser |
| `null` stays unknown through the merge (added) | `test_nulls_survive`: beta's `agents` is `null`, alpha's `attached_clients` is `0` (not `null`) and `updated_at` is `null`; `[]` agents (mutation) is `[]` | spec fixtures |
| Empty input (added) | `test_no_hosts` (exact dict per 5.10) | real code |
| Serialisation (added) | `test_dumps_is_ascii_and_ends_with_newline`: a workspace path with `é` (mutation) appears in the text as the six ASCII characters backslash-u-0-0-e-9, the output `isascii()` (`str.isascii` exists since 3.7), ends with exactly one `\n`, and `json.loads` of it equals the dict | real code |
| Shape matches `docs/DESIGN.md` §3.1 (added) | `test_every_entry_has_exactly_the_documented_keys`: on the golden build, the top level, every host entry, every error object, every unattachable entry and every session entry have exactly the key lists of 4.3, in that order (`list(d)`) | real code |
| Purity (added) | `test_merge_and_utctime_import_no_io`: `ast`-walk both sources; imports ⊆ the sets in section 3; no attribute or name `now`, `utcnow`, `today`, `time`, `open`, `print` referenced | real source |
| Golden fixture is sanitised (added, CLAUDE.md rule) | `test_golden_uses_placeholders`: every string in the golden file starting `/Users/` or `/home/` starts `/Users/user/` or `/home/user/`; every `alias` and non-null `host_id` matches `^host-[a-z]$` | real file |

### `tests/test_utctime.py`

| Criterion | Tests | Proof against |
|---|---|---|
| Accepted forms normalise to UTC whole seconds with `Z` | `test_accepted_forms` (subtests: every accepted example in 4.1, exact output) | real code |
| Everything else is unknown, never guessed | `test_rejected_forms` (subtests: every rejected example in 4.1 gives `None` from both `parse_utc` and `normalize_utc`) | real code |
| `parse_utc` returns aware UTC | `test_parse_returns_aware_utc` (`utcoffset() == timedelta(0)`) | real code |
| `format_utc` | `test_format_converts_and_truncates` (`+05:30`, 999999 µs); `test_format_pads_small_years` (`0005-01-01T00:00:00Z`); `test_format_rejects_naive` | real code |
| `normalize_utc(None)` | `test_none_is_none` | real code |

No existing test is edited. `tests/test_python_floor.py` already covers the new files.

## 7. Verification

From the repository root:

```sh
make check                                         # whole gate; nothing skipped
python3 -m unittest tests.test_merge tests.test_utctime -v
sha256sum tests/fixtures/merge/document-six-hosts.json
#   expect 05317fe2c925e2360f80942c724efe1029669d6e53f0fd70c9f8859a6153edd7
python3 -I -c "import ast;[ast.parse(open(f).read(),feature_version=(3,9)) for f in ('tidepool/merge.py','tidepool/utctime.py')]"
git status --short    # only the files in section 3 (and steps/02-merge-hosts.md, docs/DESIGN.md)
grep -rnE '/Users/[a-z]|/home/[a-z]' tests/fixtures | grep -vE '/Users/user/|/home/user/'   # no output
```

The verifier should also try mutations in a scratch copy and see the named tests go
red: key sessions by `host_id` instead of alias (or a dict keyed by sandbox alone);
sort hosts by alias; keep `running_containers[]` order instead of sorting; emit
sandy's `started_at` verbatim; drop failed hosts from `hosts`; format with
`strftime("%Y-...")`.

**For Dan (Mac check, for step 09's list).** On the Mac, in a checkout of this
branch, for each host alias (replace `host-a`):

```sh
ssh host-a '~/.local/bin/sandy --print-state light' > /tmp/ps-host-a.json
python3 -c 'import sys,json; from datetime import datetime,timezone; from tidepool.merge import HostResult,build_document,dumps_document as d; print(d(build_document([HostResult.from_output(a, open("/tmp/ps-%s.json" % a,"rb").read()) for a in sys.argv[1:]], datetime.now(timezone.utc))))' host-a
```

Expected: one host entry per alias with `"status": "ok"`, `"warnings": []`, and one
session entry per `sandy --start` session on that host whose `started_at` is a UTC
time ending in `Z`. A warning saying `started_at ... is not an ISO-8601 time` means
sandy's real `started_at` is not ISO-8601: send the warning text (with the value) to
the build loop's operator queue, since that becomes a D2 request to sandy, not
something tidepool parses around.

## 8. Deviations

- **`docs/DESIGN.md` §3.1 written by the planner**, not the implementer. The brief
  puts the description in the step's build; writing it at planning time fixes the
  contract before code exists. No section 2 row changes. §3's "merge" bullet (which
  describes the join step 01 already does) is left as is.
- **Times from sandy are normalised here**, and an unparseable one becomes `null`
  with a host warning. The brief does not mention sandy's own timestamps; D15 and
  `CLAUDE.md` require stored times to be UTC with `Z`, and step 01 deferred this to
  step 02. The `warnings` list on host entries is an addition the brief does not name.
- **Unattachable sessions are carried** on their host entry (step 01 produces them;
  the brief does not mention them). Dropping them would hide a running session.
- **`HostResult.from_output`** lives in `merge.py` so step 03 has one place that turns
  bytes into a result.

## 9. Out of scope

- Config, SSH, timeouts, the new error kinds for SSH/sandy failures, `tidepool list`
  and `list --json`, reading the clock: step 03.
- A reader/validator for the document (renderers refusing an unknown document
  `schema_version`): the first renderer that reads it from text (step 03's `list`
  reads it in process; step 06 decides).
- Groups and display names (step 05), GUIDs (step 06), local-time display (renderers,
  D15).
- `sandy --print-version`, live status (D22).
