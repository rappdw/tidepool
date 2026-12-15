# The sandy contracts tidepool uses

Read from sandy's `SPEC_INTROSPECTION.md` and `SPECIFICATION.md` at sandy `2.12.1-dev` (introspection `schema_version` 4), on 2026-12-07; re-read at sandy `main` `e6564970`, 2026-12-07. Sandy's spec is the authority: when in doubt, re-read it there (`https://github.com/rappdw/sandy`) rather than trusting this summary.

Nothing outside this file is stable. In particular, tidepool never reads `~/.sandy` directly.

## 1. `sandy --print-state light`

`--print-state` reports a host's sandboxes and running sessions. The `light` mode skips the expensive per-sandbox walks and the batched `docker inspect`, so it is the mode meant for pollers.

**Stream contract** (guaranteed since 1.7.0): stdout carries exactly one JSON document and nothing else; stderr is empty; no TTY is needed and there are no prompts; it works when nobody is attached. A strict parser (`json.loads`) may read stdout directly.

> **Honest bound, from sandy's spec:** the contract covers only what sandy writes. Bytes a shell writes to the same stdout before sandy runs, such as a login shell's prompt hook emitting a terminal-title escape, are outside it. Over SSH this is the realistic failure: run the command in a way that avoids interactive shell start-up, and treat a parse failure as a per-host error that shows the first bytes received.

**Versioning:** additive fields appear without a version bump, so ignore unknown fields. Removing an emitted field bumps `schema_version`, and that ships first in a release candidate, with an issue opened in each known consumer's repo. **Once `rappdw/tidepool` exists, register it as a known consumer** by opening an issue in `rappdw/sandy` that says what it reads. Done at 0.9.0: rappdw/sandy#662 (2026-12-09); update it when tidepool starts reading anything new. Check `schema_version` and refuse, with a clear message, any version tidepool wasn't written for; 4 is current.

### Fields tidepool needs

Top level:

| Field | Meaning |
|---|---|
| `schema_version` | integer, 4 today |
| `host_id`, `host_id_source` | Advisory host label: `SANDY_HOST_ID` from the environment, else `uname -n`, else `null`. Added for exactly this case, aggregating several hosts. **A label, not an identity**: hostnames are neither unique nor fixed. |
| `docker_reachable` | `false` means Docker could not be asked, so `running_containers` is `null` (not `[]`), not that nothing is running. |
| `sandboxes[]` | Every sandbox on the host, running or not. |
| `running_containers[]` | Running sandy containers. |

Per `sandboxes[]` entry: `name` (the slug, `<basename>-<8 hex>`, derived from the workspace path, **so the same path on two hosts gives the same name**), `workspace_path` (`null`, never `""`, for a legacy sandbox with no workspace marker; `workspace_exists` is then `null` too), `workspace_exists`, `agents` (for example `["claude"]`; `null` means unknown, not "claude"), `last_used_at`.

Since step 11 tidepool reads `name`, `workspace_path`, `workspace_exists` and `last_used_at` of **every** `sandboxes[]` entry, not only those of running sessions: `tidepool groups` surveys all workspaces (3.9). A badly typed field in an entry no session uses leaves that sandbox out of the survey with a warning; it is not a host error.

Per `running_containers[]` entry:

| Field | Meaning |
|---|---|
| `sandbox` | Join key to `sandboxes[].name`. |
| `daemon` | `true` for an attachable `sandy --start` session; `false` for a foreground or foreign container, which cannot be attached. |
| `attached_clients` | tmux's attached-client count for daemon sessions; `null` for non-daemon. `0` is a real value. |
| `started_at` | ISO-8601, UTC, in the spec's example. **Observed (2026-12-09):** sandy emits Docker's form instead, such as `2026-12-06 16:24:46 -0700 MST` in the host's own zone, and its own test fixture expects that form. tidepool reads both (DESIGN 3.1, "Times"); the mismatch is reported as rappdw/sandy#660. |
| `updated_at` | Set when `sandy --update-sessions` restarted the session for an image update; `null` otherwise. |
| `activity` | Since sandy 2.14.0. What the container's agents are doing, or `null` (unknown). Shape and handling in 1a. |
| `container_workspace_path` | Since sandy 2.14.0. Where the workspace is mounted inside the container, or `null` (unknown). Shape, join rule and handling in 1a. |

Throughout sandy's machine output, **`null` means unknown**, never "not applicable". Show it as unknown.

Abridged example (full mode; light mode drops `image_stale` from container entries and reports `size_bytes` as `null`):

```json
{
  "schema_version": 4,
  "host_id": "user-mbp",
  "host_id_source": "hostname",
  "docker_reachable": true,
  "sandboxes": [
    {
      "name": "zork-3dfda686",
      "workspace_path": "/Users/user/dev/foo/zork",
      "workspace_exists": true,
      "agents": ["claude"],
      "last_used_at": "2026-04-20T14:45:00Z"
    }
  ],
  "running_containers": [
    {
      "name": "sandy-zork-3dfda686",
      "sandbox": "zork-3dfda686",
      "daemon": true,
      "attached_clients": 1,
      "started_at": "2026-04-20T14:00:00Z",
      "updated_at": null
    }
  ]
}
```

Before writing fixtures, compare this with a real `sandy --print-state light` from one of Dan's hosts (ask him for one) and with the full example in sandy's spec. This abridged copy drops many fields.

## 1a. Since sandy 2.14.0: activity and container_workspace_path

Published in sandy 2.14.0 (released 2026-12-14, tag `v2.14.0`, `d4071561`; `schema_version` stays 4). Re-read 2026-12-15 from `SPEC_INTROSPECTION.md` at `v2.14.0`: the text for both fields is unchanged from `dd72a4c`, where it was first read. tidepool reads each when it is present and treats it as unknown when it is absent (a sandy before 2.14.0) or `null`, so it never chooses by sandy's version (D31, D32). The consumer registration, rappdw/sandy#662, is updated by the operator to list both.

A container launched by a sandy before 2.14.0 keeps reporting `null` for both until it is relaunched: both come from what sandy records at launch. `activity` also needs `node` on the host's PATH (rappdw/sandy#691 tracks a route without it).

### activity (rappdw/sandy#685)

Read 2026-12-12 and 2026-12-13 from rappdw/sandy#685 and its comments; checked 2026-12-15 against `SPEC_INTROSPECTION.md` at `v2.14.0`, which gives the same shape and adds causes of `null` (no `node`, a record outside its strict input rules, a parse over 10 s, a bad container id). Its timestamp check is a format pattern, not a calendar check; tidepool reads an impossible date as unknown.

Per `running_containers[]` entry (light mode carries it as full mode does): `activity` is `null` (unknown: an agent without a hook, the feature off, no record yet) or an object with exactly `summary`, `since` and `sessions`. It is present on every entry in 2.14.0 and later; absent means an older sandy, which is unknown.

- `summary`: the most urgent state among `sessions` (`waiting` > `working` > `idle` > `ended`); `null` when `sessions` is `[]`.
- `since`: the earliest `since` among the sessions in the summary's state; `null` when `summary` is `null`, or when all of those sessions' `since` are `null`.
- `sessions[]`, sorted by `agent` then `session_id`, only the container's current run, `[]` allowed: `agent` (`claude` or `codex`), `session_id` (`^[A-Za-z0-9._-]{1,128}$`), `session_name` (`null`, or `^[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}$`), `state` (`working`, `waiting`, `idle` or `ended`), `since` (UTC or `null`), `last_event_ts` (UTC or `null`), `subagents_active` (integer 0 to 256, or `null`), `detail` (`permission_prompt`, `idle_prompt` or `null`).
- Times are exactly `YYYY-MM-DDTHH:MM:SSZ`. Sandy applies no staleness threshold.

How tidepool treats it: unknown fields are ignored; a `summary` or `state` it does not know is unknown for that item only; a malformed `activity` makes that session's activity unknown with a warning on its host, and the host still succeeds. A known summary with a `null` top-level `since` is shown as the state alone.

### container_workspace_path (rappdw/sandy#689)

Read 2026-12-13 from `SPEC_INTROSPECTION.md` at sandy `dd72a4c`; unchanged at `v2.14.0`.

On every `running_containers[]` entry, in light and full mode, right after `activity`: a string or `null`. The string is the absolute path at which the workspace is mounted inside the container (also the container's working directory). Sandy reads it from the launch's copy of the marker, re-validates it, and never computes it from the mount rule, which "is not a contract and may change". Sandy guarantees: well-formed UTF-8, no control characters, at most 4096 bytes, no empty, `.` or `..` component, no trailing `/` (except `/` itself), and no Unicode normalisation. `null` means unknown: a container from a sandy before 2.14.0, a foreign container, a proxy sidecar, an unsafe or missing sandbox, launch directory or copy, or a marker that fails validation.

The join rule: join on `sandbox` to get the host `workspace_path`. A path P maps to `workspace_path + REST` only when P is `container_workspace_path + REST` and REST is empty or starts with `/`. So `/home/sandy/dev/p` matches `/home/sandy/dev/p/x` but not `/home/sandy/dev/proj`, and when the value is `/` every absolute path matches. Every other path is left alone.

Caveat, host spelling: `workspace_path` is sandy's canonical spelling (`pwd -P`; `/Users/x/...` on macOS for sandboxes written by 2.12.1 or later, while an older record may hold `/System/Volumes/Data/...`), so the mapped path can be spelled differently from what the user typed, but it names the same file. Caveat, paths outside the workspace: `/home/sandy/.claude/...`, `/tmp/...` and the like are not mapped.

How tidepool treats it: detected by presence. A value that is not a string or `null`, or that breaks the guarantees above, becomes `null` with a warning on its host, and the host still succeeds. A carried session (host down) gets `null`. Only daemon sessions are read. tidepool never derives the value from the mount rule (D2, D32).

## 2. `sandy --attach --workspace PATH`

Attaches an interactive client to a running daemon session. It needs a TTY, so use `ssh -t`.

| Exit | Meaning | Retry loop should |
|---|---|---|
| `0` | The session ended while attached. | stop |
| `3` | Clean detach; the session is still running. | stop (the user chose to leave) |
| `4` | No such session. | stop, and say the session is gone |
| anything else, e.g. SSH's `255` | The connection or client failed. | wait briefly and reattach |
| no exit code (killed by a signal) | **Carries no information about the session.** | re-run `--attach` (it returns `4` if the session is really gone) or re-check `--print-state`; never treat it as "gone" |

**The last attach wins:** a new client displaces the one already attached, and there is no mirroring.

Sandy's daemon guide puts connection resilience "below sandy": the session survives any client drop, and keeping the link alive is the transport's job (SSH keepalives plus retry, Eternal Terminal, and so on). Sandy needs no changes for any of them.

## 2a. `sandy --start --workspace PATH` (D28)

Read 2026-12-09 from sandy's `docs/guide/daemon.md` ("Exit codes") and `SPEC_INTROSPECTION.md` (`--approvals`, the `--workspace` entry of `cli_flags`), sandy `main`, and confirmed with sandy's maintainers for 2.13.0-dev. Starts a detached daemon session for the workspace and returns once it is attachable. `--workspace` is a published flag for `--start`. Pass an absolute path, since a relative one is resolved against the remote login directory. A second `--start` of a running session is a no-op. Starting several workspaces at once is safe.

**It needs a TTY for approvals:** the approval gates (privileged workspace keys, the `.sandy/Dockerfile`, escaping symlinks) prompt on the `--start` client's terminal. Over `ssh -t` they prompt and accept answers as in a local terminal. Without a terminal on stdin, a gate that cannot ask fails closed (`6`) or quietly weakens the session (keys dropped, base image). A first `--start` on a host may also build images for many minutes, so its output must stay visible.

| Exit | Meaning |
|---|---|
| `0` | Ready: the session exists and can be attached. |
| `1` | A usage error or a failure not covered below, including a `--workspace` path that does not exist or is not a directory, and Docker missing or not responding. |
| `6` | Refused before the container was ready; the error names the cause: an approval that could not be answered, a refused workspace (`$HOME`, a directory holding it, or one in or around `$SANDY_HOME`), a missing or expired agent credential (it names `sandy --login AGENT`), a sandbox below the compatibility floor, or a config, feature, named-session or network-isolation error. Nothing is left running. |
| `7` | The container is crash-looping. |
| `8` | Timed out: 600 seconds wall clock, or three unanswered checks of an unresponsive session (which is left running). |
| `9` | A named Claude session did not come up; the container is left running. |
| `255` (from `ssh`) | Not sandy: ssh could not connect or authenticate. |

Interrupting the client (Ctrl-C, closing the tab) leaves whatever already started running on the host; running `--start` again is safe, but while a supervisor is still finishing, the workspace is locked and `--start` fails until it is done.

**PATH on a Mac host:** a non-interactive `ssh HOST CMD` gets a minimal `PATH` (`/usr/bin:/bin:/usr/sbin:/sbin` is typical), so Docker Desktop's `/usr/local/bin/docker` or Homebrew's `/opt/homebrew/bin` may be missing (exit `1`, "Docker is not installed or not in PATH."). zsh reads `~/.zshenv` for such commands, not `~/.zprofile` or `~/.zshrc`. Sandy finds bash 5 by itself in the standard Homebrew locations.

## 3. `sandy --print-version`

One JSON document with `schema_version`, `version`, `commit` and `full_version`. It is a cheap reachability and version probe. `sandy --version` prints exactly `sandy <full_version>` and is understood by every sandy version.

## Not contracts

- Anything under `~/.sandy` other than through the commands above.
- Container names, Docker labels, and sandy's tmux socket or session layout inside the container.
- `--stop` is out of scope for tidepool (D28 covers starting only).
- `sandy --approvals` is published but not used: `--start` runs on a terminal, so the gates are answered there.
