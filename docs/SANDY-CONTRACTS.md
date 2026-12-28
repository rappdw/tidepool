# The sandy contracts tidepool uses

Read from sandy's `SPEC_INTROSPECTION.md` and `SPECIFICATION.md` at sandy `2.12.1-dev` (introspection `schema_version` 4), on 2026-12-07; re-read at sandy `main` `e6564970`, 2026-12-07. Section 4 was read at sandy `v2.16.0` (`b994cd26`) on 2026-12-24 and is unchanged at `v2.17.0` (`046382bf`), checked 2026-12-26. Sandy's spec is the authority: when in doubt, re-read it there (`https://github.com/rappdw/sandy`) rather than trusting this summary.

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

## 4. Since sandy 2.16.0: restart and restore (D36, D38)

Published in sandy 2.16.0 (released 2026-12-24, tag `v2.16.0`, `b994cd26`; `schema_version` stays 4). Read 2026-12-24 from `SPEC_INTROSPECTION.md` (the `cli_flags[].sub_options` note, "Daemon exit codes", and the sections `--update-sessions --json`, `--restart --json` and `--restore-sessions --json`), `SPECIFICATION.md` section 1 (the `--restart`, `--update-sessions` and `--restore-sessions` rows), and `docs/guide/daemon.md`, all at `v2.16.0`. Sandy's issues: #728 (`sub_options`), #729 (`--update-sessions --json`), #730 (`--restart`), #732 (`--restore-sessions`).

All three commands below are used only over a plain `ssh HOST CMD` (no TTY): none of them asks a question when called as shown here, and every child sandy runs reads `/dev/null`, so no approval is ever answered.

All three print the same envelope under `--json`: stdout is exactly one line, written last, holding one document, `{"schema_version":4,"results":[...]}`; every text line goes to stderr and is not a contract. `reason` in every result is printable ASCII for a person, and **its wording is not a contract**: show it, never branch on it. Every `result` list is closed, and **a `result` tidepool does not know is treated as `failed` or worse**. A failure before the command starts (an unknown argument, no reachable Docker) prints no document and exits `1`. So tidepool reads the exit status and the document together: a document present means read its results; no document means the command was refused, and the stderr tail is the reason.

Used since step 20 by `tidepool restart` (DESIGN 3.10): 4.1's `--update-sessions` and `--restart` rows (`cli_flags[].name` and `.sub_options`), 4.2 and 4.3. The operator is to update sandy's consumer registration (rappdw/sandy#662) to list them.

Used since step 22 by `tidepool restore` (DESIGN 3.11): 4.1's `--restore-sessions` row and 4.4, re-read at `v2.17.0` on 2026-12-28 and unchanged. The registration should list `--restore-sessions --dry-run --json`, `--restore-sessions --yes --json` and that `cli_flags` row too.

### 4.1 Support: `sandy --print-schema`, `cli_flags[].sub_options` (#728)

`sandy --print-schema` writes exactly one JSON document to stdout and nothing to stderr, under the same stream contract as `--print-state` (section 1; the honest bound about shell start-up output applies). It works without Docker. tidepool reads only `schema_version` (4) and `cli_flags`.

Every `cli_flags` entry has `name` and, since 2.16.0, `sub_options`: an array of the long flag names that command accepts, sorted, without duplicates or the entry's own name, `[]` when it takes none. Sandy says to **detect a sub-option by membership, never by version.** An entry without `sub_options` comes from a sandy before 2.16.0, which is unknown, not "none".

What tidepool requires, per host:

| Command | `cli_flags` entry | must list in `sub_options` |
|---|---|---|
| `tidepool restart`, the build | `--update-sessions` | `--dry-run`, `--json` |
| `tidepool restart`, each session | `--restart` | `--json`, `--workspace` |
| `tidepool restore` | `--restore-sessions` | `--dry-run`, `--json`, `--yes` |

A missing entry, a missing `sub_options`, or a sub-option not listed means the host does not support that command: it is reported and skipped (D36, D38). tidepool does not fall back to the description's "Sub-options:" prose, which sandy offers for older versions, because every command above is new in 2.16.0.

### 4.2 The build: `sandy --update-sessions --dry-run --json` (#729)

Refreshes the images of every daemon session on the host, once per recorded agent set, and **never stops or starts a session** under `--dry-run`. Builds of the same image by two sandy processes run once (single-flight, #727), so the per-session `--restart` that follows finds the image fresh.

```json
{"schema_version":4,"results":[
 {"image":"sandy-base","sessions":[{"session":"web-1a2b3c4d","workspace":"/home/u/a"}],"result":"current","reason":"up to date"},
 {"image":"sandy-codex","sessions":[{"session":"cli-9c0d1e2f","workspace":"/home/u/c"}],"result":"failed","reason":"build failed (docker build exit 17) and no previous image exists"}]}
```

(abridged from sandy's example; emitted as one line.)

- One entry per image and outcome. `image` is an image name or `null` (unknown). **The same image can appear in more than one entry**: never key `results` on `image` alone.
- `sessions`: `{"session", "workspace"}` pairs (`workspace` may be `null`, unknown), sorted by `session`; the sessions that image serves.
- `result`: `built`, `current`, `held_back` (an optional rebuild did not happen or failed; the existing image was kept), `failed` (a required build failed), `skipped` (the session's workspace is missing or refused).
- `results: []` when the host has no daemon session.
- Exit `1` when any required build failed (also under `--dry-run`), else `0`; `held_back` and `skipped` do not change it.

D36: a `failed` entry skips that host's restarts, naming the image; `held_back` does not stop them. (`--restart` also builds before stopping and refuses, exit `6`, if a required build fails, so a session is never stopped onto an image that will not build either way.)

### 4.3 Each session: `sandy --restart --workspace PATH --json` (#730)

Restarts one daemon session with the agent selection it recorded at launch, without `--new`, so the conversation resumes. Before anything is stopped it finds the daemon container, checks the workspace, builds the image (`--build-only`), and runs the approval report pass; a failure there refuses with the session still running. Then `--stop`, a wait of up to 30 seconds for the supervisor to finish, and `--start`. Pass an absolute workspace path, as for `--start`.

**No busy check and no `--force`:** sandy does not ask whether the agent is working, and a stop loses whatever lives outside the bind mounts (the container's `/tmp`, processes, unsaved buffers). Files in the workspace and the sandbox's agent home survive.

```json
{"schema_version":4,"results":[{"session":"web-1a2b3c4d","workspace":"/home/u/web","result":"restarted","reason":"restarted"}]}
```

`results` has exactly one element:

- `session`: the container's session label, or the sandbox name sandy computes for the workspace; `null` only when the workspace does not exist and no container names it.
- `workspace`: the canonical workspace path, or the argument as given when the directory is gone. Never `null`.
- `result` and exit status:

| `result` | Exit | Meaning |
|---|---|---|
| `restarted` | `0` | stopped and started |
| `no_session` | `4` | no daemon container for the workspace |
| `refused` | `6` | a check before the stop failed (workspace missing or refused, a required build failed, approvals pending or not checkable); **the session is still running** |
| `failed` | `--stop`'s or `--start`'s own code | `--stop` failed (`5`; `--start` not run), or `--start` failed (`1`, `6`, `7`, `8`, `9` with section 2a's meanings; the session is stopped, except after `9`, where the container is left running) |
| (no document) | `1` | refused before the command started |

`1` is ambiguous on its own (a refusal before the start, or `--start`'s own `1`): the document tells them apart.

### 4.4 Restore: `sandy --restore-sessions --dry-run --json`, then `--yes --json` (#732)

Starts again the sessions that `sandy --stop-all` recorded, and takes over every daemon container that has no live supervisor (what Docker leaves after a reboot or a Docker restart). **`--restore-sessions` must be the first argument.** Off a terminal a run that would start something needs `--yes` (else exit `1`, no document, nothing changed); `--dry-run` does not.

The record (`$SANDY_HOME/stopped-sessions`) is private to sandy and **not** part of the contract: tidepool never reads it.

Classification, per session: **restore** (a recorded session with no daemon container: `--start` with the recorded agents), **take over** (a daemon container without a live supervisor, recorded or not: `--restart --workspace W --json`), **already running** (a recorded session whose container has a live supervisor; nothing is done), **skip** (workspace missing or refused, a required build failed, an approval pending or not checkable, or a take-over `--restart` refused). A supervised container the record does not list appears nowhere. It never answers an approval, and a take-over is a stop (no busy check).

```json
{"schema_version":4,"results":[{"session":"web-1a2b3c4d","workspace":"/home/u/web","result":"restored","reason":"restored"},{"session":"api-5e6f7a8b","workspace":"/home/u/api","result":"taken_over","reason":"taken over"},{"session":"old-3a4b5c6d","workspace":"/home/u/old","result":"skipped","reason":"workspace missing"}]}
```

- One element per session, in processing order; `[]` when there was nothing to do.
- `session`: a name, or `null` (unknown). `workspace`: a path, `null` only for the `failed` object of an unreadable record.
- `result` in a run: `restored`, `taken_over`, `already_running`, `skipped`, `failed`.
- **`result` under `--dry-run --json`** is a planned value: `restore`, `take_over`, `already_running`, `skip`. Three differ from the outcome values, so a plan is never read as an outcome; `already_running` means the same in both. Nothing is built, started, stopped or rewritten.
- An unreadable record gives one `{"session":null,"workspace":null,"result":"failed","reason":"stopped-sessions could not be read: <cause>"}`, and a malformed line `{"session":null,...,"result":"failed","reason":"unreadable record line N"}`; these come first, in a plan and in a run, and unsupervised containers are still taken over.
- Exit, with a document: `0` when every session ended running (`restored`, `taken_over`, `already_running`) or there was nothing to do; **`1` when any `skipped` or `failed` result is present**. Under `--dry-run`, `1` only when a `failed` object is present. So exit `1` with a document is a per-session report, not a host failure.

## Not contracts

- Anything under `~/.sandy` other than through the commands above, including `$SANDY_HOME/stopped-sessions` and the build locks.
- Container names, Docker labels, and sandy's tmux socket or session layout inside the container.
- The wording of any `reason`, and every text line on stderr, including `--restart`'s last line, `restart: <reason>`.
- `--stop`, `--stop-all` and `--update-sessions` without `--dry-run` are out of scope for tidepool: it starts sessions (D28), restarts them one by one (D36) and restores them (D38), and never stops one for good.
- `sandy --approvals` is published but not used: `--start` runs on a terminal, so the gates are answered there.
