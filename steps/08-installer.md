# Step 08: One-line installer

Planned 2026-12-08 against `build` at `a24e362` (branch `step-08-installer`).

No rule of `CLAUDE.md` or convention of `PLAN.md` is relaxed. Section 2 of `docs/DESIGN.md`
is not changed. No existing test is edited (new tests go in new files).

**For the operator: the one-liner works only after you promote `build` to `main`.** The
hosted URL (`https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh`) serves the
script from `main`, and the script downloads `main`. Today `main` holds 27 files and no
`tidepool/` package (checked 2026-12-08), so the one-liner would stop with "not a tidepool
source". Until then the installer can be tried from `build` with `TIDEPOOL_REF=build`, or
from a clone with `TIDEPOOL_LOCAL_INSTALL` (Mac checks I1, I2 below). The URL is the one
the brief proposes (a raw file in `rappdw/tidepool` on `main`), so no confirmation is needed.

**Step 07's open item, decided here: the installer does copy the iTerm2 script into
`Scripts/AutoLaunch`** (in scope). Step 07's plan left it to this step, README currently
tells the user to copy it by hand, and the brief's goal is "installs tidepool". It is
copied only when `~/Library/Application Support/iTerm2` already exists (iTerm2 has run),
since creating iTerm2's folder tree on a machine without iTerm2 would be writing where
nothing reads. The key binding stays manual (step 07, section 2 of its plan: iTerm2's key
bindings are not in a documented format).

The planner has **already written** the contract in `docs/DESIGN.md`: new §3.6 (installer
and `tidepool --version`) and one clause in §3.5 (the script is copied by the installer).
The implementer codes to them and changes them only to fix a disagreement with this plan,
explained in the step report.

## 1. Outcome

`install.sh` at the repository root installs tidepool for the current user:
`curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash`
downloads the `main` tarball from GitHub, checks for Python 3.9 or later, copies the
`tidepool` package to `~/.local/share/tidepool/lib/`, writes a `~/.local/bin/tidepool`
launcher that runs it with the interpreter found at install time, copies the iTerm2 script
to `Scripts/AutoLaunch/tidepool_tabs.py` when iTerm2 is present, and reports what it did and
what to do next. Running it again updates in place. It never touches `tidepool.conf`, shell
start-up files or anything else. `tidepool --version` exists and prints
`tidepool 0.1.0`. Tests run the real script with `/bin/bash` against a copy of the
repository, a temporary `HOME` and `TMPDIR`, a fake `curl` and fake `python3`s; nothing
reaches the network.

## 2. Findings

### Sandy's installer, user-facing behaviour (read 2026-12-08)

Fetched `README.md`, `docs/guide/configuration.md` and `docs/guide/troubleshooting.md` from
`rappdw/sandy` `main` with `curl` (sandy's code was not read or copied).

| What sandy documents | What tidepool does |
|---|---|
| `curl -fsSL https://raw.githubusercontent.com/rappdw/sandy/main/install.sh \| bash` | Same shape, own URL. |
| Installs the latest *release*; `SANDY_CHANNEL=dev` follows `main`, set on the pipe (`curl … \| SANDY_CHANNEL=dev bash`). | tidepool has no releases; it installs `main`. `TIDEPOOL_REF` picks another branch, tag or commit, set the same way. |
| "Or install locally from a clone: `LOCAL_INSTALL=./sandy ./install.sh`" | `TIDEPOOL_LOCAL_INSTALL=. bash install.sh` from a clone. |
| Installs to `~/.local/bin` (its doctor checks "`$HOME/.local/bin` on PATH"); `INSTALL_DIR` overrides (recorded in `docs/DESIGN.md` §3.2). | `~/.local/bin/tidepool`; `TIDEPOOL_INSTALL_DIR` overrides. Prefixed names so a variable exported for sandy's installer never redirects tidepool's. |
| Updates by `sandy --upgrade`; the doctor "never installs or modifies anything itself". | Update by re-running the one-liner (no `--upgrade` command: out of scope). Like the doctor, it prints the `PATH` line to add rather than editing start-up files. |
| `sandy --version` prints `sandy <full_version>`. | `tidepool --version` prints `tidepool <version>`. |

No sandy contract is involved (D2): the installer does not call sandy at all.

### GitHub (checked 2026-12-08 with `curl` from this machine)

- `rappdw/tidepool` is public (`"visibility": "public"` from the API), so the raw URL
  and tarball need no credentials.
- `https://github.com/rappdw/tidepool/archive/main.tar.gz` and `.../archive/build.tar.gz`
  return 200 (via a 302 to `codeload.github.com`; `curl -L` follows it); a missing ref
  returns 404 (so `curl -f` exits 22). The archive has one top-level folder named
  `tidepool-REF/` (`tidepool-main/`, `tidepool-build/`). Plan: extract, then take the
  single top-level directory, without depending on its name.
- `main` today has no `tidepool/` folder (see top).

### Python

- `python3 -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tidepool.cli import main; raise SystemExit(main())' LIB --help`
  works (tried with a copy of the package in a folder whose name has a space, and with
  `PYTHONPATH` pointing elsewhere). Run from a folder containing a different `tidepool/`
  package, the installed one is still used: `-I` leaves the current folder off
  `sys.path`. Checked on the sandbox's Python 3.13; for 3.9 this was planned from
  CPython's documented `-I` ("sys.path contains neither the script's directory nor the
  user's site-packages directory"), and test `test_cwd_checkout_does_not_shadow` proves it
  on CI's 3.9.
- `argparse`'s `version` action prints to **stdout** and exits 0 (checked in the local
  `argparse` source; it has done so since 3.4).
- Nothing in `tidepool/` reads `sys.argv[0]` (grepped), so `-c` as `argv[0]` is harmless;
  `argparse` uses `prog="tidepool"` explicitly.
- `iterm_files.default_tidepool_command` uses `shutil.which("tidepool")` made absolute, so
  once the launcher is on `PATH`, `tidepool iterm` writes profiles and `refresh_argv` that
  run the installed launcher. A layout written earlier from a checkout keeps the checkout
  command until `tidepool iterm` is run once more; the installer says so.

### Shells and tools on this machine

- `/bin/sh` here is `dash`; on macOS it is bash 3.2 in POSIX mode. The launcher is plain
  POSIX `sh`, so the Linux tests exercise it under dash and macOS CI under bash.
- Local `bash` is 5.2; macOS CI's `/bin/bash` is 3.2. Tests run the installer with
  **`/bin/bash`** explicitly, so the `macos-15` CI job is a real bash 3.2 run. Locally,
  bash-4-only syntax is caught by a static test (section 6).
- GNU `tar -z` runs `gzip` as a separate program (bsdtar on macOS does not), hence `gzip`
  is in the allowed tool list. `mktemp -d "${TMPDIR:-/tmp}/tidepool-install.XXXXXX"` (with
  an explicit template) behaves the same on GNU and BSD `mktemp`. Avoid `readlink -f`,
  `realpath`, `sed -i` and `stat` (they differ between GNU and BSD).

### Dead ends

- **`PYTHONPATH=LIB exec python3 -m tidepool`** in the launcher: leaks `PYTHONPATH` into every
  child (ssh, a local sandy and everything sandy starts) and lets a `tidepool/` in the
  current folder shadow the install. Use `-I` with the path as an argument.
- **Recording `sys.executable`** of the chosen interpreter: on a Mac it is a versioned
  path (`.../Python3.framework/Versions/3.9/...`, `/opt/homebrew/opt/python@3.13/...`)
  that disappears on the next Command Line Tools or Homebrew update. Record the path found
  on `PATH` (`/usr/bin/python3`, `/opt/homebrew/bin/python3`).
- **A Python launcher with a `#!PYTHON` line and the lib path inside a Python string**:
  needs Python-literal quoting from bash. The `sh` launcher needs only `sh` single-quote
  quoting.
- **`git clone`**: needs git (on a stock Mac only after the Command Line Tools). `curl`
  and `tar` are always there.
- **Bash arrays with `set -u`**: `"${a[@]}"` of an empty array is an error before bash
  4.4. Use no arrays.
- **`pgrep -f` waits**: nothing in this step waits on a background process; do not add one.

### Not checkable here

The real one-liner against GitHub, `/usr/bin/python3` on a stock Mac (and the Command Line
Tools shim's behaviour when they are missing), iTerm2 picking the script up from
`AutoLaunch`. Planned from the documentation above and step 07's findings; these are Mac
checks I1-I6 (section 7).

## 3. Files

| File | Change |
|---|---|
| `install.sh` | New, mode 755. The installer (§3.6, section 4 here). bash 3.2, top level: comments, functions, last line `main "$@"`. |
| `tidepool/__init__.py` | Add `__version__ = "0.1.0"` (keep the docstring). |
| `tidepool/cli.py` | `from tidepool import __version__`; in `build_parser`, `parser.add_argument("--version", action="version", version="tidepool " + __version__)`. Nothing else. |
| `tests/fakes/fake_curl.py` | New. Fake `curl` (section 6). |
| `tests/test_install.py` | New. The installer's tests. |
| `tests/test_version.py` | New. `tidepool --version`. |
| `README.md` | Status line; a new **Install** section (one-liner, `TIDEPOOL_*` settings, local install, update, what it writes, removing it, "works once on `main`" is *not* user-facing and stays out); "Use" stops saying no command is installed and shows `tidepool ...` (keeping one line on `python3 -m tidepool` from a checkout); the "Opening the tabs" paragraph says the installer puts the script in `AutoLaunch` (by-hand copy kept as the fallback for when iTerm2 was not installed yet). Step 09 rewrites the README later; change only these parts. |
| `docs/DESIGN.md` | Already changed by the planner (§3.5 one clause, §3.6 new). |
| `tests/fixtures/README.md` | No change (no new fixture files; tarballs are built at test time). |

Not changed: every existing test and golden, every other `tidepool/` module (including
`iterm_tabs.py`, which is copied, not edited), `.github/`, `.claude/`,
`docs/SANDY-CONTRACTS.md`.

## 4. Interfaces

### 4.1 `tidepool --version`

`tidepool --version` (and `python3 -m tidepool --version`) prints `tidepool 0.1.0\n` on
stdout, nothing on stderr, exit 0. `tidepool.__version__ == "0.1.0"`, matching
`^[0-9]+\.[0-9]+\.[0-9]+$`. Usage and `--help` output gain the option; existing tests only
check that they start with `usage: tidepool`.

### 4.2 `install.sh`

```
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh | TIDEPOOL_REF=build bash
TIDEPOOL_LOCAL_INSTALL=. bash install.sh            # from a clone
```

Settings (environment only; full table in `docs/DESIGN.md` §3.6):

| Variable | Default | Rule |
|---|---|---|
| `TIDEPOOL_INSTALL_DIR` | `$HOME/.local/bin` | Must start with `/`. Created (`mkdir -p`) if missing. |
| `TIDEPOOL_PYTHON` | `python3` | Resolved with `command -v`; a relative result is made absolute (`$(cd dir && pwd)/name`). |
| `TIDEPOOL_REF` | `main` | Refused (`case` patterns, not `[[ =~ ]]`) if empty when set, starting `-` or `/`, containing `..`, or containing a character outside `A-Za-z0-9._/-`. |
| `TIDEPOOL_LOCAL_INSTALL` | unset | A directory; made absolute with `cd ... && pwd`. Set and non-empty together with a set `TIDEPOOL_REF` is an error. |

Treat an empty variable as unset (`${VAR:-default}`), as for `SANDY_HOME`.

Constants inside `main` (top level holds no assignments): repository URL base
`https://github.com/rappdw/tidepool`, tarball URL `$BASE/archive/$REF.tar.gz`, share
folder `$HOME/.local/share/tidepool`, lib folder `$SHARE/lib`, iTerm2 folder
`$HOME/Library/Application Support/iTerm2`, AutoLaunch target
`$ITERM/Scripts/AutoLaunch/tidepool_tabs.py`, old step 06 copy
`$ITERM/Scripts/tidepool_tabs.py`, config path `${SANDY_HOME:-$HOME/.sandy}/tidepool.conf`.

**Exact `curl` call** (tests assert this argv): `curl -fsSL -o FILE URL`, where `FILE` is
inside the temporary folder. Nothing else calls `curl`; local installs never call it.

**Launcher** (`$TIDEPOOL_INSTALL_DIR/tidepool`, mode 755), exactly three lines, where `Q(x)`
is `x` in `sh` single quotes with each `'` written `'\''`:

```sh
#!/bin/sh
# tidepool launcher, written by tidepool's install.sh; replaced on update.
exec Q(PYTHON) -I -c 'import sys; sys.path.insert(0, sys.argv.pop(1)); from tidepool.cli import main; raise SystemExit(main())' Q(LIB) "$@"
```

The second line is the ownership marker: the installer treats an existing
`$TIDEPOOL_INSTALL_DIR/tidepool` as its own only when it is a regular file, not a symbolic
link, whose second line is exactly that text (`sed -n 2p`). `Q` is implemented with
`sed "s/'/'\\\\''/g"` (or equivalent with `printf`), not `printf %q` (bash-only output that
`dash` cannot read). Any path the installer writes into the launcher, and `HOME`, must not
contain a newline (refused, see messages).

**Package**: `$HOME/.local/share/tidepool/lib/tidepool/` is a copy of the source's
`tidepool/` folder (recursive, then every `__pycache__` folder and `*.pyc` removed), files
mode 644, folders 755.

### 4.3 Messages and exit status

Progress and notes go to **stdout**; warnings and errors to **stderr**. Every line starts
`tidepool: `. `PY`, `BIN`, `DIR` and so on stand for the full paths (not `~`). Tests assert
the lines marked (T) exactly.

stdout, in this order:

1. `tidepool: installing from https://github.com/rappdw/tidepool/archive/REF.tar.gz` or
   `tidepool: installing from DIR` (local; `DIR` absolute)
2. `tidepool: using Python X.Y.Z at PY` (T)
3. `tidepool: installed tidepool VERSION at BIN` or `tidepool: updated tidepool VERSION at BIN`
   (T), `VERSION` being what the installed launcher's `--version` printed after `tidepool `.
4. one of (T):
   - `tidepool: installed the iTerm2 script at P; start it from Scripts > AutoLaunch in iTerm2, or restart iTerm2`
   - `tidepool: updated the iTerm2 script at P; restart it (Scripts > AutoLaunch in iTerm2, or restart iTerm2)`
   - `tidepool: the iTerm2 script at P is up to date`
   - `tidepool: iTerm2 not found (no ITERM); the iTerm2 script was not installed. Start iTerm2 once, then run the installer again`
5. when `TIDEPOOL_INSTALL_DIR` is not one of the `:`-separated entries of `PATH` (T):
   `tidepool: note: DIR is not on your PATH; add this line to your shell's start-up file (~/.zshrc for zsh): export PATH="DIR:$PATH"`
   (the `$PATH` is literal text).
6. `tidepool: config: CONF exists; left as it is` or
   `tidepool: next: put your hosts in CONF (see the README)` (T)
7. `tidepool: next: run tidepool iterm once, so the iTerm2 profiles and the refresh key use this command`

stderr warnings (exit status unaffected):

- `tidepool: warning: an older copy of the iTerm2 script is at OLD; remove it (two copies clash over tidepool_refresh())` (T)
- `tidepool: warning: another tidepool comes first on your PATH: OTHER` when `command -v tidepool` (after installing) is a different path than `BIN` (T)

stderr errors (T for all), then exit:

| Condition | Message | Exit |
|---|---|---|
| any argument | `tidepool: error: install.sh takes no arguments; its settings are environment variables (see the README)` | 2 |
| `HOME` unset, empty or not starting `/` | `tidepool: error: HOME is not an absolute path` | 1 |
| `HOME`, `TIDEPOOL_INSTALL_DIR`, the interpreter path or the local folder contains a newline | `tidepool: error: NAME contains a newline` (`NAME` = `HOME`, `TIDEPOOL_INSTALL_DIR`, `TIDEPOOL_PYTHON`, `TIDEPOOL_LOCAL_INSTALL`) | 1 |
| `TIDEPOOL_INSTALL_DIR` not absolute | `tidepool: error: TIDEPOOL_INSTALL_DIR must be an absolute path` | 1 |
| bad `TIDEPOOL_REF` | `tidepool: error: TIDEPOOL_REF must be a branch, tag or commit name` | 1 |
| both local and ref | `tidepool: error: set TIDEPOOL_LOCAL_INSTALL or TIDEPOOL_REF, not both` | 1 |
| interpreter not found | `tidepool: error: python3 not found; tidepool needs Python 3.9 or later. On a Mac, install the Command Line Tools: xcode-select --install` (with `TIDEPOOL_PYTHON` set: its value instead of `python3`) | 1 |
| interpreter exits non-zero | `tidepool: error: PY did not run (exit N); on a Mac, install the Command Line Tools: xcode-select --install`, followed by the interpreter's stderr, unchanged | 1 |
| no version, or not `D+.D+[.D+]` | `tidepool: error: PY did not report its version` | 1 |
| older than 3.9 | `tidepool: error: tidepool needs Python 3.9 or later; PY is X.Y.Z. Install a newer python3, or set TIDEPOOL_PYTHON to one` | 1 |
| `BIN` exists, not ours | `tidepool: error: BIN exists and was not written by this installer; move it away, or set TIDEPOOL_INSTALL_DIR` | 1 |
| local folder missing | `tidepool: error: TIDEPOOL_LOCAL_INSTALL: DIR is not a folder` | 1 |
| `curl` fails | `tidepool: error: could not download URL (curl exit N)` (curl's own stderr passes through before it) | 1 |
| `curl` not found | `tidepool: error: curl not found` | 1 |
| unpacking fails, or not exactly one top-level folder | `tidepool: error: could not unpack URL` | 1 |
| source lacks `tidepool/cli.py`, `tidepool/__init__.py` or `tidepool/iterm_tabs.py` | `tidepool: error: SRC is not a tidepool source (no tidepool/FILE)` (`SRC` = the local folder, or the URL) | 1 |
| staged package's `--version` fails | `tidepool: error: the new tidepool did not run with PY; nothing was changed`, followed by its output | 1 |
| a later file operation fails | `tidepool: error: could not write PATH` | 1 |
| Ctrl-C / SIGTERM | temporary folder removed; exit 130 | 130 |

The interpreter's version is obtained with
`"$PY" -c 'import sys; print("%d.%d.%d" % tuple(sys.version_info[:3]))'` (valid in Python 2
too) and compared in bash (major > 3, or major 3 and minor >= 9). Its stdin is `/dev/null`.

## 5. Behaviour and edge cases

- **Order is the contract** (§3.6): all checks (arguments, `HOME`, settings, interpreter,
  `BIN` ownership) before any download; download/unpack/validate/stage/smoke in the
  temporary folder; only then the first write under `HOME`. So every failure in the
  table above, except "could not write", leaves `HOME` exactly as it was and calls no
  `curl` when it is a pre-download check.
- **Safe to pipe.** Top level: comments, function definitions, and the last line
  `main "$@"`. No top-level `set`, assignment or command. `set -u` (if used) and traps are
  set inside `main`. Do not use `$0` or `BASH_SOURCE` (they are `bash` when piped). Child
  commands that do not need input get `</dev/null`, so nothing can read the rest of a
  piped script.
- **Temporary folder**: `mktemp -d "${TMPDIR:-/tmp}/tidepool-install.XXXXXX"`; removed by a
  trap on `EXIT`, `INT` and `TERM` (the last two then exit 130). After any run, success or
  failure, `TMPDIR` holds nothing new.
- **Staging and smoke test**: copy `SRC/tidepool` to `TMP/stage/lib/tidepool`, strip
  bytecode, chmod, then run `"$PY" -I -B -c '<same one-liner as the launcher>' TMP/stage/lib --version`
  with stdin `/dev/null`; it must exit 0 and print `tidepool X.Y.Z`. `-B` keeps bytecode
  out of the stage.
- **Swap**: `mkdir -p SHARE`; remove any leftover `SHARE/.lib-new.*` and `SHARE/.lib-old.*`
  from an interrupted run; `cp -R` the stage to `SHARE/.lib-new.$$`; if `SHARE/lib`
  exists, `mv` it to `SHARE/.lib-old.$$`; `mv` the new one to `SHARE/lib`; `rm -rf` the
  old one. A module removed from the source is gone afterwards.
- **Launcher**: written to `DIR/.tidepool.$$.tmp`, `chmod 755`, `mv -f` onto `BIN`.
  "installed" vs "updated" is decided by whether `BIN` was our launcher before this run.
- **iTerm2 script**: only if the folder `$HOME/Library/Application Support/iTerm2` exists.
  `mkdir -p` the `Scripts/AutoLaunch` folder; if the target exists and `cmp -s` says it is
  identical, report up to date and write nothing; otherwise write to
  `AutoLaunch/.tidepool_tabs.py.$$.tmp` (hidden, not ending in `.py`, so iTerm2 never sees a
  half-written script), `chmod 644`, `mv -f`. When iTerm2's folder is missing, create
  nothing under `~/Library`. The old `Scripts/tidepool_tabs.py` is only warned about
  (stderr), and only when it exists; it is never changed or removed.
- **Final check**: run `BIN --version` (stdin `/dev/null`); its output gives `VERSION` in
  stdout line 3. If it fails: `tidepool: error: the installed BIN did not run`, exit 1
  (should not happen after a passing smoke test; no test needed beyond the smoke test's).
- **Config**: only tested for existence (`[ -e ]`) to choose the message. Never created,
  opened for writing, touched or removed; `$SANDY_HOME` (or `~/.sandy`) is never created.
- **`PATH` note**: compare `:$PATH:` against `:DIR:` with `case`; no trailing-slash
  normalisation beyond that (documented behaviour is enough).
- **Quoting**: `HOME` with spaces and `'` must work end to end (launcher, package, script
  copy). Quote every expansion.
- **bash 3.2**: no arrays, `declare -A`, `local -n`, `mapfile`/`readarray`, `${x,,}`,
  `${x^^}`, `${x@Q}`, `|&`, `&>>`, `;&`, `;;&`, `coproc`, `[[ -v`, `globstar`,
  `wait -n`, `$EPOCHSECONDS`; avoid `[[ =~ ]]` (quoting rules changed in 3.2). Use `case`.
- **Tools**: only `/bin/bash` builtins plus `chmod cmp cp curl find gzip mkdir mktemp mv rm
  sed tar` and the interpreter. If the implementer truly needs another, it must be in the
  macOS base system (`/bin` or `/usr/bin` on a Mac without the Command Line Tools), and it
  is added to §3.6's list and to `ALLOWED_TOOLS` in the test in the same change, with the
  reason in the step report.
- **D2 / D20**: the installer never runs sandy and touches no file under `SANDY_HOME`.
- **Not on Darwin**: no special case. It installs on Linux too (how the tests run); the
  iTerm2 part simply finds no iTerm2 folder there.

## 6. Tests

All tests run the real `install.sh` with `/bin/bash` (fall back to `shutil.which("bash")`
only if `/bin/bash` does not exist), via `subprocess.run(..., stdin=DEVNULL or the script,
timeout=60)`, in an **environment built from scratch** (never `os.environ` copied, so a
real `TIDEPOOL_*`, `HOME` or `SANDY_HOME` cannot leak): `HOME`, `TMPDIR`, `PATH`, and
`LANG`/`LC_ALL` if set, plus the case's settings. Everything lives in one
`tempfile.TemporaryDirectory` per test: `home/`, `tmp/` (TMPDIR), `cwd/` (working folder),
`src/`, `bin/` (fakes). Nothing under the real `~/Library`, `~/.sandy`, `~/.local` or any
iTerm2 folder is read or written. No network: `curl` is always the fake.

**Source copy** (`make_source(dest)` helper in `tests/test_install.py`): copies
`install.sh` and `tidepool/*.py` (no `__pycache__`) from the repository into `dest`; a
case may then edit the copy (never the repository).

**Fakes** (all under `bin/` of the test's temporary folder, first on `PATH`):

- `tests/fakes/fake_curl.py`, run through a `#!/bin/sh` wrapper named `curl` (same pattern
  as `tests/fakes/__init__.py`'s `_wrapper`): appends its argv as one JSON line to
  `$FAKE_CURL_LOG`; if `$FAKE_CURL_EXIT` is set and non-zero, writes
  `curl: (22) The requested URL returned error: 404` to stderr and exits with it;
  otherwise copies `$FAKE_CURL_BODY` to the path after `-o` (exit 2 if there is no `-o`).
  Standard library, 3.9 syntax.
- The tarball is built per test with `tarfile` (`w:gz`) from a source copy, every member
  under `tidepool-main/`.
- `python3` wrappers written by the test: *good* = `#!/bin/sh` + `exec SYS_EXECUTABLE "$@"`
  (the real test interpreter, ≥ 3.9); *old* = prints `3.8.18`, exit 0; *broken* = prints
  `xcrun: error: invalid active developer path` to stderr, exit 1; *silent* = prints
  nothing, exit 0.
- Most cases set `TIDEPOOL_PYTHON` to `sys.executable` and `TIDEPOOL_LOCAL_INSTALL` to the
  source copy; the cases named below use the download path or `PATH` lookup.

Helper: `tree(path)` returns the set of relative file and symlink paths under a folder,
and `snapshot(path)` maps each to `(bytes, mode, mtime_ns)`.

| Criterion | Tests (`tests/test_install.py` unless named) | Fake or real |
|---|---|---|
| **B1** Against a local copy and a temporary `HOME`, it puts a working `tidepool` in the documented location; `tidepool --version` runs. | `InstallTest.test_local_install_creates_command`: exit 0; `home/.local/bin/tidepool` is mode 755 with exactly the three lines of 4.2 (paths substituted); `home/.local/share/tidepool/lib/tidepool/` holds every `*.py` of the source, byte-identical, and no `__pycache__` written by the installer (bytecode from the final `--version` run is allowed: assert `.py` set equality only); running `home/.local/bin/tidepool --version` gives stdout `tidepool 0.1.0\n`, exit 0. `test_installed_command_lists_hosts`: with `FakeHosts` (fake ssh) and `add_remote("host-a", stdout_file="tests/fixtures/print-state/light-two-sessions.json")`, the installed `tidepool list --json --config CFG` exits 0 and its JSON equals `python -m tidepool list --json` from the checkout with the same env, apart from `generated_at`. `test_download_install_from_main`: no `TIDEPOOL_LOCAL_INSTALL`; fake `curl` serves the tarball; the script is fed on **stdin** (`bash < install.sh` equivalent: `input=` the bytes), as `curl \| bash` does; the curl log is exactly one call `["-fsSL", "-o", <file under tmp/>, "https://github.com/rappdw/tidepool/archive/main.tar.gz"]`; result as for the local install. `test_ref_selects_archive`: `TIDEPOOL_REF=build` gives URL `.../archive/build.tar.gz`. `tests/test_version.py`: `test_version_option` (`python -m tidepool --version` → `tidepool 0.1.0\n`, empty stderr, exit 0), `test_version_matches_package` (`__version__` matches the pattern and the output). | Real installer, real `tar`/`gzip`/`sh`; fake curl and fake ssh; real Python. |
| **B2** Running twice updates in place without error. | `UpdateTest.test_second_run_updates`: run twice with the same source: both exit 0; second stdout has `updated tidepool 0.1.0 at BIN` and (iTerm2 folder present) `... is up to date`; the trees under `home/` minus `__pycache__` are equal after run 1 and run 2, launcher bytes equal. `test_update_replaces_package`: run 1 with a source that has an extra `tidepool/_probe.py`; run 2 with a source without it and `__version__ = "9.9.9"`: `_probe.py` is gone, `tidepool --version` prints `tidepool 9.9.9`, and the AutoLaunch copy, when the script changed, is rewritten with the `updated the iTerm2 script` line. `test_leftovers_are_cleared`: a pre-made `share/tidepool/.lib-new.123/` and `.lib-old.456/` are gone after a run. | Real installer. |
| **B3** It never writes outside the documented locations. | `PlacesTest.test_writes_only_documented_paths`: `home/` starts with `Library/Application Support/iTerm2/` and an unrelated `home/keep.txt`; after a run, every new path in `tree(home)` is under `.local/bin/tidepool`, `.local/share/tidepool/`, or `Library/Application Support/iTerm2/Scripts/AutoLaunch/tidepool_tabs.py` (the AutoLaunch folder itself allowed); `keep.txt` and the source copy are unchanged (`snapshot`); `tmp/` and `cwd/` are empty. `test_no_iterm_no_library`: without the iTerm2 folder, `home/Library` does not exist afterwards and stdout has the `iTerm2 not found` line. `test_custom_install_dir`: `TIDEPOOL_INSTALL_DIR=<tmp>/elsewhere/bin` gets the launcher; `home/.local/bin` does not exist. `test_failure_cleans_tmp`: a failing download leaves `tmp/` empty. | Real installer; fake curl. |
| **B4** It does not create or overwrite `tidepool.conf` unless asked (it is never asked: no option). | `ConfigTest.test_no_config_not_created`: neither `home/.sandy` exists afterwards, stdout has `next: put your hosts in HOME/.sandy/tidepool.conf`. `test_existing_config_untouched`: a pre-made `home/.sandy/tidepool.conf` keeps bytes, mode and mtime; stdout has `config: ... exists; left as it is`. `test_sandy_home_respected`: `SANDY_HOME=<tmp>/sh` with a config there: message names it; `home/.sandy` not created; that file unchanged. `test_empty_sandy_home_is_unset`: `SANDY_HOME=""` → message names `home/.sandy/tidepool.conf`. | Real installer. |
| **B5** With a `python3` older than 3.9 (faked) it stops with a clear message. | `PythonTest.test_old_python_refused`: *old* `python3` first on `PATH`, no `TIDEPOOL_PYTHON`: exit 1, stderr exactly the "older than 3.9" line with `PY` = the fake's path and `3.8.18`; `tree(home)` empty (no new path), fake curl log empty (download mode). `test_old_python_via_setting`: same with `TIDEPOOL_PYTHON=<old fake>`. `test_python_not_found`: `TIDEPOOL_PYTHON=<tmp>/nope/python3` → the not-found line naming it, exit 1. `test_python_that_fails`: *broken* → `did not run (exit 1)` line followed by the xcrun text; exit 1; nothing written. `test_python_without_version`: *silent* → `did not report its version`. `test_python_found_on_path_is_recorded`: *good* wrapper first on `PATH`, no setting: launcher line 3 runs that wrapper's path (not `sys.executable`), and the command works. | Fake interpreters (the check); real Python for the positive case. |
| **B6** It needs nothing that is not on a stock Mac. | `ToolsTest.test_runs_with_only_allowed_tools`: `PATH` is only `bin/` holding fake `curl`, a *good* `python3`, and symlinks to `ALLOWED_TOOLS = ["chmod", "cmp", "cp", "find", "gzip", "mkdir", "mktemp", "mv", "rm", "sed", "tar"]` resolved with `shutil.which` on the real `PATH`; a download-mode install (stdin) exits 0 and the command works. (Fails if the script calls any other program.) `StaticTest.test_no_bash4_syntax`: `install.sh` contains none of the regexes `declare -A`, `local -[An]`, `declare -n`, `\bmapfile\b`, `\breadarray\b`, `\$\{[A-Za-z_][A-Za-z0-9_]*(,,?|\^\^?)\}`, `@Q\}`, `\|&`, `&>>`, `;;&`, `;&`, `\bcoproc\b`, `\[\[ -v`, `globstar`, `wait -n`, `EPOCH`, `=~`, `\[@\]`, `\[\*\]`, `=\(` (no arrays), each reported by line. `test_bash_parses`: `/bin/bash -n install.sh` exits 0. The real proof of bash 3.2 is the `macos-15` CI job, where `/bin/bash` is 3.2 and every test above runs under it. | Real tools; real bash (3.2 on macOS CI). |
| **B7** It is safe to pipe from `curl`: the whole body is read before anything runs. | `PipeTest.test_last_line_calls_main`: the last non-empty line is exactly `main "$@"`, and `install.sh` parsed by line has no top-level line other than comments, blank lines, function headers/bodies and that line (check: every non-blank, non-comment line at column 0 is `NAME() {`, `}` or the last line). `test_truncated_script_runs_nothing`: for every line boundary before the last line, and every 7th byte offset before the last line's start, feed that prefix on stdin to `/bin/bash` (download-mode env, fake curl); afterwards `tree(home)` is empty, `tmp/` empty, fake curl log empty (exit status not asserted). `test_piped_install_works` is B1's `test_download_install_from_main`. | Real bash; fake curl. |
| **P1** (added) Refuses to overwrite a `tidepool` it did not write. | `SafetyTest.test_foreign_command_refused`: a pre-made `home/.local/bin/tidepool` (`#!/bin/sh\necho mine\n`) → exit 1, exact message, file unchanged, no `.local/share` created. `test_symlink_refused`: a symlink there → same. | Real installer. |
| **P2** (added) Settings are validated before anything happens. | `test_arguments_refused` (exit 2, message, nothing written); `test_bad_ref` for `""` is *not* tested (empty = unset) but `-x`, `../x`, `a b`, `/x` each exit 1 with the ref message; `test_local_and_ref_conflict`; `test_relative_install_dir`; `test_missing_local_folder`; `test_not_a_tidepool_source` (source copy without `tidepool/iterm_tabs.py` → message naming `tidepool/iterm_tabs.py`, nothing written); `test_download_failure` (`FAKE_CURL_EXIT=22` → curl's line then `could not download ...main.tar.gz (curl exit 22)`, exit 1, nothing under `home/`). | Real installer; fake curl. |
| **P3** (added) Paths with spaces and quotes work; the install is isolated from the current folder and `PYTHONPATH`. | `QuotingTest.test_home_with_space_and_quote`: `HOME=<tmp>/home dir's` → install works, `--version` runs, the AutoLaunch copy is in place. `test_cwd_checkout_does_not_shadow`: run the installed `tidepool --version` with cwd a folder holding `tidepool/__init__.py` that raises, and `PYTHONPATH` pointing at that folder: output `tidepool 0.1.0`. `test_failed_smoke_keeps_old_install`: install once; then a source whose `tidepool/cli.py` raises at import: exit 1, `the new tidepool did not run ... nothing was changed`, the old package and launcher are byte-identical, `--version` still works. | Real installer, real Python 3.9 on CI. |
| **P4** (added) The iTerm2 script lands in `AutoLaunch`, byte-identical, and an old copy is warned about but kept. | `ItermTest.test_script_installed`: with the iTerm2 folder present, `AutoLaunch/tidepool_tabs.py` equals `tidepool/iterm_tabs.py` of the source, mode 644, stdout has the `installed the iTerm2 script` line; no `.tidepool_tabs.py.*.tmp` left. `test_old_copy_warned`: `Scripts/tidepool_tabs.py` pre-made → warning line on stderr, file unchanged, exit 0. | Real installer. iTerm2 itself is a Mac check. |
| **P5** (added) The `PATH` advice and the shadowing warning. | `PathTest.test_note_when_not_on_path` (note present with `DIR` = install dir); `test_no_note_when_on_path` (install dir in `PATH`: no note); `test_shadow_warning` (a different executable `tidepool` earlier on `PATH` → warning naming it). | Real installer. |

Timing: each run starts bash and Python a few times (well under a second); the truncation
test makes a few hundred cheap bash runs that stop at once. Keep the whole file under about
a minute locally; if it is slower, reduce the byte stride to every 13th byte, not the line
boundaries.

## 7. Verification

```sh
make check
python3 -m unittest -v tests.test_install tests.test_version
/bin/bash -n install.sh
python3 -m tidepool --version          # tidepool 0.1.0
git diff --stat build -- .github .claude docs/SANDY-CONTRACTS.md   # empty
git diff build -- 'tests/test_*.py' | grep '^-' | grep -v '^---'    # no existing test line removed or changed
```

And by hand in a scratch folder (never the real `HOME`):

```sh
T=$(mktemp -d); mkdir -p "$T/home/Library/Application Support/iTerm2" "$T/tmp"
env -i HOME="$T/home" TMPDIR="$T/tmp" PATH="/usr/bin:/bin" TIDEPOOL_LOCAL_INSTALL="$PWD" \
  TIDEPOOL_PYTHON="$(command -v python3)" /bin/bash install.sh
"$T/home/.local/bin/tidepool" --version
find "$T" | sort; rm -rf "$T"
```

The verifier also reads `install.sh` for: the top-level shape, no bash-4 syntax, every
expansion quoted, every check before the first write, and no write to `tidepool.conf`.

### 7.1 Mac checks (for step 09's `docs/MAC-CHECKS.md`)

Before the operator promotes `build` to `main`, I1 or I2; after, I3.

- **I1 From `build`.** `curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh | TIDEPOOL_REF=build bash`.
  Expect: `using Python 3.9.x at /usr/bin/python3` (or your Homebrew one), `installed
  tidepool 0.1.0 at /Users/<you>/.local/bin/tidepool`, the iTerm2 script line, the config
  line, no error. Then `tidepool --version` → `tidepool 0.1.0`.
- **I2 From a clone.** In a checkout of `build`: `TIDEPOOL_LOCAL_INSTALL=. bash install.sh`. Same output, first line `installing from /path/to/clone`.
- **I3 The one-liner** (after promotion): `curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash`. Same as I1, and run it a second time: `updated tidepool ...` and `the iTerm2 script ... is up to date`.
- **I4 Working command.** In a new terminal: `command -v tidepool` → `~/.local/bin/tidepool`; `tidepool list` lists your hosts as `python3 -m tidepool list` did; from inside your tidepool checkout `tidepool --version` still runs the installed copy.
- **I5 iTerm2 picks it up.** Restart iTerm2 (or Scripts > AutoLaunch > `tidepool_tabs.py`); Scripts > Manage > Console shows `tidepool: ready; ...`. Run `tidepool iterm` once in a terminal, then press your refresh key (step 07, K2): it works, and `~/Library/Application Support/tidepool/iterm-layout.json`'s `refresh_argv` starts with `/Users/<you>/.local/bin/tidepool`.
- **I6 Config untouched.** `ls -l ~/.sandy/tidepool.conf` before and after I3: same size and time.
- **I7 Stock Python.** If you have a Mac without Homebrew Python (or with `TIDEPOOL_PYTHON=/usr/bin/python3`): the install uses `/usr/bin/python3` and `tidepool list` works with it. Record its version.

## 8. Deviations

- **The installer installs the iTerm2 script** into `Scripts/AutoLaunch` (step 07's open
  item): decided in scope, only when iTerm2's folder exists. Documented in §3.5 and §3.6.
- **Setting names are `TIDEPOOL_`-prefixed** rather than sandy's `INSTALL_DIR` /
  `LOCAL_INSTALL`, so a variable meant for one installer cannot redirect the other.
- **No `--upgrade` command and no release channel**: tidepool has no releases; re-running
  the one-liner updates. `TIDEPOOL_REF` stands in for sandy's `SANDY_CHANNEL=dev`.
- **`tidepool --version` is added** (`tidepool/__init__.py`, `tidepool/cli.py`): the brief
  requires it to run, and it did not exist.
- **New `docs/DESIGN.md` §3.6**, and one clause in §3.5. Section 2 untouched.
- **No commit is recorded in `--version`** (sandy's dev builds record theirs): GitHub's
  archive does not carry it in a portable way, and asking the API adds a failure mode.
  Possible later.

## 9. Out of scope

- The README rewrite and `docs/MAC-CHECKS.md` (step 09); this step changes only the
  README parts about installing and the iTerm2 script's install, and lists I1-I7 above.
- Promoting `build` to `main` (operator only).
- An uninstall command, `tidepool --upgrade`, release tags, recording the commit.
- Writing iTerm2 key bindings (manual, step 07), editing shell start-up files, creating a
  sample `tidepool.conf`, removing the step 06 script copy.
- Anything on the hosts (tidepool installs nothing there).

## Orchestrator additions

- **macOS CI fix (operator-approved, second commit).** `test_not_a_tidepool_source`
  expected `self.src.resolve()` but §4.3 says the local folder is made absolute with
  `cd ... && pwd`, which keeps symlinks, so the installer prints the path as given. On
  macOS `TMPDIR` is under `/var`, a symlink to `/private/var`, so the two differed. The
  installer is unchanged; the test now expects `str(self.src)`, the path it passed in. No
  other `resolve()`/`realpath` of a temporary path exists in `tests/test_install.py` or
  `tests/test_version.py` (the only other uses resolve the repository root). `make check`
  passes normally and with `TMPDIR` pointing at a symlink to a real folder.
- **`cat` added to the tool list (verifier round 3).** `install.sh` passes the
  interpreter's stderr through with `cat` on the "did not run" error path, and `cat` was in
  neither §3.6's "Needs" list nor `ALLOWED_TOOLS`. Both now list it (it is in `/bin` on
  every Mac). New `ToolsTest.test_error_path_with_only_allowed_tools` runs the
  broken-`python3` path with only the allowed tools on `PATH` and asserts stderr exactly;
  it fails with `cat: command not found` when `cat` is left out of `ALLOWED_TOOLS`. A scan
  of `install.sh` found no other external command (the rest are builtins or listed tools).
