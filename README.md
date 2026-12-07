# tidepool

See every [sandy](https://github.com/rappdw/sandy) session on every machine you run it on, and get into any of them in one step.

Sandy runs each coding agent in its own container, with a tmux session inside. With `sandy --start` sessions running on several hosts, you end up with a terminal per session and no single view of them. tidepool asks each host which sessions are running and gives you one list. The first front end is iTerm2: one profile per session, shown in a left-hand tab bar. Opening a profile attaches to the session and reattaches by itself after a network drop, such as moving between home and work wifi.

> **Status:** not built yet. This directory holds the project brief; see `docs/DESIGN.md`.

## Planned use

```sh
tidepool list            # every sandy session on every configured host
tidepool iterm           # write or refresh the iTerm2 profiles for them
```

Hosts are the SSH aliases you already use, listed in a small config file. tidepool needs only SSH access and sandy on each host. Nothing extra runs on the hosts.

## Not planned

- Starting or stopping sessions. Use `sandy --start` and `sandy --stop` on the host.
- Moving a session between hosts. A session stays on the host that started it.
