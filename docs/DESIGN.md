# tidepool design

Written 2026-12-07 from a working session with Dan in the sandy repo. The decisions below were settled there; the open questions were not.

## Problem

Dan runs sandy in daemon mode (`sandy --start`) on several hosts: a Mac laptop, a DGX Spark and a Proxmox VM. Each session is a container with a tmux session inside, and he reaches each one with its own terminal running `sandy --attach`. With many sessions open, there is no single view of what is running where, and switching means finding the right terminal.

What he wants: one window with every session listed down the left side, so he can pick one and be in it. tmux stays inside each sandy session, unchanged.

## Decisions

| Decision | Why |
|---|---|
| **A separate project, not part of sandy** | Sandy's rules keep consumer-specific code out of sandy and keep sandy single-host. sandy-ui and lore are separate consumers of `--print-state` in the same way. |
| **Do not use herder** (herder.sh, a multi-machine agent dashboard) | It only shows agent sessions it launched itself and has no way to adopt an existing tmux session. Adding that means a fork touching its wire protocol and every client (Mac, iOS, TUI, GTK), against a fast-moving pre-1.0 upstream whose rules reject this kind of change. |
| **Do not use mosh for reconnects** | Dan tried it. Mosh syncs only the visible screen, so the terminal's own scrollback is lost by design. It also filters escape sequences sandy's tmux relies on: OSC 52 clipboard and passthrough. |
| **Reconnect with plain SSH in a retry loop** | It is zero-install and byte-exact, so clipboard and passthrough behave as over a normal SSH session. Eternal Terminal (`et`) is the alternative if invisible reconnects are wanted later. |
| **iTerm2 as the first front end** | Dan already uses it. Left-side tabs give the list; Dynamic Profiles let a generator create and refresh one profile per session. |
| **Do not build on sandy-ui first** | Over VS Code Remote-SSH it is laggy for Dan. The suspected but unverified cause is sandy-ui posting every terminal output chunk to its webview unbatched (`src/terminal/supervisor.ts` in sandy-ui 0.8.3). That is a sandy-ui fix, separate from this project. |
| **Keep VS Code for file windows** | Dan likes viewing files in their own windows. `code --remote ssh-remote+<host> <path>` opens them from the Mac. iTerm2's Semantic History may hand clicked paths to it (see open questions). |
| **Name: tidepool** | It fits sandy's hermit-crab mascot: the place you look down and see all the crabs at once. |

## Architecture

```
hosts config ──► gather (ssh host sandy --print-state light, per host, in parallel, with a timeout)
                   │
                   ▼
              merged JSON: one entry per (host, sandbox), plus per-host errors
                   │
        ┌──────────┴───────────┐
        ▼                      ▼
  tidepool list          tidepool iterm ──► Dynamic Profiles file(s)
  (human/--json)                             each profile runs: tidepool attach <host> <workspace>
                                                                └► ssh -t retry loop around sandy --attach
```

- **gather**: runs one SSH command per host. A host that times out, can't be reached, lacks sandy, or returns unparseable output becomes an error entry with the reason; the other hosts still report.
- **merge**: joins each host's `running_containers[]` (where `daemon` is true) to its `sandboxes[]` by sandbox name, which yields the workspace path to attach to. The key is (host alias, sandbox name). The output is tidepool's own JSON format. Version it from day one, since later front ends will read it.
- **renderers**: read only the merged document. iTerm2 is first; a tmux picker pane and a sandy-ui tree view are possible later.
- **attach**: the retry loop described in `SANDY-CONTRACTS.md`. It lives in tidepool, not in each profile, so the policy is in one place and testable.

## What a session entry should show

At least: host, workspace (short and full path), agents, whether anyone is attached (`attached_clients`), and when it started. Live status (agent working versus waiting on you) is the part of herder's list Dan liked, and `--print-state` does not report it today. Getting it means a generic sandy field; see the open questions.

## Open questions

1. **Language.** The proposal is Python 3, standard library only. Confirm with Dan. It runs on the Mac; check what Python his Mac actually has rather than assuming.
2. **Hosts config.** Proposal: a plain file at `~/.config/tidepool/hosts` with one SSH alias per line. Does the local Mac count as a host, through `localhost` or by running sandy directly?
3. **Refresh.** Is `tidepool iterm` run by hand, from a launchd timer, or on demand from a key binding? How should profiles for sessions that have ended be removed or greyed out?
4. **Live status.** The data exists: with `SANDY_CLAUDE_ACTIVITY=1` (the default), sandy records each Claude session's turn state (`working`, `waiting` on a permission prompt, `idle`, `ended`) in `~/.claude/activity/activity-latest.json` inside the sandbox, and `SANDY_CODEX_ACTIVITY` does the same for Codex. That file is **not** a published contract, so tidepool must not read it. The path is a generic sandy feature request: report per-session activity in `--print-state light`. sandy-ui would use it too, which is what sandy's second-consumer test asks for.
5. **File windows.** Whether iTerm2 Semantic History can map a clicked path in a remote session to `code --remote ssh-remote+<host> <path>`. The path seen inside the container is the workspace path, because sandy mounts the workspace at the same path. Verify that before relying on it.
6. **Displacing other clients.** Attaching from tidepool kicks off any other attached client. Should `list` warn when `attached_clients` is greater than 0?
