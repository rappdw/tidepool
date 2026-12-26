# CLAUDE.md

`tidepool` shows every running sandy session across all of Dan's hosts in one place and gets you into any of them in one step. Sandy is a launcher that runs a coding agent in a Docker container, with a tmux session inside. The first front end is iTerm2: tidepool writes one iTerm2 profile per session, listed in a left-hand tab bar. Opening a profile reattaches to the session and keeps reattaching across network drops.

`docs/DESIGN.md` is the contract. `PLAN.md` is the build plan. It is built one step at a time by the `step-loop` plugin's `/step-loop:step`, with this repository's settings in `STEP-LOOP.md`.

## Before anything else

- Read `docs/DESIGN.md`, all of it, and the conventions in `PLAN.md`.
- Read `docs/SANDY-CONTRACTS.md`: the only sandy interfaces tidepool may use, quoted from sandy's spec with the version they were read at.
- Section 2 of `docs/DESIGN.md` holds the operator's decisions. No agent may change it. If a row needs to change, stop and ask the operator.
- If any row of section 2 still says `ASSUMED`, do not start a step. Ask the operator to confirm or change it.

## Commands

- The gate: `make check`. It must pass before and after every step.
- The build loop: `/step-loop:step` (the next ready step, then the one after), or `/step-loop:step NN --one`. `/step-loop:dark on` when the operator is away.

## The one rule: tidepool is a consumer of sandy

- **Use only sandy's published contracts:** `sandy --print-state light` (JSON), `sandy --print-version`, `sandy --attach --workspace PATH` with its exit codes, `sandy --start --workspace PATH` with its exit codes (D28), and, since sandy 2.16.0, `sandy --print-schema` (`cli_flags` and their `sub_options`, for support), `sandy --update-sessions --dry-run --json`, `sandy --restart --workspace PATH --json` with its exit codes (D36), and `sandy --restore-sessions --dry-run --json` and `--restore-sessions --yes --json` (D38), each as `docs/SANDY-CONTRACTS.md` section 4 describes. Nothing else under `~/.sandy` is stable. Never read sandbox directories, labels or files directly, and never copy code out of sandy.
- **Missing data is negotiated with sandy** (`docs/DESIGN.md` D2). If tidepool needs something sandy doesn't publish, propose a generic addition to sandy's contracts and use it only once sandy publishes it. Do not scrape it some other way. Sandy accepts only fields that would make sense to an unrelated second consumer, so describe the need without naming tidepool's internals. Inside the build loop the negotiation is not done by a step: the step stops and brings the need to the operator, who negotiates it (or asks a session to) with sandy's maintainers.
- **tidepool's own config file is `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`** (D20). That is the only path under sandy's home tidepool touches, and only on the machine running tidepool.
- **Sandy stays single-host.** All multi-host logic (host lists, SSH, merging, reconnecting) lives here.

## Shape

- **Core** (host-agnostic): for each configured host, run `sandy --print-state light` over SSH, parse it strictly, and merge the results into one JSON document. Each host succeeds or fails independently; a down host is reported, never fatal.
- **Renderers** (thin): turn the merged document into a front end. The first is iTerm2 Dynamic Profiles. A tmux picker pane, or a tree in sandy-ui (Dan's VS Code extension for sandy), may follow, so keep everything front-end-specific out of the core.
- **Attach wrapper**: the command each profile runs. It wraps `ssh -t <host> sandy --attach --workspace <path>` in a retry loop driven by sandy's exit codes (see the contracts doc).

## Where it runs, and where you run

- **tidepool runs on Dan's Mac**, using his own SSH config and keys. The hosts include a Mac laptop, a DGX Spark (Linux) and a Proxmox VM (Linux). Remote commands must work against both Linux and macOS hosts.
- **You are probably working inside a sandy sandbox.** There, SSH to Dan's hosts is not available, iTerm2 doesn't exist, and running `tmux`, `docker` or `sandy --start|--stop|--attach` would share or break the live session's tmux server. Never run them, not even to read their help.
- **Develop and test against recorded `--print-state` fixtures.** Anything that needs a real host or iTerm2 becomes a short check Dan runs on his Mac. Give him the exact command and what he should see.

## Gotchas to design for

- **`sandy` may not be on `PATH` in a non-interactive SSH command.** It installs to `~/.local/bin`. Call it by that path, or work out a reliable alternative, and report "sandy not found" clearly per host.
- **Sandy needs bash 5.** On a Mac host it re-executes itself under Homebrew bash, or exits 1 with advice; surface that message rather than swallowing it.
- **The SSH stream may not be pure JSON.** A remote shell's startup files can print to stdout (banners, terminal-title escapes). Parse strictly. On a parse failure, report the host with the first bytes received; never guess at the JSON.
- **Sandbox names are not unique across hosts**, because the same workspace path gives the same slug on every host. Key every session by host plus name. `host_id` is a label, not an identity: prefer the host as tidepool knows it (the SSH alias).
- **The last attach wins.** Opening a session in tidepool displaces any other attached client, such as a terminal Dan already has open. Say so in the user docs.
- **Profile IDs must be stable**, derived from host plus sandbox name, so a regenerated profile keeps its place in iTerm2 rather than appearing as a duplicate.
- **Verify iTerm2's Dynamic Profiles format against iTerm2's own documentation** (keys, folder, how removed profiles behave). Do not work from memory.

## Rules

- **Language:** Python 3.9 or later, standard library only. No syntax or library feature newer than 3.9 (no `match`, no `X | Y` in runtime-evaluated annotations without `from __future__ import annotations`, no `tomllib`). The gate parses every `.py` file with `ast.parse(..., feature_version=(3, 9))`; CI runs the suite on 3.9 itself.
- **Dependencies:** none, at runtime or for development, without asking Dan. Tests use `unittest`.
- **Tests assert outcomes**, such as merged output from fixtures, the retry loop's decision per exit code, and profile JSON for a given input, not that a function exists.
- **No network, SSH, `tmux`, `docker` or `sandy` in tests.** Hosts are faked with recorded fixtures and fake `ssh` executables placed first on a test-local `PATH`. Tests write only to temporary directories, never to `~/Library`, `~/.sandy`, `~/.config` or any real iTerm2 folder.
- **No real names, hostnames, usernames, home paths, IP addresses or tokens in any committed file**, fixtures included. Use placeholders such as `host-a`, `/home/user/dev/project`, `/Users/user/dev/project`. A fixture made from Dan's real output is sanitised before it is committed.
- **Timestamps are stored and emitted in UTC** (ISO-8601 with `Z`); only renderers convert them, for display (D15).
- **Parse sandy's output strictly.** Check `schema_version`, ignore unknown fields, treat `null` as unknown, and refuse an unknown schema version with a clear message.
- **Keep docs in step with behaviour:** README for users, `docs/DESIGN.md` for decisions. Record a changed decision there with its reason (operator-approved changes to section 2 only).
- **Commits and pushes** happen only through the build loop or when Dan asks.

## What a step may not touch

- `.claude/` and `STEP-LOOP.md`: the build loop's settings. The loop does not change itself.
- `.github/`: a workflow change is written as a patch file beside the step's plan and applied by the operator.
- `main`: only the operator moves it. Steps merge into `build` through pull requests.
- Any other repository or remote (including `rappdw/sandy`), and anything outward: no release, no upload, no issue, no message to anyone but the operator.

## When to stop and ask the operator

A change to `docs/DESIGN.md` section 2; four failed verify rounds on a step; a red CI run, or none; a host action; a model's refusal of a task; a step that cannot be verified here and that the plan does not cover; an open question in `docs/DESIGN.md` section 5 that the step needs answered.
