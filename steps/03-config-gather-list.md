# Step 03: Config, gather over SSH, and `tidepool list`

Planned 2026-12-07 against `build` at `597a1e8` (branch `step-03-config-gather-list`).
The step can be planned as briefed. No rule of `CLAUDE.md` or convention of `PLAN.md`
is relaxed. The brief's precondition (open question 2 answered) is met: see the next
section. Section 2 of `docs/DESIGN.md` is not changed by this plan.

The planner has **already written** two contracts in `docs/DESIGN.md` (see Deviations):
the new error kinds in §3.1's host-entry `error` row, and §3.2, the configuration file.
The implementer codes to them and changes them only to fix a disagreement with this
plan, which the step report must then explain.

## Operator answers (2026-12-07)

- **Open question 2, the local Mac:** the Mac tidepool runs on is a host without SSH.
  A configured local host runs sandy directly on the Mac (by full path, as for remote
  hosts) instead of through `ssh localhost`. Recorded by the orchestrator as **D27** in
  `docs/DESIGN.md` section 2, and open question 2 marked settled (uncommitted on this
  branch when planning began; it is committed with this step).
- How a local host is written in the config was left to the planner: a host section
  with `local = yes` (§3.2 of the design, section 4.1 below). Attaching to a local host
  is step 04's; this step only gathers from it, but the host abstraction
  (`tidepool/hosts.py`) is built so step 04 can reuse it.

## 1. Outcome

`tidepool list` reads `tidepool.conf` (`--config PATH`, else `TIDEPOOL_CONFIG`, else
`${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`), runs `sandy --print-state light` on every
configured host in parallel (over `ssh` for remote hosts, directly for the one local
host), each with a timeout, and prints a table of every session (host, short workspace,
agents, attached clients, start time in local time), with a visible mark and an
explanation on sessions that have a client attached (D24). Problems with hosts go to
stderr, one line each. `tidepool list --json` prints the step 02 document. Exit status
is 0 when every host answered, 1 when at least one did not, 2 when tidepool could not
run (bad config, bad usage), 130 on Ctrl-C. A host that is down, slow, lacks sandy, or
prints noise becomes an error entry with a precise kind and message; it never stops the
others. Four new modules: `config.py`, `hosts.py`, `gather.py`, `listing.py`.

## 2. Findings

### What was read

- `CLAUDE.md`, `PLAN.md` (conventions; briefs 03, 04, 05, 06), `docs/DESIGN.md` (with
  the uncommitted D27), `docs/SANDY-CONTRACTS.md`, `steps/01-parse-print-state.md`,
  `steps/02-merge-hosts.md`, and the code on `build` at `597a1e8`:
  `tidepool/{__init__,__main__,cli,printstate,merge,utctime}.py`, all of `tests/`,
  `tests/fixtures/README.md`, `Makefile`, `.github/workflows/check.yml`.
- The code matches the step 01 and 02 plans. What this step builds on:
  `HostResult.from_output(alias, raw) -> HostResult` (the one place bytes become a
  result), `HostResult(alias, error=HostError(kind, message))` for failures,
  `build_document(results, generated_at) -> dict` (host order = input order; raises on
  duplicate alias), `dumps_document(doc) -> str`, `normalize_utc`/`parse_utc` in
  `utctime.py`, and `printstate.escape_head(raw, limit)`.
- `tidepool/cli.py` today: a bare parser; no arguments → usage on stderr, return 2.
  `tests/test_cli.py` pins: no args → exit 2 and stderr starts `usage: tidepool`;
  `--help` → 0; `anything` → exit 2 with `tidepool: error:`. All three stay true with
  argparse subcommands (an unknown subcommand is `invalid choice`, exit 2, `tidepool:
  error:`), so **no existing test needs editing**.

### ssh(1), sshd(8), ssh_config(5) (man.openbsd.org, read 2026-12-07; no man pages are installed here)

- ssh(1): with a command, "it will be executed on the remote host instead of a login
  shell"; extra arguments are "appended to the command, separated by spaces" (so tidepool
  sends **one** pre-quoted string). `-n` redirects stdin from `/dev/null`; `-T`
  "Disable pseudo-terminal allocation"; `-t` forces one (step 04). EXIT STATUS: "the
  exit status of the remote command or with 255 if an error occurred".
- sshd(8): a command is run "via the user's shell using its `-c` option", after
  "Changes to user's home directory". The PATH it sets up is not specified ("basic
  environment"); `~/.ssh/rc` "must not write to stdout".
- ssh_config(5): `BatchMode yes`: "user interaction such as password prompts and host
  key confirmation requests will be disabled ... useful in scripts". Used, so a missing
  key or an unknown host key fails with 255 (reported as `unreachable` with ssh's own
  stderr) instead of hanging on a prompt. `ConnectTimeout` exists; **not used**: the
  per-host timeout below covers connection and sandy together, and two timers racing
  would make the reported kind depend on which fired first.
- `--` before the destination is **not** in ssh(1)'s documentation, so it is not used.
  Instead the config rejects an alias starting with `-` (section 5.2), which is what
  `--` would have protected against (`-oProxyCommand=...` as an alias).

### Avoiding shell start-up output (bash manual, zsh manual, read 2026-12-07)

- Bash, "Invoked by remote shell daemon": when run by sshd non-interactively it still
  "reads and executes commands from ~/.bashrc". Zsh reads `/etc/zshenv` and `~/.zshenv`
  for every shell ("this cannot be overridden"); `.zprofile`/`.zlogin` only for login
  shells, `.zshrc` only for interactive ones.
- So nothing on the client side can stop `~/.bashrc` (Linux hosts, bash) or `~/.zshenv`
  (macOS hosts, zsh) from running. What tidepool can do, and does: pass a command (so
  sshd runs `shell -c`, not a login shell: no `.profile`/`.zprofile`/`.zlogin`), `-T`
  (no pty, so interactive prompt hooks that emit title escapes do not run; most rc
  files also return early without a tty), `-n` plus stdin from `/dev/null`. Whatever
  still leaks is caught by step 01's strict parser and reported with the first bytes
  (`not-json`). The README gains a troubleshooting line: keep `~/.bashrc`/`~/.zshenv`
  quiet when not interactive.

### Reaching `~/.local/bin/sandy` (sandy's README and installer, read 2026-12-07)

- Sandy's `install.sh`: `INSTALL_DIR="${INSTALL_DIR:-$HOME/.local/bin}"`. So the
  default is `~/.local/bin/sandy`, but it can be elsewhere: hence a per-host `sandy`
  key in the config.
- The remote command is `~/.local/bin/sandy --print-state light`. The leading `~/` is
  tilde-expanded by the remote login shell (sh, bash, zsh, fish and csh all expand an
  unquoted leading `~/`); `.local/bin/sandy` needs no quoting. Checked here with
  `/bin/sh` (dash) and `/bin/bash`, `HOME` set to a scratch directory and
  `PATH=/usr/bin:/bin`: the command ran the scratch `sandy` with the arguments intact,
  and `~/'my dir/sandy'` (a quoted remainder after an unquoted `~/`) also expanded.
- With sandy missing, the shell's exit is **127** (dash: `sh: 1: .../sandy: not found`;
  bash: `... No such file or directory`); verified here with both. That is the
  "sandy not found" signal for remote hosts.
- Bash 5 on macOS: sandy's script (its `bash5 guard`) re-executes itself under
  `/opt/homebrew/bin/bash`, `/usr/local/bin/bash` or a bash 5 on PATH, **by absolute
  path first**, so a bare non-interactive PATH does not stop it. With none found it
  writes advice to stderr (`_sandy_bash5_advice >&2`), first line `[sandy] ERROR: sandy
  requires bash 5 or newer; this is bash ${BASH_VERSION%%(*} at ${BASH:-bash}.`, then
  `[sandy] No bash 5 or newer was found at /opt/homebrew/bin/bash, /usr/local/bin/bash
  or on PATH.` and install hints, and exits **1**. tidepool surfaces stderr in the
  `sandy-failed` message.
- **Risk not checkable here:** sandy's `--print-state` asks Docker. On a Mac host over
  non-interactive SSH, the PATH sshd gives may not contain Docker Desktop's `docker`
  (zsh `-c` does not run `/etc/zprofile`'s `path_helper`). If so, sandy would report
  `docker_reachable: false` over SSH while sessions run. tidepool must not patch PATH
  in the remote command (that would be shell-specific scraping around sandy); the Mac
  check (section 7) looks for it, and if it happens it is a question for sandy (D2),
  brought to the operator.

### Python behaviour checked (Python 3.13 here; only 3.9 features planned)

- **Dead end: `subprocess.run(..., timeout=)` or `Popen.kill()` + `communicate()` hangs
  when a grandchild holds the pipes.** A scratch script that started a sleeping child
  and slept: plain `kill()` then `communicate()` returned after **8.0 s** (the
  grandchild's sleep), not 1 s. With `start_new_session=True` and
  `os.killpg(proc.pid, SIGKILL)` it returned after **1.0 s**. Real ssh can have such
  children (a `ProxyCommand` inherits ssh's stderr), so: new session per child, kill the
  group.
- `subprocess.Popen` with `env=` searches the `PATH` of that `env` (3.13 source:
  `os.get_exec_path(env)`); not re-checkable for 3.9 here, so the plan sidesteps it:
  resolve `ssh` with `shutil.which("ssh", path=env["PATH"])` (available since 3.3) and
  pass the absolute path as `executable=`, keeping `argv[0] == "ssh"`.
  `shutil.which("ssh", path="/nonexistent")` → `None` (checked).
- `shlex.quote(".local/bin/sandy")` → `.local/bin/sandy`; `shlex.quote("my dir/sandy")`
  → `'my dir/sandy'`; `shlex.quote("--print-state")` → unchanged.
- `configparser` (interpolation off), checked: no section header →
  `MissingSectionHeaderError` (`.lineno`); repeated section → `DuplicateSectionError`
  (`.section`, `.lineno`); repeated key → `DuplicateOptionError` (`.option`,
  `.section`, `.lineno`); a junk line or a stray indented line → `ParsingError`
  (`.errors`, a list of `(lineno, line)`; 3.13 may raise a subclass). Their `str()`
  contains newlines and a tab, and wording differs between versions, so **messages are
  built from the attributes**, with `str(e)` whitespace-collapsed only as a fallback for
  any other `configparser.Error`. A `[DEFAULT]` key is silently copied into every
  section (`p.defaults()`), so it is rejected. `local = yes ; c` gives the value
  `yes ; c` (no inline comments by default), so inline comments are documented as
  unsupported. `[ host a ]` gives section name `' host a '`. An empty `[host a]`
  section is fine.
- `TZ=EST5` (a POSIX TZ string; no tz database needed) makes
  `datetime(...,tzinfo=utc).astimezone()` give UTC−5 on glibc
  (`2026-12-01T08:00:00Z` → `2026-12-01 03:00`); POSIX TZ strings also work on macOS's
  libc. Used for one end-to-end test; the renderer otherwise takes an explicit `tz`.

### Not checkable here

Real SSH to real hosts, a real Mac host's PATH for Docker, a real local sandy on the
Mac, real start-up noise. All are Mac checks in section 7.

## 3. Files

| File | Change |
|---|---|
| `tidepool/hosts.py` | New. `Host`, the default sandy path, and the shared "sandy by full path" invocation (`sandy_argv`, `remote_command`, `local_sandy_path`). Step 04 reuses it. |
| `tidepool/config.py` | New. `Config`, `ConfigError`, `config_path`, `load_config`. |
| `tidepool/gather.py` | New. Runs every host in parallel with a timeout; `classify` (pure) turns a process outcome into a `HostResult`; `gather`. |
| `tidepool/listing.py` | New. Pure renderer: document → (stdout text, stderr text) for `list`; `short_workspace`, `exit_status`. |
| `tidepool/cli.py` | Change. Subcommand `list` with `--json` and `--config`. |
| `tests/fakes/__init__.py` | New. `FakeHosts` helper that builds a fake `ssh`, fake remote homes and a fake local sandy in a temporary directory. |
| `tests/fakes/fake_host.py` | New. The fake program behind `ssh` and `sandy` (section 6.1). |
| `tests/test_hosts.py`, `tests/test_config.py`, `tests/test_gather.py`, `tests/test_listing.py`, `tests/test_list_cli.py` | New. Section 6. |
| `tests/fixtures/gather/bash5-advice.txt` | New. Sandy's bash-5 advice as stderr, approximated from sandy's script (section 6.1). |
| `tests/fixtures/list/six-hosts.stdout.txt`, `tests/fixtures/list/six-hosts.stderr.txt` | New golden files, exact content in section 4.5. |
| `tests/fixtures/README.md` | Add `## gather/` and `## list/` sections saying what each file is and where it came from. |
| `README.md` | Change. Replace "Planned use" with real use of `list` and the config file; keep the not-built-yet note for `iterm`; add the "last attach wins" sentence and the quiet-start-up troubleshooting line. |
| `docs/DESIGN.md` | Already changed by the planner (§3 gather bullet, §3.1 error kinds, §3.2). D27 and open question 2 by the orchestrator. Nothing more unless a disagreement is found. |

Not changed: `tidepool/printstate.py`, `tidepool/merge.py`, `tidepool/utctime.py`,
`docs/SANDY-CONTRACTS.md`, `.github/`, every existing test and fixture.

## 4. Interfaces

All modules start `from __future__ import annotations` and use only the standard
library, 3.9-compatible.

### 4.1 `tidepool/hosts.py`

```python
DEFAULT_SANDY = "~/.local/bin/sandy"
GATHER_SSH_OPTIONS = ("-n", "-T", "-o", "BatchMode=yes")
PRINT_STATE_ARGS = ("--print-state", "light")

@dataclass(frozen=True)
class Host:
    alias: str
    local: bool = False
    sandy: str = DEFAULT_SANDY      # absolute, or "~/" + non-empty remainder

def remote_command(sandy: str, args: Sequence[str]) -> str: ...
def local_sandy_path(sandy: str, env: Mapping[str, str]) -> str: ...
def sandy_argv(host: Host, args: Sequence[str], *, ssh_options: Sequence[str] = (),
               env: Optional[Mapping[str, str]] = None) -> List[str]: ...
```

- `remote_command("~/.local/bin/sandy", ["--print-state", "light"])` →
  `"~/.local/bin/sandy --print-state light"`. Rule: a path starting `~/` becomes
  `"~/" + shlex.quote(rest)`; any other path `shlex.quote(path)`; then each arg
  `shlex.quote(arg)`, all joined by single spaces. (`~/my dir/s` →
  `~/'my dir/s'`.) Validation is the config's job; this function trusts its input.
- `local_sandy_path(sandy, env)`: `~/rest` → `os.path.join(home, rest)` where
  `home = env.get("HOME") or os.path.expanduser("~")`; an absolute path unchanged.
- `sandy_argv(host, args, ssh_options=..., env=...)`:
  - remote: `["ssh", *ssh_options, host.alias, remote_command(host.sandy, args)]`;
  - local: `[local_sandy_path(host.sandy, env or os.environ), *args]` (no shell, no ssh;
    `ssh_options` ignored).
- For gathering, `sandy_argv(host, PRINT_STATE_ARGS, ssh_options=GATHER_SSH_OPTIONS)`
  is **exactly** `["ssh", "-n", "-T", "-o", "BatchMode=yes", "host-a",
  "~/.local/bin/sandy --print-state light"]` for `Host("host-a")`. Step 04 will call
  `sandy_argv(host, ["--attach", "--workspace", path], ssh_options=("-t",))`.

### 4.2 `tidepool/config.py`

```python
DEFAULT_TIMEOUT = 10.0
MAX_TIMEOUT = 300.0
ALIAS_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.@-]*")   # fullmatch, len <= 253

class ConfigError(Exception):
    def __init__(self, path: str, problem: str) -> None: ...
    # .path, .problem; str(e) == f"{path}: {problem}"

@dataclass(frozen=True)
class Config:
    path: str
    hosts: Tuple[Host, ...]          # file order, >= 1
    timeout: float
    def host(self, alias: str) -> Optional[Host]: ...   # for step 04

def config_path(cli_value: Optional[str], environ: Mapping[str, str]) -> str: ...
def load_config(path: str) -> Config: ...
def parse_config(text: str, path: str) -> Config: ...   # load_config reads, then calls this
```

`config_path`: `cli_value` if not `None` and non-empty; else `environ["TIDEPOOL_CONFIG"]`
if non-empty; else `os.path.join(environ["SANDY_HOME"], "tidepool.conf")` if
`SANDY_HOME` is non-empty; else `os.path.join(home, ".sandy", "tidepool.conf")` with
`home = environ.get("HOME") or os.path.expanduser("~")`. No `~` expansion of the
returned value, no `abspath`: the path is shown as resolved.

`load_config` problems (`ConfigError(path, problem)`; exact `problem` strings, tests
match them):

| Condition | `problem` |
|---|---|
| file missing (`FileNotFoundError`) | `no such file; create it with one [host ALIAS] section per host (see README)` |
| a directory (`IsADirectoryError`) | `is a directory, not a file` |
| other `OSError` | `cannot read: {e.strerror}` |
| not UTF-8 | `is not valid UTF-8` |
| `MissingSectionHeaderError` | `line {lineno}: text before the first [section]` |
| `DuplicateSectionError` | `line {lineno}: section [{section}] appears twice` |
| `DuplicateOptionError` | `line {lineno}: key {option} appears twice in [{section}]` |
| `ParsingError` | `line {lineno}: cannot parse {line!r}` (first entry of `.errors`, line stripped of its newline) |
| other `configparser.Error` | `cannot parse: {" ".join(str(e).split())}` |
| `[DEFAULT]` with keys | `[DEFAULT] is not supported; put keys in [tidepool] or a [host ALIAS] section` |
| section neither `tidepool` nor `host ALIAS` | `unknown section [{name}]` |
| `[host]` / `[host ]` (no alias) | `section [{name}] needs an alias: [host ALIAS]` |
| alias fails `ALIAS_RE` or longer than 253 | `[{name}]: {alias!r} is not a valid host alias (letters, digits, and _ . @ -, not starting with - or .)` |
| two sections with the same alias | `host {alias} is configured twice` |
| key other than `local`, `sandy` in a host section | `[{name}]: unknown key {key}` |
| key other than `timeout` in `[tidepool]` | `[tidepool]: unknown key {key}` |
| `local` not a configparser boolean | `[{name}]: local must be yes or no, not {value!r}` |
| `sandy` empty, relative, `~` alone, `~user/...`, ends with `/`, or has a control character (`\x00`–`\x1f`, `\x7f`) | `[{name}]: sandy must be a full path (absolute, or starting ~/), not {value!r}` |
| more than one `local = yes` | `only one host can be local; {a} and {b} both are` (first two in file order) |
| `timeout` not a finite number, or not `0 < t <= 300` | `[tidepool]: timeout must be a number of seconds greater than 0 and at most 300, not {value!r}` |
| no host sections | `no hosts configured; add a [host ALIAS] section` |

Section names: `tidepool` exactly, or matched by `host[ \t]+(\S+)[ \t]*` (fullmatch;
`[host  a]` is alias `a`; `[Host a]`, `[ host a ]`, `[host a b]` are unknown sections,
except `host` followed by only whitespace, which is the "needs an alias" case). Keys are
case-insensitive (configparser lowercases them). Values are as configparser gives them
(surrounding whitespace stripped). Booleans via `ConfigParser.getboolean` rules
(`1/yes/true/on`, `0/no/false/off`). Problems are checked in file order, first problem
wins; the table order is the order of checks within a section.

`ConfigParser(interpolation=None)` with default `strict=True`, default comment
prefixes, no inline comments. Read with `open(path, encoding="utf-8")`.

### 4.3 `tidepool/gather.py`

```python
@dataclass(frozen=True)
class Outcome:
    returncode: Optional[int]   # None if timed out or not started
    stdout: bytes
    stderr: bytes
    timed_out: bool = False
    launch_error: Optional[OSError] = None
    executable: Optional[str] = None   # what was (or would be) run, for messages

def classify(host: Host, outcome: Outcome, timeout: float) -> HostResult: ...
def describe_stderr(raw: bytes, limit: int = 400) -> str: ...
def run_host(host: Host, timeout: float, env: Mapping[str, str],
             tracker: "_Tracker") -> HostResult: ...
def gather(hosts: Sequence[Host], timeout: float,
           env: Optional[Mapping[str, str]] = None) -> List[HostResult]: ...
```

`classify` (pure; the table the tests walk). `stderr_text = describe_stderr(stderr)`.

| Situation | `kind` | `message` |
|---|---|---|
| `timed_out` | `timeout` | `no answer within {timeout:g} seconds` |
| remote, `ssh` not on PATH (`launch_error` is `FileNotFoundError` and executable is `None`) | `ssh-not-found` | `ssh was not found on PATH` |
| local, `FileNotFoundError` | `sandy-not-found` | `sandy not found at {path} on this machine` |
| local, `PermissionError` | `sandy-not-found` | `sandy at {path} on this machine is not executable` |
| any other `launch_error` | `launch-failed` | `could not run {executable}: {strerror or str(e)}` |
| `returncode < 0` | `killed` | `ssh was killed by signal {n}` (local: `sandy was killed by signal {n}`) |
| remote, 255 | `unreachable` | `ssh could not reach the host (exit 255): {stderr_text}` |
| remote, 127 | `sandy-not-found` | `sandy not found at {host.sandy} (exit 127): {stderr_text}` |
| other non-zero (remote, or local including 127 and 255) | `sandy-failed` | `sandy exited with status {code}: {stderr_text}` |
| 0 | from step 01/02 | `HostResult.from_output(host.alias, stdout)` (stderr ignored) |

`describe_stderr(raw, limit=400)`: decode UTF-8 with `errors="replace"`; split into
lines; strip each; drop empty ones; join with one space; replace every remaining control
character (`\x00`–`\x1f`, `\x7f`–`\x9f`) with `\xNN`; if longer than `limit`, cut to
`limit` and append `...`; empty result → `(no error output)`.

`run_host`: build argv with `sandy_argv(host, PRINT_STATE_ARGS,
ssh_options=GATHER_SSH_OPTIONS, env=env)`. Remote: `exe = shutil.which("ssh",
path=env.get("PATH", os.defpath))`; `None` → `ssh-not-found` without starting anything.
Local: `exe = argv[0]`. Then `Popen(argv, executable=exe, stdin=DEVNULL, stdout=PIPE,
stderr=PIPE, env=dict(env), start_new_session=True)`; `OSError` from `Popen` →
`launch_error`. `communicate(timeout=timeout)`; on `TimeoutExpired`,
`os.killpg(proc.pid, SIGKILL)` (ignore `ProcessLookupError`) then `communicate()` and
mark `timed_out`. The `Popen` is registered with the tracker before `communicate` and
removed after.

`gather(hosts, timeout, env=None)`: `env = dict(os.environ) if env is None else env`.
A `ThreadPoolExecutor(max_workers=len(hosts))` (not used as a context manager), one
`run_host` per host, results returned **in `hosts` order**. On `KeyboardInterrupt`
while waiting: `os.killpg(SIGKILL)` every tracked process group, then
`executor.shutdown(wait=True)`, then re-raise. `[]` hosts → `[]`. `gather` never raises
for a host problem: an unexpected exception inside `run_host` becomes `launch-failed`
with `str(e)` (so one host's bug cannot hide the others).

### 4.4 `tidepool/listing.py` and `tidepool/cli.py`

```python
ATTACHED_MARK = "!"
LEGEND = ("! a client is attached: opening that session from tidepool will displace "
          "it (the last attach wins)")

def short_workspace(path: str) -> str: ...
def render_list(document: Mapping[str, Any], tz: Optional[tzinfo] = None) -> Tuple[str, str]: ...
def exit_status(document: Mapping[str, Any]) -> int: ...   # 0 or 1
```

- `short_workspace`: if `path` fullmatches `/(?:Users|home)/[^/]+(/.*)?` → `"~" +
  (group 1 or "")`; else `path`. (`/Users/user/dev/x` → `~/dev/x`; `/home/user` → `~`;
  `/srv/x` → `/srv/x`.) A display convenience only; the document keeps full paths.
- `render_list` → `(stdout, stderr)`:
  - stdout, when there is at least one session: a header row `HOST`, `WORKSPACE`,
    `AGENTS`, `CLIENTS`, `STARTED`, then one row per session in document order. Cells:
    host; `short_workspace(workspace_path)`; agents `unknown` if `null`, `none` if
    `[]`, else joined with `,`; clients `unknown` if `null`, the number, and for a
    number > 0 the number + `" !"`; started `unknown` if `null`, else
    `parse_utc(v).astimezone(tz)` formatted `%Y-%m-%d %H:%M` (with `tz=None`,
    `astimezone()` uses the Mac's local zone, D15). Every cell passes through a
    printable filter (control characters `\x00`–`\x1f`, `\x7f`–`\x9f` → `\xNN`) before
    widths are computed. Each column is left-justified to its widest cell, columns are
    joined by two spaces, each line `rstrip()`ed and ended with `\n`. If any session
    has clients > 0: an empty line, then `LEGEND` + `\n`.
  - stdout, with no sessions: `no running sessions\n`.
  - stderr: for each host in document order: if `status` is `error`,
    `tidepool: {alias}: {kind}: {message}`; else, if `docker_reachable` is `false`,
    `tidepool: {alias}: Docker is not reachable on this host; its sessions are unknown`;
    then each unattachable `tidepool: {alias}: {message}`; then each warning
    `tidepool: {alias}: warning: {warning}`. Each line through the printable filter,
    ended with `\n`. Empty string when there is nothing.
- `exit_status`: 1 if any host has `status == "error"`, else 0. Docker unreachable,
  unattachable sessions and warnings do not make it 1: the host answered.
- `render_list` refuses a document whose `schema_version` is not 1:
  `ValueError("tidepool document schema_version {v!r}; this tidepool reads 1")`.

CLI (`tidepool/cli.py`):

```
tidepool list [--json] [--config PATH]
```

- `main(argv=None) -> int`. Subparsers with `dest="command"`. No command → print usage
  to stderr, then `tidepool: error: a command is required` to stderr, return 2 (the
  existing tests still pass).
- `list`: `path = config_path(args.config, os.environ)`; `load_config(path)`; on
  `ConfigError` print `tidepool: {e}` to stderr and return 2. Then `results =
  gather(config.hosts, config.timeout)`; `doc = build_document(results,
  datetime.now(timezone.utc))` (the only clock read). `--json`: write
  `dumps_document(doc)` to stdout. Otherwise write `render_list(doc)`'s two parts to
  stdout and stderr. Return `exit_status(doc)`. `KeyboardInterrupt` anywhere in `list`:
  print `tidepool: interrupted` to stderr, return 130.
- `--config` belongs to the `list` subparser (step 06's `iterm` will add the same
  option through a shared helper `add_config_option(parser)`, defined now in `cli.py`).
- The program's description line is unchanged.

### 4.5 Golden files for `list`

Input: `tests/fixtures/merge/document-six-hosts.json` (the step 02 golden document),
`tz = timezone(timedelta(hours=-5))`. Written by hand from this plan, not generated.

`tests/fixtures/list/six-hosts.stdout.txt` (386 bytes, sha256
`e424016ca6bec5966d9586cbe7181aea8f20cb7169015505021576e778c12983`; the block below
followed by one newline):

```
HOST    WORKSPACE       AGENTS   CLIENTS  STARTED
host-c  ~/dev/alpha     claude   0        2026-12-01 03:00
host-c  ~/dev/beta      unknown  2 !      2026-12-02 05:15
host-a  ~/dev/foo/zork  claude   1 !      2026-04-20 09:00
host-d  ~/dev/alpha     claude   1 !      2026-12-01 03:00

! a client is attached: opening that session from tidepool will displace it (the last attach wins)
```

`tests/fixtures/list/six-hosts.stderr.txt` (586 bytes, sha256
`647ec3a69763ca2c0f4476727a0ee19cbfebcc5fb5e1bce969504445549104e0`; the block below
followed by one newline; the backslashes are literal characters):

```
tidepool: host-d: daemon session legacy-4444dddd is running but sandy does not know its workspace path
tidepool: host-d: daemon session orphan-5555eeee is running but sandy lists no sandbox for it
tidepool: host-e: not-json: output is not a single JSON document (Expecting value: line 1 column 1 (char 0)); received 41 bytes, starting: \x1b]0;user@host-e: ~\x07{"schema_version": 4}\n
tidepool: host-f: Docker is not reachable on this host; its sessions are unknown
tidepool: host-g: unsupported-schema: sandy --print-state reported schema_version 5; tidepool supports schema_version 4
```

(Hashes from the planner's throwaway prototype of these rules. If the implementer's
output differs, the code or the plan is wrong; do not regenerate the file, report it.)

## 5. Behaviour and edge cases

1. **Host order is config order**, whatever order the threads finish in; the document
   (step 02) never sorts hosts.
2. **Alias safety.** An alias cannot start with `-` or `.` and has no whitespace or
   shell characters, so it cannot be read by ssh as an option and needs no quoting in
   later profile commands. `user@host` is allowed (`@`); `host:port` is not (ssh's
   destination does not take it; put the port in `~/.ssh/config`).
3. **Remote command is one string, sent as one argv element**, built by
   `remote_command`; with the default path it contains no quotes at all, so it works
   in any login shell. A custom `sandy` path needing quotes assumes a POSIX-like login
   shell (sh, bash, zsh); documented in the README.
4. **Local host (D27)**: no ssh, no shell. The path is `~`-expanded on this machine
   from `HOME` in the environment passed to `gather`. It inherits tidepool's own
   environment. 127 and 255 from a local sandy are ordinary `sandy-failed`.
5. **Exit-code classification is exactly section 4.3.** A remote command that itself
   exits 255 is indistinguishable from an ssh failure (ssh(1)); sandy's
   `--print-state` does not use 255. Signal death of the child we did not kill is
   `killed`, not `timeout`.
6. **Timeout is per host, and the hosts run together,** so the whole `list` takes about
   the slowest host, bounded by `timeout` plus process start-up. On timeout the whole
   process group is killed (Findings: the grandchild dead end) and the host gets
   `timeout`, even if partial output arrived.
7. **stdin is `/dev/null` and each child is in its own session** (no controlling
   terminal), so neither ssh nor sandy can prompt; together with `BatchMode=yes` a
   host needing a password or a host-key answer fails fast as `unreachable` with ssh's
   message.
8. **Exit 0 with noise** goes to step 01's parser and becomes `not-json` with the first
   bytes; tidepool never searches the output for JSON.
9. **Bash-5 advice** arrives as `sandy-failed` with the advice text (lines joined) in
   the message, bounded at 400 characters plus `...`.
10. **Ctrl-C** kills every running child's process group and exits 130 promptly; no
    child is left running.
11. **`list --json` is the step 02 document, byte for byte** (`dumps_document`), with
    `generated_at` the time after gathering. It is written even when hosts failed; the
    exit status says so.
12. **Exit statuses:** 0 every host answered; 1 at least one host entry has
    `status: "error"`; 2 tidepool could not run (config problem, usage); 130 interrupted.
    Docker unreachable is an answer (0).
13. **Untrusted text is made printable before it reaches a terminal**: cells and stderr
    lines in human output (a workspace path containing `\x1b[2J` is shown as the text
    `\x1b[2J`). `--json` relies on `ensure_ascii` JSON escaping.
14. **Times shown in local time, minutes precision, no zone suffix**, absolute (D15).
    A time the merge turned into `null` shows `unknown`.
15. **The config is read once, at start.** A config error writes nothing to stdout.
16. **Never the real config in tests**: every test sets `TIDEPOOL_CONFIG` or `--config`
    to a temporary file, or sets `HOME` (and clears `SANDY_HOME`) to a temporary
    directory.

## 6. Tests

All `unittest`. Process-level tests run `sys.executable -m tidepool ...` with
`cwd` = repository root and an explicit `env` built from a minimal base (`PATH`
= fake bin directory + `os.pathsep` + the real `PATH`; `HOME` = a temporary directory;
`SANDY_HOME` and `TIDEPOOL_CONFIG` removed unless a test sets them; `TZ=EST5` where times
are compared). Nothing writes outside `tempfile.TemporaryDirectory()`.

### 6.1 Fakes (`tests/fakes/`)

`tests/fakes/fake_host.py`: one program, run as `python fake_host.py ROLE ARGS...`,
`ROLE` being `ssh` or `sandy`. 3.9 syntax, standard library only. Every run appends one
JSON line `{"role", "argv", "pid", "alias", "cwd"}` to `$FAKE_LOG` (one `os.write` on an
`O_APPEND` descriptor).

- **`ssh` role**: alias = `argv[-2]`, command = `argv[-1]`. Reads
  `$FAKE_HOSTS/<alias>.json`; if missing, writes `ssh: Could not resolve hostname
  <alias>: Name or service not known` to stderr and exits 255. Scenario keys:
  - `"mode": "scripted"` (default): `sleep` (seconds, before output),
    `grandchild_sleep` (start a child `python -c "import time; time.sleep(N)"` that
    inherits stdout/stderr, then continue), `stdout_file` (a path under
    `tests/fixtures/`, copied byte for byte), `stdout` (text, UTF-8 encoded), `stderr`
    (text) or `stderr_file`, `exit` (int, default 0), `signal` (kill itself with this
    signal instead of exiting).
  - `"mode": "exec"`: run `/bin/sh -c <command>` with `cwd` and `HOME` = the scenario's
    `home`, `PATH=/usr/bin:/bin` (no `.local/bin`), `FAKE_ALIAS=<alias>`, `FAKE_LOG` and
    `FAKE_HOSTS` passed through; exit with its status, its stdout/stderr passed through.
    This proves the real command string works in a real POSIX shell without
    `~/.local/bin` on PATH.
- **`sandy` role**: scenario `$FAKE_HOSTS/<FAKE_ALIAS or "_local">.sandy.json`, same
  scripted keys; also logs its argv, proving `--print-state light` arrived as two
  arguments.

`tests/fakes/__init__.py`: `class FakeHosts` (context manager over a temporary
directory) with `bin_dir` (contains `ssh`, a `#!/bin/sh` wrapper `exec <quoted
sys.executable> <quoted fake_host.py> ssh "$@"`, mode 0755), `add_remote(alias,
**scenario)`, `add_remote_home(alias, with_sandy=True, sandy_scenario=...)` (creates
`homes/<alias>/.local/bin/sandy` as a wrapper for the `sandy` role, and an `exec`
scenario), `add_local_sandy(home, **scenario)`, `env(**extra)`, `log()` (parsed lines),
`write_config(text) -> path`. Not collected as tests (`unittest` discovers `test*.py`).

`tests/fixtures/gather/bash5-advice.txt`: approximated from sandy's `bash5 guard`
(`main`, 2026-12-07); the first two lines are sandy's text with a sample version, the
rest a sanitised stand-in for the macOS install hints:

```
[sandy] ERROR: sandy requires bash 5 or newer; this is bash 3.2.57 at /bin/bash.
[sandy] No bash 5 or newer was found at /opt/homebrew/bin/bash, /usr/local/bin/bash or on PATH.
[sandy]   Install one:  brew install bash
[sandy]   Then put it first on PATH, in your shell's startup file:
[sandy]     eval "$(/opt/homebrew/bin/brew shellenv)"   # Intel Macs: /usr/local/bin/brew
```

### 6.2 Criteria, tests, and what each proof runs against

**Brief: config location, override, missing or malformed file.** (`tests/test_config.py`, real code, temporary files.)

- `test_path_defaults_to_sandy_home`: `{"SANDY_HOME": "/x/sh", "HOME": "/x/h"}` →
  `/x/sh/tidepool.conf`.
- `test_path_falls_back_to_home_when_sandy_home_unset_or_empty` (subtests: absent, `""`)
  → `/x/h/.sandy/tidepool.conf`.
- `test_cli_value_beats_env_beats_default`: `--config` > `TIDEPOOL_CONFIG` > `SANDY_HOME`;
  an empty `TIDEPOOL_CONFIG` is ignored.
- `test_example_in_design_parses`: the `ini` block extracted from `docs/DESIGN.md` §3.2
  parses to hosts `host-a` (defaults), `host-b` (`sandy=/opt/sandy/bin/sandy`), `mac`
  (`local=True`), in that order, timeout 10.0 (keeps the documented contract honest).
- `test_defaults`: `[host a]` alone → `Host("a")`, `local False`, sandy
  `~/.local/bin/sandy`, timeout 10.0.
- `test_each_problem_is_named` (subtests, one per row of the 4.2 table): `str(e)`
  equals `f"{path}: {problem}"` exactly, `path` being the temporary file's path.
- `test_host_order_is_file_order`, `test_config_host_lookup`.
- Process level (`tests/test_list_cli.py`, fake-free because no host is reached):
  `test_missing_config_names_file_exit_2` (`TIDEPOOL_CONFIG` → nonexistent file in tmp:
  exit 2, stdout empty, stderr `tidepool: <path>: no such file; ...`);
  `test_default_path_used_when_nothing_set` (`HOME`=tmp, no `SANDY_HOME`, no
  `TIDEPOOL_CONFIG`: stderr names `<tmp>/.sandy/tidepool.conf`, proving the default
  resolution without touching the real file); `test_malformed_config_exit_2`
  (`--config` to a file with a junk line: stderr names the file and `line 2`).

**Brief: sandy reached without `~/.local/bin` on PATH; exact argv to ssh.**

- `tests/test_hosts.py` (real code): `test_gather_argv_is_exact` (the list in 4.1);
  `test_custom_absolute_path_is_quoted` (`/opt/my sandy/sandy` →
  `"'/opt/my sandy/sandy' --print-state light"`); `test_tilde_path_keeps_tilde_unquoted`
  (`~/my dir/sandy` → `"~/'my dir/sandy' --print-state light"`);
  `test_args_are_quoted` (`--workspace`, `/w/a b` → `'/w/a b'`);
  `test_local_argv_has_no_ssh` (`Host("mac", local=True)` with `HOME=/x/h` →
  `["/x/h/.local/bin/sandy", "--print-state", "light"]`).
- `tests/test_gather.py` (fake ssh, **real `/bin/sh`**): `test_argv_reaching_ssh_is_exact`
  (log's `argv` equals `["-n", "-T", "-o", "BatchMode=yes", "host-a",
  "~/.local/bin/sandy --print-state light"]`);
  `test_remote_command_runs_without_local_bin_on_path` (`exec` mode, remote home with a
  fake sandy printing `light-two-sessions.json`: result is `ok` with 2 sessions; the
  sandy log line has argv `["--print-state", "light"]` and `cwd` = that home);
  `test_tilde_path_with_space_runs` (`sandy = ~/my dir/sandy`, exec mode: `ok`).

**Brief: with a fake ssh — sandy missing, bash-5 advice, timeout, exit 255.** (`tests/test_gather.py`.)

- `test_missing_sandy_is_sandy_not_found` (exec mode, home without sandy; the real
  `/bin/sh` gives 127): kind `sandy-not-found`, message starts `sandy not found at
  ~/.local/bin/sandy (exit 127): ` and contains `not found` or `No such file`.
  Against fake ssh + real shell.
- `test_bash5_advice_is_surfaced` (scripted: `stderr_file` bash5-advice, exit 1): kind
  `sandy-failed`, message starts `sandy exited with status 1: [sandy] ERROR: sandy
  requires bash 5 or newer; this is bash 3.2.57 at /bin/bash. [sandy] No bash 5`.
- `test_timeout_reported_while_others_complete`: hosts `fast-1` (two-sessions), `slow`
  (`sleep: 30`), `fast-2` (spec example), timeout 1.0 → `slow` is `timeout` with
  message `no answer within 1 seconds`, the fast hosts `ok`, elapsed < 4 s.
- `test_timeout_kills_grandchildren` (`slow` with `grandchild_sleep: 30` and `sleep:
  30`, timeout 1.0): elapsed < 4 s, and the grandchild's pid (the fake logs it) is gone
  within 2 s after `gather` returns (`os.kill(pid, 0)` → `ProcessLookupError`, polled).
- `test_exit_255_is_unreachable` (scripted exit 255 with `ssh: connect to host host-a
  port 22: Connection refused`): kind `unreachable`, message ends with that text.
  Also `test_unknown_alias_is_unreachable` (no scenario file).
- Added: `test_ssh_missing_from_path` (PATH without fake bin or any `ssh`: set `PATH`
  to an empty temp dir; `ssh-not-found` for each remote host, the local host still
  answers); `test_killed_by_signal` (scenario `signal: 15` → `killed`, `ssh was killed
  by signal 15`); `test_other_exit_is_sandy_failed` (exit 2, empty stderr →
  `sandy exited with status 2: (no error output)`).
- `test_classify_table` (pure, subtests per row of 4.3, hand-built `Outcome`s, both
  remote and local hosts): exact kind and message. Real code, no processes.
- `test_describe_stderr` (pure): line joining, control characters escaped, 400-char
  bound with `...`, invalid UTF-8 replaced, empty → `(no error output)`.

**Brief: noise before the JSON reported with the first bytes.**

- `test_noise_before_json_is_not_json` (scripted `stdout` =
  `"\u001b]0;user@host-a: ~\u0007"` + the two-sessions JSON): kind `not-json`, message
  contains `starting: \x1b]0;user@host-a: ~\x07{` (literal backslashes). Fake ssh, real
  parser.

**Brief: hosts queried in parallel.**

- `test_hosts_run_in_parallel`: five hosts, each `sleep: 1.2` then valid output,
  timeout 10 → all `ok`, elapsed ≥ 1.2 s and < 3.5 s (the sum would be 6 s). Fake ssh.
- `test_results_in_config_order`: hosts sleep 0.6, 0.0, 0.3 s; results' aliases are in
  the given order.

**Local host (D27, added).**

- `test_local_host_runs_sandy_directly` (fake sandy at `<tmp home>/.local/bin/sandy`,
  `HOME` = tmp, one remote and one local host): local result `ok`; the log has a
  `sandy` line with `alias` `null` (no `FAKE_ALIAS`) and **no** `ssh` line for the
  local alias. Fake sandy.
- `test_local_sandy_missing` → `sandy-not-found`, `sandy not found at <tmp
  home>/.local/bin/sandy on this machine`; `test_local_sandy_not_executable` (file
  without the execute bit) → `... is not executable`.

**Brief: `list` shows host, short workspace, agents, clients, local start time; null as unknown; D24 warning.** (`tests/test_listing.py`, pure renderer on documents.)

- `test_golden_six_hosts`: `render_list(document-six-hosts.json, tz=UTC−5)` equals the
  two golden files exactly. Proves columns, `unknown` for `null` agents, `!` marks and
  legend, the host-problem lines, and local-time conversion.
- `test_nulls_shown_as_unknown`: a session with `agents`, `attached_clients`,
  `started_at` all `null` shows `unknown` in all three columns and no `!`; `agents: []`
  shows `none`; `attached_clients: 0` shows `0` (not `unknown`).
- `test_no_legend_without_attached_clients`; `test_no_sessions_message`.
- `test_short_workspace` (subtests per 4.4 examples).
- `test_control_characters_are_escaped` (workspace `/srv/a\x1b[2Jb` → cell
  `/srv/a\x1b[2Jb` as literal text; an error message with `\x07` likewise).
- `test_refuses_unknown_document_version`.
- `test_exit_status` (all ok → 0; one error → 1; Docker unreachable only → 0).
- `test_local_timezone_by_default` (process level, `TZ=EST5`, in
  `tests/test_list_cli.py`, below): proves `tz=None` uses the local zone.

**Brief: `list --json` equals the step 02 document; exit status distinguishes.** (`tests/test_list_cli.py`, process level, fake ssh.)

- `test_list_json_equals_document`: config with `host-c` (two-sessions), `host-a`
  (spec example), `host-e` (noisy stdout as in the step 02 golden), `host-f` (docker
  unreachable), `host-g` (`{"schema_version": 5}`); the parsed stdout, with
  `generated_at` removed, equals `build_document([HostResult.from_output(...) for the
  same bytes], any time)` with `generated_at` removed; `generated_at` matches
  `^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$` and lies between times taken before and after the
  run; the text ends with one newline and equals `dumps_document(json.loads(stdout))`.
  Exit 1.
- `test_list_human_end_to_end` (same hosts minus `host-g`, `TZ=EST5`): stdout has the
  header, the `host-c` and `host-a` rows with `2026-12-01 03:00` etc., the legend;
  stderr has the `host-e: not-json:` line and the `host-f` Docker line. Exit 1.
- `test_all_hosts_ok_exits_0` and `test_docker_unreachable_only_exits_0`.
- `test_ctrl_c_exits_130_and_leaves_no_children`: one host `sleep: 30`, timeout 60;
  start `python -m tidepool list` with `Popen`, poll the fake log (≤ 5 s) until the fake
  has started, `send_signal(SIGINT)`; the process exits within 5 s with 130, stderr
  ends `tidepool: interrupted\n`, and the fake's pid is gone (polled ≤ 2 s).
- Existing `tests/test_cli.py` still passes unchanged (no args → 2 + usage; `--help`;
  unknown command → 2).

**Sanitisation (added, CLAUDE.md rule).** `test_new_fixtures_use_placeholders`
(`tests/test_listing.py`): every `/Users/…` or `/home/…` in `tests/fixtures/gather/`
and `tests/fixtures/list/` starts `/Users/user/` or `/home/user/`; hosts in them match
`host-[a-z]`.

**Purity of the renderer (added, D9).** `test_listing_imports_no_io`: `ast`-walk of
`listing.py`; imports ⊆ {`__future__`, `datetime`, `re`, `typing`, `tidepool.utctime`};
no `open`, `print`, `now`, `environ`.

Every gather and CLI proof runs against the fake `ssh` (and, where stated, the real
`/bin/sh`); config, hosts, classify and listing proofs run the real code on real
fixtures. Nothing proves behaviour against a real host: that is section 7's Mac check.

## 7. Verification

From the repository root:

```sh
make check                                    # whole gate, nothing skipped
python3 -m unittest tests.test_config tests.test_hosts tests.test_gather tests.test_listing tests.test_list_cli -v
sha256sum tests/fixtures/list/six-hosts.stdout.txt tests/fixtures/list/six-hosts.stderr.txt
#   e424016ca6bec5966d9586cbe7181aea8f20cb7169015505021576e778c12983
#   647ec3a69763ca2c0f4476727a0ee19cbfebcc5fb5e1bce969504445549104e0
git status --short          # only section 3's files, this plan, docs/DESIGN.md
grep -rnE '/Users/[a-z]|/home/[a-z]' tests/fixtures | grep -vE '/Users/user/|/home/user/'   # no output
python3 -m tidepool list --help
```

Mutations the verifier should try in a scratch copy, each turning a named test red:
use `proc.kill()` instead of `killpg` (`test_timeout_kills_grandchildren`); run hosts
sequentially (`test_hosts_run_in_parallel`); return results in completion order
(`test_results_in_config_order`); quote the whole `~/.local/bin/sandy` with
`shlex.quote` (`test_remote_command_runs_without_local_bin_on_path`); call bare
`sandy` (`test_gather_argv_is_exact`, and the exec test fails with 127); drop stderr
from `sandy-failed` (`test_bash5_advice_is_surfaced`); exit 0 when a host failed
(`test_list_json_equals_document`); print `None` for nulls (`test_nulls_shown_as_unknown`).

**For Dan (Mac checks, for step 09's list).** In a checkout of this branch on the Mac,
with `~/.sandy/tidepool.conf` listing his hosts (`[host <alias>]` per SSH alias, and
`[host mac]` / `local = yes` for the Mac itself):

1. `python3 -m tidepool list` — expect one row per `sandy --start` session on every
   host, times in Mac local time, `!` on sessions he has attached elsewhere, no stderr
   lines, exit 0 (`echo $?`).
2. `python3 -m tidepool list --json | python3 -m json.tool | head -40` — every host
   `"status": "ok"`, `"warnings": []`.
3. For each Mac **remote** host: if its entry says `"docker_reachable": false` while
   sessions are running there, Docker is not on the non-interactive SSH PATH. Report it
   to the build loop's operator queue (a sandy question, D2); do not patch PATH.
4. Unplug one host (or add `[host nowhere-x]`): expect `tidepool: nowhere-x:
   unreachable: ssh could not reach the host (exit 255): ssh: Could not resolve
   hostname ...`, the other hosts' rows still listed, exit 1, and the command
   finishing within the timeout.
5. If any host reports `not-json`, the `starting:` text shows what the shell printed;
   quiet that host's `~/.bashrc`/`~/.zshenv` for non-interactive shells.

## 8. Deviations

- **`docs/DESIGN.md` edited by the planner** (not section 2): the §3 gather bullet
  mentions the local host; §3.1's `error` row lists the new kinds (`timeout`,
  `unreachable`, `sandy-not-found`, `sandy-failed`, `killed`, `ssh-not-found`,
  `launch-failed`), which is additive (no `schema_version` change); new §3.2 documents
  the config file, which step 05 extends. D27 and the settled open question 2 were
  written by the orchestrator from the operator's answer.
- **Per-host `sandy` path** in the config: the brief says only "works when
  `~/.local/bin` is not on PATH"; sandy's installer honours `INSTALL_DIR`, so a fixed
  path would not be enough. Default unchanged.
- **Host problems go to stderr** in human `list` output, and the table to stdout; the
  brief does not say where. Exit statuses 2 and 130 are additions to the brief's 0/1
  distinction.
- **The renderer refuses a document `schema_version` other than 1**, answering step
  02's deferred "reader refuses unknown version" for the first renderer.

## 9. Out of scope

- `tidepool attach`, `-t`, the retry loop, attaching to the local host (step 04; it
  reuses `hosts.sandy_argv` and `Config.host`).
- Groups and display names, `list` grouped output, slug display (step 05).
- `tidepool iterm`, profiles, GUIDs (step 06); refresh (step 07); installer and
  `tidepool --version` (step 08); `docs/MAC-CHECKS.md` (step 09, which gathers section
  7's checks).
- `sandy --print-version` probing, live status (D22), SSH options beyond those in 4.1
  (keepalives, `ConnectTimeout`), a `--timeout` command-line option.
- Registering tidepool as a known consumer of sandy (an outward action; operator).
