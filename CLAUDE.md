# CLAUDE.md

`tidepool` shows every running sandy session across all of Dan's hosts in one place and gets you into any of them in one step. Sandy is a launcher that runs a coding agent in a Docker container, with a tmux session inside. The first front end is iTerm2: tidepool writes one iTerm2 profile per session, listed in a left-hand tab bar. Opening a profile reattaches to the session and keeps reattaching across network drops.

Read these before writing code:

- **`docs/DESIGN.md`**: the problem, the decisions already made and why, the architecture, and open questions.
- **`docs/SANDY-CONTRACTS.md`**: the only sandy interfaces tidepool may use, quoted from sandy's spec with the version they were read at.

## The one rule: tidepool is a consumer of sandy

- **Use only sandy's published contracts:** `sandy --print-state light` (JSON), `sandy --print-version`, and `sandy --attach --workspace PATH` with its exit codes. Nothing else under `~/.sandy` is stable. Never read sandbox directories, labels or files directly, and never copy code out of sandy.
- **Missing data means a sandy feature request.** If tidepool needs something `--print-state` doesn't report, the fix is a generic field in sandy, raised as an issue in `rappdw/sandy`. Do not scrape it some other way. Sandy accepts only fields that would make sense to an unrelated second consumer, so describe the need without naming tidepool's internals.
- **Sandy stays single-host.** All multi-host logic (host lists, SSH, merging, reconnecting) lives here.

## Shape

- **Core** (host-agnostic): for each configured host, run `sandy --print-state light` over SSH, parse it strictly, and merge the results into one JSON document. Each host succeeds or fails independently; a down host is reported, never fatal.
- **Renderers** (thin): turn the merged document into a front end. The first is iTerm2 Dynamic Profiles. A tmux picker pane, or a tree in sandy-ui (Dan's VS Code extension for sandy), may follow, so keep everything front-end-specific out of the core.
- **Attach wrapper**: the command each profile runs. It wraps `ssh -t <host> sandy --attach --workspace <path>` in a retry loop driven by sandy's exit codes (see the contracts doc).

The language is not settled. The proposal is Python 3, standard library only, with one entry point (`tidepool`) and subcommands. **Confirm it with Dan before scaffolding.**

## Where it runs, and where you run

- **tidepool runs on Dan's Mac**, using his own SSH config and keys. The hosts include a Mac laptop, a DGX Spark (Linux) and a Proxmox VM (Linux). Remote commands must work against both Linux and macOS hosts.
- **You are probably working inside a sandy sandbox.** There, SSH to Dan's hosts is not available, iTerm2 doesn't exist, and running `tmux`, `docker` or `sandy --start|--stop|--attach` would share or break the live session's tmux server. Never run them.
- **Develop and test against recorded `--print-state` fixtures.** Anything that needs a real host or iTerm2 becomes a short check Dan runs on his Mac. Give him the exact command and what he should see.

## Gotchas to design for

- **`sandy` may not be on `PATH` in a non-interactive SSH command.** It installs to `~/.local/bin`. Call it by that path, or work out a reliable alternative, and report "sandy not found" clearly per host.
- **Sandy needs bash 5.** On a Mac host it re-executes itself under Homebrew bash, or exits 1 with advice; surface that message rather than swallowing it.
- **The SSH stream may not be pure JSON.** A remote shell's startup files can print to stdout (banners, terminal-title escapes). Parse strictly. On a parse failure, report the host with the first bytes received; never guess at the JSON.
- **Sandbox names are not unique across hosts**, because the same workspace path gives the same slug on every host. Key every session by host plus name. `host_id` is a label, not an identity: prefer the host as tidepool knows it (the SSH alias).
- **The last attach wins.** Opening a session in tidepool displaces any other attached client, such as a terminal Dan already has open. Say so in the user docs.
- **Profile IDs must be stable**, derived from host plus sandbox name, so a regenerated profile keeps its place in iTerm2 rather than appearing as a duplicate.
- **Verify iTerm2's Dynamic Profiles format against iTerm2's own documentation** (keys, folder, how removed profiles behave). Do not work from memory.

## Working rules

- Keep docs in step with behaviour: README for users, `docs/DESIGN.md` for decisions. Record a changed decision there with its reason.
- Tests assert outcomes, such as merged output from fixtures, the retry loop's decision per exit code, and profile JSON for a given input, not that a function exists.
- Timestamps tidepool emits are UTC.
- No new runtime dependencies without asking Dan.
- Commit and push only when asked. This directory has no git repo of its own yet: it sits, git-ignored, inside Dan's sandy checkout until `rappdw/tidepool` is created.
