# tidepool

See every [sandy](https://github.com/rappdw/sandy) session on every machine you run it on, and get into any of them in one step.

Sandy runs each coding agent in its own container, with a tmux session inside. With `sandy --start` sessions running on several hosts, you end up with a terminal per session and no single view of them. tidepool asks each host which sessions are running and gives you one list. The first front end is iTerm2: one profile per session, shown in a left-hand tab bar. Opening a profile attaches to the session and reattaches by itself after a network drop, such as moving between home and work wifi.

> **Status:** `list` works today: it gathers every configured host over SSH and prints one table (or the merged JSON). Still to come: the iTerm2 profiles (`iterm`), attaching with automatic reconnect (`attach`), grouping and display names, and an installer that puts a `tidepool` command on your `PATH`. See `docs/DESIGN.md`.

## Use

No `tidepool` command is installed yet. Today, run it from a checkout of this repository (Python 3.9 or later, from the repository root):

```sh
python3 -m tidepool list          # every sandy session on every configured host
python3 -m tidepool list --json   # the same, as the merged JSON document
```

Once an installer exists, the same commands will be written `tidepool list` and `tidepool list --json`; the rest of this README uses that short form. `tidepool iterm` (write or refresh the iTerm2 profiles) is not built yet.

`tidepool list` asks every host in parallel (over `ssh`) and prints one row per session: host, workspace, agents, attached clients and start time in your local time. A value sandy did not report is shown as `unknown`. A `!` in the CLIENTS column means a client is attached to that session. **The last attach wins:** opening that session from tidepool will displace the client already attached, such as a terminal you have open.

A host that is down, slow, lacks sandy or prints noise is reported on stderr, one line each, and the other hosts are still listed. Exit status: 0 when every host answered, 1 when at least one did not, 2 when tidepool could not run (for example a bad config file), 130 after Ctrl-C.

### Config file

Hosts are the SSH aliases you already use, listed in `tidepool.conf`. tidepool reads `--config PATH`, else `$TIDEPOOL_CONFIG`, else `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`.

```ini
[tidepool]
# optional: seconds to wait for each host (default 10)
timeout = 10

[host host-a]

[host host-b]
# optional: where sandy is on that host (default ~/.local/bin/sandy)
sandy = /opt/sandy/bin/sandy

# the machine tidepool runs on: sandy is run directly, no SSH
[host mac]
local = yes
```

Comments are whole lines starting with `#` or `;`; inline comments are not supported. A `sandy` path is absolute or starts with `~/`; a path that needs quoting assumes a POSIX-like login shell (sh, bash, zsh) on that host. Only one host may be `local`. Any other section or key is an error that names the file and the problem. tidepool needs only SSH access and sandy on each host. Nothing extra runs on the hosts, and SSH never prompts (`BatchMode`), so keys must work without a password.

### Troubleshooting

- `not-json` with `starting: ...` text: the host's shell printed something before sandy's output. Keep `~/.bashrc` (Linux) and `~/.zshenv` (macOS) quiet when the shell is not interactive.
- `unreachable`: ssh itself failed (exit 255); the message carries ssh's own error.
- `sandy-not-found`: no sandy at the configured path; set `sandy = ...` for that host.
- `sandy-failed`: sandy exited non-zero; its error output (such as the bash 5 advice on a Mac) is in the message.

## Not planned

- Starting or stopping sessions. Use `sandy --start` and `sandy --stop` on the host.
- Moving a session between hosts. A session stays on the host that started it.
