# Step 17: `tidepool upgrade`

Planned 2026-12-17 against `build` at `dee40c6` (branch `step-17-tidepool-upgrade`).

**Read this first.**

- **The step can be built as briefed. Section 2 of `docs/DESIGN.md` is not changed.**
  D34 (CONFIRMED 2026-12-17) is the brief's design. No sandy interface is involved:
  `upgrade` talks only to GitHub (as the installer already does) and to the local
  installation.
- **`install.sh` is not changed.** The running code finds its launcher by searching
  for it (section 5.1); nothing new is recorded at install time.
- **One existing test file is edited, as in steps 10 to 16:** `tests/test_docs.py`.
  The Mac-check count `61` becomes `63`, `REQUIRED` gains `"17.M1"` and `"17.M2"`, and
  the source comment gains `17.Mn: steps/17 section 6.4`. No other existing test, fake or
  fixture changes. `tests/fakes/fake_curl.py` is **not** edited; the step adds a new
  fake beside it.
- **No test may reach the network or run a real `curl`.** Every test that runs
  `upgrade` puts a fake `curl` first on `PATH` (or has no `curl` on `PATH` at all), and
  the fake answers only URLs it was given. An unknown URL fails like a 404.

## 1. Outcome

`tidepool upgrade [--ref REF] [--check]` exists.

- `tidepool upgrade` works out the running installation from its launcher (the
  `tidepool` script `install.sh` wrote, recognised by its marker line, whose library
  folder is the one this code runs from). It downloads
  `https://raw.githubusercontent.com/rappdw/tidepool/REF/install.sh` (REF defaults to
  `main`) with `curl` into a temporary folder. It then runs `/bin/bash FILE` with
  `TIDEPOOL_REF=REF`, and with `TIDEPOOL_PYTHON` and `TIDEPOOL_INSTALL_DIR` taken from
  that launcher, stdin from `/dev/null` and the installer's output passed through.
  `upgrade` exits with the installer's status. It says which ref it installs before
  running anything.
- `tidepool upgrade --check` asks GitHub which commit REF points to and reads
  `tidepool/__init__.py` at that commit, parsing `__version__` without running the
  file. It prints the installed and available versions, then `up to date`,
  `update available; ...` or `cannot tell ...`. It exits 0, 10 or 1 and writes nothing.
- A source tree (`python3 -m tidepool upgrade`), a launcher that cannot be found, no
  `curl`, an invalid `--ref` and a failed or empty download each exit non-zero with a
  clear message and never run an installer.
- README, DESIGN 3 and 3.6, and MAC-CHECKS (I8, I9) describe it.

## 2. Findings

### The code as it is (`dee40c6`)

- `tidepool/cli.py` builds subcommands with `argparse` (`list`, `iterm`, `attach`,
  `open`, `start`, `groups`) and dispatches them in `main`. Messages are
  `tidepool: SUB: ...` on stderr. Usage and configuration errors exit 2.
  `full_version()` (cli.py:76) gives `__version__` plus `+LABEL` from the installed
  `_build` file. That is `tidepool --version`'s text without the `tidepool ` prefix.
- `tidepool/__init__.py` is exactly `"""..."""\n\n__version__ = "0.10.0"\n`. The step
  does not change the version (releases are the operator's).
- `install.sh` (read in full):
  - `MARK='# tidepool launcher, written by tidepool'"'"'s install.sh; replaced on update.'`
    is the launcher's line 2.
  - Line 3 is `exec Q(PY) -I -c Q(PYCODE) Q(LIB) "$@"`, where `Q` is `shquote`:
    single quotes, each `'` written `'\''`. `PY` is the interpreter's absolute path as
    found on `PATH` at install time, not resolved. `LIB` is always
    `$HOME/.local/share/tidepool/lib`, whatever `TIDEPOOL_INSTALL_DIR` is.
  - `check_settings` validates `TIDEPOOL_REF`: empty means `main`. It refuses
    `-*`, `/*` and `*..*`, and any character outside
    `abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._/-`.
    `TIDEPOOL_LOCAL_INSTALL` together with `TIDEPOOL_REF` is refused ("not both"), so
    **`upgrade` must remove `TIDEPOOL_LOCAL_INSTALL` from the installer's
    environment.**
  - `check_target` accepts an existing target only if it is a regular file, not a
    symbolic link, whose line 2 is `MARK`. So the folder `upgrade` passes must hold the
    real launcher, not a link to it.
  - The installer already ends every run with
    `tidepool: next: run tidepool iterm once, so the iTerm2 profiles and the refresh key use this command`,
    and reports an updated iTerm2 script with a restart reminder. **So `upgrade` adds
    no reminder of its own** (the brief leaves this to the planner).
  - Its commit lookup is
    `curl -fsS --max-time 10 -H 'Accept: application/vnd.github.sha' https://api.github.com/repos/rappdw/tidepool/commits/vVERSION`,
    and it downloads with `curl -fsSL`.
  - For `TIDEPOOL_REF=vVERSION` (the release tag) it records nothing. Otherwise it
    records the archive's commit (7 hex) unless that is the commit of `vVERSION`. A
    failed lookup records the commit.
- **How the running code finds its launcher (checked).** The launcher runs
  `PY -I -c PYCODE LIB ARGS`. So in the Python process `sys.argv[0]` is `-c`, and
  `PYCODE` pops `LIB` from argv before `main` runs. **The launcher's own path reaches
  the process nowhere** (not in argv, not in the environment). What the process does
  know is its library folder: `dirname(dirname(abspath(tidepool/__file__)))`, which is
  `LIB` because `PYCODE` puts `LIB` first on `sys.path`. So `upgrade` searches the
  places a launcher can be (5.1) and accepts the first whose line 2 is `MARK` and whose
  line 3's `LIB` is this folder. I checked this with a real install into a scratch
  `HOME` whose name holds a space and a `'`. `shlex.split(line3)` gave exactly
  `['exec', PY, '-I', '-c', PYCODE, LIB, '$@']`, with the quote and space intact in
  `LIB`.
- `tests/test_install.py` already has module-level helpers `make_source`,
  `make_tarball`, `write_exec`, `tree` and `snapshot`, and a pattern for running the
  real installer with `TIDEPOOL_LOCAL_INSTALL`, `TIDEPOOL_PYTHON=sys.executable` and a
  fake `curl` first on `PATH`. `tests/fakes/fake_curl.py` serves one body for every
  `-o` download and one SHA for every other call. It cannot tell URLs apart, and the
  upgrade tests need per-URL answers, so a new fake is added.
- `tests/test_docs.py` parses every `sh` and `console` line of README and MAC-CHECKS
  that starts with `tidepool` through `build_parser()`. It **runs** every README
  `console` example against fake hosts and requires exit 0. **So the README must show
  `upgrade` only in `sh` blocks or inline code, never in a `console` block** (a run
  would need the network). Inline `tidepool upgrade --ref build` spans are checked
  against the parser's options, which the new subparser satisfies.

### GitHub (checked from this machine, 2026-12-17, with read-only `curl` requests)

- `https://raw.githubusercontent.com/rappdw/tidepool/main/tidepool/__init__.py`:
  200, `cache-control: max-age=300` (Fastly). **Raw files by branch name can be up to
  5 minutes stale.** By full commit SHA
  (`.../caa7a879dfd3ab48f5f7a281a6758d83246a0624/tidepool/__init__.py`) it is served
  the same way, and the content cannot be stale. So `--check` reads the version **at the
  commit** whenever it knows the commit.
- A ref that does not exist: raw gives 404 (`curl -f` exit 22). The commits API gives
  **422** (also exit 22).
- `GET /repos/rappdw/tidepool/commits/REF` with `Accept: application/vnd.github.sha`
  returns the bare 40-hex SHA for a branch (`main`, `build`), a tag (`v0.10.0`) and a
  short SHA (`caa7a87`). Its `cache-control` is `max-age=60`. Unauthenticated requests
  are limited to **60 an hour** (`x-ratelimit-limit: 60`). A limited request fails
  (403, exit 22), so it is treated as "could not look up", never as "no such tag".
- Branches today are `build` and `main`; tags `v0.9.0` and `v0.10.0`. Not
  checked: refs containing `/` (none exist). Both URLs take them as path segments, and
  GitHub documents that the commits API accepts a branch name.

### Python (checked on the local 3.13 source; the code has been the same since 3.5)

- `subprocess.run` catches every exception while waiting, **including
  `KeyboardInterrupt`, and calls `process.kill()`**. A Ctrl-C during an upgrade would
  SIGKILL the installer mid-swap. The installer traps INT and cleans up itself
  (`trap 'cleanup; exit 130' INT TERM`), and its swap is ordered so an interruption
  leaves a working installation. So `upgrade` runs it with `subprocess.Popen`, and on
  `KeyboardInterrupt` waits again for it to exit (5.3).
- While the installer runs it removes and replaces the library folder this Python
  process was loaded from. Everything `upgrade` needs after the installer returns must
  already be imported. **No function-level imports in `upgrade.py` or `_upgrade`.**

### Not checkable here

- A real upgrade on the Mac (iTerm2 script, Command Line Tools Python, the user's
  `PATH`): Mac checks I8 and I9 (6.4).
- Live GitHub behaviour beyond the requests above. Tests use the fake `curl`.

## 3. Files

| File | Change |
|---|---|
| `tidepool/upgrade.py` | **New.** Ref validation, URLs, finding the installation, the installer's environment, the download and run, and `--check` (version parsing, lookups, the verdict). Imports only the standard library and `tidepool.listing.printable`. |
| `tidepool/cli.py` | The `upgrade` subparser and `_upgrade(args)`, which calls `run_upgrade` or `run_check` with `full_version()`. Dispatch in `main`. |
| `tests/test_upgrade.py` | **New.** All tests of section 6. |
| `tests/fakes/fake_curl_map.py` | **New.** A URL-keyed fake `curl` (6.1). |
| `tests/fakes/fake_install.sh` | **New.** The test installer served by the fake `curl` (6.1). bash 3.2, builtins only. |
| `tests/test_docs.py` | Count `61` to `63`; `REQUIRED` gains `"17.M1", "17.M2"`; the source comment gains `17.Mn: steps/17 section 6.4`. Nothing else. |
| `README.md` | Install: the **Update** paragraph (section 8). |
| `docs/DESIGN.md` | Section 3 (subcommand list, code layout) and a new subsection at the end of 3.6, "`tidepool upgrade`" (section 8). Section 2 untouched. |
| `docs/MAC-CHECKS.md` | I8 and I9 after I7, result rows, the Order and Side effects paragraphs (6.4). |

## 4. Interfaces

### 4.1 Command line

```
tidepool upgrade [--ref REF] [--check]
```

- `--ref REF`: the branch, tag or commit of `rappdw/tidepool` to install, default
  `main` (`metavar="REF"`, help: `branch, tag or commit to install (default: main)`).
- `--check`: `store_true`, help: `say whether an upgrade would change anything; install
  nothing`.
- Subparser help: `update this installation of tidepool in place`.
- No `--config`: `upgrade` reads no configuration.

### 4.2 `tidepool/upgrade.py`

```python
RAW_BASE = "https://raw.githubusercontent.com/rappdw/tidepool"
API_BASE = "https://api.github.com/repos/rappdw/tidepool"
ONE_LINER = "curl -fsSL " + RAW_BASE + "/main/install.sh | bash"
LAUNCHER_MARK = "# tidepool launcher, written by tidepool's install.sh; replaced on update."
BASH = "/bin/bash"
DOWNLOAD_TIME = 60     # curl --max-time for install.sh
LOOKUP_TIME = 10       # curl --max-time for --check's requests (as the installer's lookup)
GRACE = 20             # seconds past curl's own limit before tidepool kills it
VERSION_FILE_MAX = 65536
UP_TO_DATE, UPDATE_AVAILABLE, CANNOT_TELL = "up to date", "update available", "cannot tell"
CHECK_EXIT = {UP_TO_DATE: 0, UPDATE_AVAILABLE: 10, CANNOT_TELL: 1}

class UpgradeError(Exception):
    def __init__(self, message: str, status: int) -> None: ...   # .message, .status

@dataclass(frozen=True)
class Installation:
    launcher: str      # absolute path of the launcher file used (a real file, not a link)
    install_dir: str   # dirname(launcher): TIDEPOOL_INSTALL_DIR
    python: str        # PY from the launcher's line 3: TIDEPOOL_PYTHON
    lib: str           # LIB from line 3

def ref_problem(ref: str) -> Optional[str]
    # None if valid; else the message text (4.4). Same rules as install.sh check_settings,
    # plus: the empty string is refused (install.sh maps empty to main; an explicit
    # empty --ref is a mistake).

def installer_url(ref: str) -> str        # RAW_BASE/REF/install.sh
def version_url(ref_or_sha: str) -> str   # RAW_BASE/X/tidepool/__init__.py
def commit_url(ref: str) -> str           # API_BASE/commits/REF

def running_lib() -> str
    # dirname(dirname(abspath(__file__))) of this module

def read_launcher(path: str) -> Optional[Tuple[str, str]]
    # (python, lib) when PATH is a regular file (lstat: not a link) whose first 64 KiB,
    # decoded as UTF-8 with surrogateescape, has line 2 == LAUNCHER_MARK and line 3 that
    # shlex.split()s to exactly 7 words: ["exec", PY, "-I", "-c", <any>, LIB, "$@"],
    # with PY and LIB absolute. Anything else (missing, unreadable, a folder, a parse
    # error) is None. Never raises for an OSError or ValueError.

def launcher_candidates(environ: Mapping[str, str]) -> List[str]
    # In order, without duplicates (compared by abspath):
    #   1. $TIDEPOOL_INSTALL_DIR/tidepool, when that variable is set and absolute;
    #   2. DIR/tidepool for each DIR of $PATH (os.pathsep), in order, skipping empty
    #      and relative entries;
    #   3. $HOME/.local/bin/tidepool, when HOME is set and absolute.

def find_installation(environ: Mapping[str, str], lib: str) -> Optional[Installation]
    # The first candidate that, after resolving a symbolic link (os.path.realpath; the
    # link's target is then the launcher), read_launcher()s to (py, l) with
    # realpath(l) == realpath(lib). Installation(launcher, dirname(launcher), py, l).

def installer_env(environ: Mapping[str, str], inst: Installation, ref: str) -> Dict[str, str]
    # dict(environ) without TIDEPOOL_LOCAL_INSTALL, with TIDEPOOL_REF=ref,
    # TIDEPOOL_PYTHON=inst.python, TIDEPOOL_INSTALL_DIR=inst.install_dir.

def download_argv(curl: str, url: str, dest: str) -> List[str]
    # [curl, "-fsSL", "--max-time", "60", "-o", dest, url]
def fetch_argv(curl: str, url: str) -> List[str]
    # [curl, "-fsSL", "--max-time", "10", url]
def commit_argv(curl: str, url: str) -> List[str]
    # [curl, "-fsS", "--max-time", "10", "-H", "Accept: application/vnd.github.sha", url]

def parse_version_file(data: bytes) -> Optional[str]
    # ast.parse(data.decode("utf-8")); the value of the last top-level
    # `__version__ = "<str>"` (a single Name target, a str Constant) if it fullmatches
    # [0-9]+\.[0-9]+\.[0-9]+; else None. A SyntaxError, a UnicodeDecodeError or more
    # than VERSION_FILE_MAX bytes gives None. Never executes anything.

def decide(installed: str, ref: str, available: Optional[str], commit: Optional[str],
           release_commit: Callable[[str], Optional[str]]) -> Tuple[str, str]
    # (status, reason); 5.4. Pure except for calling release_commit(tag), which is
    # called at most once, and only in rule 5.

def run_upgrade(ref: str, environ: Mapping[str, str], lib: str,
                out: TextIO, err: TextIO) -> int
def run_check(ref: str, installed: str, environ: Mapping[str, str], lib: str,
              out: TextIO, err: TextIO) -> int
```

`curl` is found with `shutil.which("curl", path=environ.get("PATH") or os.defpath)` and
run by that absolute path. `run_*` raise nothing: `UpgradeError` is caught inside and
becomes its message on `err` and its status.

### 4.3 `tidepool/cli.py`

```python
def _upgrade(args: argparse.Namespace) -> int:
    lib = running_lib()
    if args.check:
        return run_check(args.ref, full_version(), os.environ, lib, sys.stdout, sys.stderr)
    return run_upgrade(args.ref, os.environ, lib, sys.stdout, sys.stderr)
```

`main` gains `if args.command == "upgrade": return _upgrade(args)`. The existing
`KeyboardInterrupt` handler stays as it is.

### 4.4 Messages (exact; all on stderr unless marked stdout; `U` is a URL, `R` the ref)

| When | Text | Status |
|---|---|---|
| invalid ref | `tidepool: upgrade: --ref must be a branch, tag or commit name (letters, digits, '.', '_', '-' and '/', not starting with '-' or '/', without '..'), not 'R'` (R through `printable`) | 2 |
| not installed | `tidepool: upgrade: this tidepool is not an installed copy (no tidepool command written by install.sh runs the code in LIB); install it with: ONE_LINER` and a second line `tidepool: upgrade: if the tidepool command is in a folder that is not on PATH, set TIDEPOOL_INSTALL_DIR to that folder` | 1 |
| no curl | `tidepool: upgrade: curl was not found on PATH; it is needed to download the installer` (with `--check`: `... to look up the available version`) | 1 |
| start (stdout, before the download) | `tidepool: upgrade: installing R with U` (U = `installer_url(R)`) | — |
| curl failed | `tidepool: upgrade: could not download U (curl exit N)` and, when curl wrote to stderr, `: FIRST LINE` appended (printable, at most 200 characters) | 1 |
| curl killed or over time | `tidepool: upgrade: downloading U did not finish within 80 seconds` / `... curl was killed by signal N` | 1 |
| empty | `tidepool: upgrade: U was empty; nothing was installed` | 1 |
| not a script | `tidepool: upgrade: U is not the installer (it starts with: FIRST 40 BYTES, printable); nothing was installed` | 1 |
| temp folder | `tidepool: upgrade: cannot make a temporary folder: ERROR` | 1 |
| no bash | `tidepool: upgrade: cannot run /bin/bash: ERROR` | 1 |
| installer ran | nothing added; the installer's own output | the installer's status; `128+N` if it was killed by signal N |

`--check` output (stdout), three lines:

```
installed: tidepool I
available: tidepool V at R (commit C7)        # C7: first 7 hex of the commit
available: tidepool V at R (commit unknown)   # when the commit lookup failed
available: unknown at R (REASON)              # when the version could not be read
```

then one of:

```
up to date
update available; run: tidepool upgrade            # "--ref R" appended when R != "main"
cannot tell whether an upgrade would change anything: REASON
```

The REASON texts are fixed: `the version at R could not be downloaded (curl exit N)`,
`tidepool/__init__.py at R has no readable __version__`,
`the commit R points to could not be looked up`, and
`the commit of the release tag vV could not be looked up`.
Exit 0, 10 or 1 (`CHECK_EXIT`). Refusals (invalid ref 2, not installed 1, no curl 1)
print only their message and no `installed:` line.

## 5. Behaviour and edge cases

### 5.1 Finding the installation

- Search order: `$TIDEPOOL_INSTALL_DIR`, then `PATH`, then the default. `PATH` comes
  before the default so that a user with two launchers gets the one their shell runs.
  The environment variable comes first so that a launcher in a folder off `PATH` can
  be named. A candidate is accepted only if its `LIB` is this code's folder, so a
  launcher for another installation (another `HOME`'s, or a stale one) is skipped, not
  refused.
- Compare `LIB` with `os.path.realpath` on both sides (macOS temporary folders are
  under `/var`, a link to `/private/var`).
- A candidate that is a symbolic link is resolved, and the target's folder becomes
  `TIDEPOOL_INSTALL_DIR`, because the installer refuses a link as its target. A
  candidate folder that is itself reached through a linked folder is used as spelled
  (the installer writes through it to the same file).
- `PY` comes from the launcher, **never `sys.executable`** (DESIGN 3.6: the launcher
  keeps the path as found, so a Command Line Tools update does not break it).
- From a clone (`python3 -m tidepool upgrade`), the running folder is the clone's
  root, which no launcher names, so `upgrade` refuses. That holds even when an
  installed launcher exists. Refused before `curl` is looked up: no `curl` runs.
- `--check` refuses the same way. An "installed version" means nothing for a source
  tree (a clone has `git`).
- Two launchers in different folders both name the one `LIB` the installer always
  uses. Only the chosen one is rewritten, and the other keeps its old `PY`. This is a
  limit, not handled.

### 5.2 Ref validation

Identical to `install.sh` (so `upgrade` never downloads something the installer would
then refuse), plus the empty string. The check runs first, before finding the
installation and before any `curl`. `argparse` itself rejects `--ref -x` (exit 2,
usage message); `--ref=-x` reaches `ref_problem`. REF appears only inside the URL
argument of `curl`'s argv and in the installer's environment, never in a shell string.

### 5.3 The upgrade

1. `ref_problem` → 2. 2. `find_installation` → 1. 3. `curl` on PATH → 1.
2. Print the start line to `out` and **flush** (so it comes before the installer's
   output, which is written directly to the same file descriptors).
3. `tempfile.mkdtemp(prefix="tidepool-upgrade.")` (honours `TMPDIR`). Everything after
   this is in `try/finally: shutil.rmtree(tmp, ignore_errors=True)`.
4. `subprocess.run(download_argv(curl, U, tmp/install.sh), stdin=DEVNULL,
   stdout=DEVNULL, stderr=PIPE, timeout=DOWNLOAD_TIME + GRACE)`. Non-zero, negative,
   timeout, or the file missing → error. Size 0 → "empty". Not starting with `b"#!"`
   → "not the installer". This catches an HTML page from a captive portal. It is an
   addition to the brief, recorded under Deviations.
5. `subprocess.Popen([BASH, tmp/install.sh], env=installer_env(...), stdin=DEVNULL)`,
   stdout and stderr inherited. `OSError` → "cannot run". Then
   `while True: try: rc = proc.wait(); break; except KeyboardInterrupt: continue`
   (the installer gets the same SIGINT from the terminal and exits 130 after its own
   clean-up). Never `kill()`.
6. Return `rc` if `rc >= 0`, else `128 - rc`.

The installer's argv is exactly `[BASH, FILE]`: no arguments (it refuses any with
exit 2). The rest of the environment passes through unchanged, so `HOME`, `PATH`,
`TMPDIR` and `SANDY_HOME` reach it as they would from the one-liner.

`upgrade` writes nothing itself apart from the temporary folder, which is always
removed. Every installer check runs before the installer replaces anything, so a
failure at any step before 5 leaves the installation exactly as it was.

The installer downloads the archive from `github.com/.../archive/REF.tar.gz`. The
`install.sh` itself comes from raw, which may be up to 5 minutes old for a branch. That
matters only if `install.sh` itself changed in the last few minutes. This is a known
limit for DESIGN 3.6.

### 5.4 `--check`: lookups and the verdict

Lookups, in this order, each one `subprocess.run(..., stdin=DEVNULL, capture_output,
timeout=LOOKUP_TIME + GRACE)`. Any failure (non-zero, timeout, `OSError`) is "unknown"
for that value, never an error exit:

- **A.** `C` = commit of REF: `commit_argv(curl, commit_url(REF))`, stdout stripped of
  surrounding white space, accepted only if it fullmatches `[0-9a-f]{40}`.
- **B.** `V` = available version: `fetch_argv(curl, version_url(C if C else REF))`,
  then `parse_version_file`. A failed download gives the "could not be downloaded"
  REASON. Unparsable content gives "no readable __version__".
- **C.** Only when `decide` asks for it: the commit of `vV`, as in A.

`installed` is `full_version()`: `VI` or `VI+LABEL`, where LABEL is 7 to 40 hex digits,
optionally followed by `.dirty`. `decide(installed, R, V, C, release_commit)`:

1. `V` unknown → `cannot tell` (the B reason).
2. `V != VI` → `update available` (a newer or an older version: either way installing
   changes what runs).
3. LABEL ends in `.dirty` → `update available` (a local install with changes; a
   download is never dirty).
4. LABEL present: `C` unknown → `cannot tell` (the A reason). `C.startswith(LABEL)` →
   `up to date`. Otherwise → `update available`.
5. No LABEL (the installed code is the release `vVI`):
   - `R == "v" + V` → `up to date`, with no lookup C. This is the installer's own
     shortcut.
   - Otherwise, `C` unknown → `cannot tell` (the A reason).
   - Otherwise call `release_commit("v" + V)`. Equal to `C` → `up to date`. Another
     SHA → `update available`. Unknown → `cannot tell` (the C reason).

`--check` never passes `-o`, never makes a temporary file and never runs `bash`. It
writes nothing.

## 6. Tests

All in `tests/test_upgrade.py`. Nothing touches the network. Every subprocess run of
`upgrade` has `HOME`, `TMPDIR` and the working folder inside the test's temporary
folder. It has a fake `curl` first on `PATH` (`PATH = FAKEBIN:/usr/bin:/bin`), or a
`PATH` holding only an empty folder for the "no curl" case.

### 6.1 Fakes

- **`tests/fakes/fake_curl_map.py`** (run through a `#!/bin/sh` wrapper in `FAKEBIN`,
  written by the test as `test_install.py` does). Each call appends its argv (without
  the program) as one JSON line to `$FAKE_CURL_LOG`. `$FAKE_CURL_MAP` names a JSON file
  `{URL: ANSWER}`. The URL is argv's last element. ANSWER is
  `{"file": PATH}` (serve those bytes), `{"text": STR}` (serve the UTF-8 text) or
  `{"exit": N, "stderr": STR}` (fail with that status and message). A URL not in the map
  fails with exit 22 and `curl: (22) The requested URL returned error: 404`. Serving
  goes to the path after `-o` when present, else to stdout. Docstring: "Not a test
  module."
- **`tests/fakes/fake_install.sh`** (bash 3.2, builtins only, `#!/bin/bash`). It
  appends to `$FAKE_INSTALLER_LOG`, one per line: `argc=$#`, `arg0=$0`,
  `TIDEPOOL_REF=...`, `TIDEPOOL_PYTHON=...`, `TIDEPOOL_INSTALL_DIR=...`,
  `TIDEPOOL_LOCAL_INSTALL=set|unset` (`${TIDEPOOL_LOCAL_INSTALL+set}`), `EXTRA=$UPGRADE_TEST_EXTRA`,
  and `stdin=empty|data` (`if read -r _l; then ... data; else ... empty; fi`). It then
  prints `fake-installer: out` to stdout and `fake-installer: err` to stderr, and
  exits `${FAKE_INSTALLER_EXIT:-0}`.
- **The installed copy:** `setUpClass` makes a source with
  `tests.test_install.make_source`. It runs the **real** `install.sh` once with
  `TIDEPOOL_LOCAL_INSTALL`, `TIDEPOOL_PYTHON=sys.executable`, `HOME` and `TMPDIR` in a
  class temporary folder, and `PATH=FAKEBIN:/usr/bin:/bin`. A class whose tests change
  the installation (the end-to-end and label tests) installs per test instead. **Import
  only functions from `tests.test_install`, never a `TestCase` class** (an imported class
  would be collected and run twice).
- **Expected values:** `tidepool.__version__` is read at test time, never written as
  `0.10.0`. Expected `TIDEPOOL_PYTHON` is the launcher's line 3 `PY`, which equals
  `sys.executable` as the installer found it.

### 6.2 Criteria and tests

| # | Criterion | Tests | Fake or real |
|---|---|---|---|
| 1 | `tidepool upgrade` from an installed copy downloads from the URL for `main`, runs the script with `TIDEPOOL_REF=main` and that installation's `TIDEPOOL_PYTHON` and `TIDEPOOL_INSTALL_DIR`, passes its output through and exits with its status | `UpgradeRunTest.test_main_by_default`: run `HOME/.local/bin/tidepool upgrade` with input `"y\n"`, `UPGRADE_TEST_EXTRA=kept` and `TIDEPOOL_LOCAL_INSTALL=/nowhere` in its environment. Assert: exactly one curl call, whose argv is `["-fsSL", "--max-time", "60", "-o", X, RAW/main/install.sh]` with X under `TMPDIR`. The installer log has `argc=0`, `arg0=X`, `TIDEPOOL_REF=main`, `TIDEPOOL_PYTHON=` the launcher's PY, `TIDEPOOL_INSTALL_DIR=HOME/.local/bin`, `TIDEPOOL_LOCAL_INSTALL=unset`, `EXTRA=kept`, `stdin=empty`. stdout is exactly `tidepool: upgrade: installing main with RAW/main/install.sh\nfake-installer: out\n` (in that order). stderr is `fake-installer: err\n`. Exit 0. `TMPDIR` is empty afterwards. `test_exit_status_passed_through`: subTests for `FAKE_INSTALLER_EXIT` 1, 2 and 7 give exit 1, 2 and 7. | fake curl, fake installer; real launcher made by the real install.sh |
| 2 | `--ref build` gives the `build` URL and `TIDEPOOL_REF=build` | `test_ref_build`: curl URL `RAW/build/install.sh`, log `TIDEPOOL_REF=build`, start line names `build`. `test_ref_tag_and_commit`: `v0.10.0` and a 40-hex SHA likewise. | as 1 |
| 3 | An invalid `--ref` is refused before anything is downloaded | `RefTest.test_invalid_refs` (subprocess, one subTest each for `--ref=-x`, `/x`, `a..b`, `..`, `a b`, `a;b`, `a$b`, `` a`b ``, `a\nb`, `ref?x`, `é`, the empty string; also with `--check`): exit 2, stderr starts `tidepool: upgrade: --ref must be`, the curl log is absent, no installer log. `test_ref_problem_unit` (in-process): valid `main`, `build`, `v0.10.0`, `feature/x`, `a_b.c-d`, a 40-hex SHA give None; the invalid list gives a message. `test_argparse_dash`: `--ref -x` exits 2 (argparse). | real parser; fake curl proves no call |
| 4 | From a source tree, `upgrade` refuses and runs no `curl` | `NotInstalledTest.test_source_tree`: `sys.executable -m tidepool upgrade` (and `upgrade --check`) with `cwd=ROOT`, and with the installed copy's `HOME` (a valid launcher exists but names another LIB). Exit 1, the two-line "not an installed copy" message containing the one-liner, no curl log. `test_foreign_launcher`: a `tidepool` on PATH whose line 2 is not the mark, and no default launcher: refused. `test_custom_dir_off_path`: an install with `TIDEPOOL_INSTALL_DIR=ROOT/custom` (not on PATH), run by its full path: refused; the same with `TIDEPOOL_INSTALL_DIR=ROOT/custom` in the environment: accepted, and the log has `TIDEPOOL_INSTALL_DIR=ROOT/custom`. | real install.sh, fake curl |
| 5 | Finding the launcher (own criterion) | `FindTest` (in-process, hand-written launchers built with the installer's quoting): `test_order` (the same LIB in env dir, a PATH dir and the default: env first; without env: the PATH one; without either: the default); `test_lib_mismatch_skipped` (the first candidate names another LIB, the second matches: the second); `test_symlink_resolved` (a PATH entry holding a link to the launcher: `install_dir` is the target's folder); `test_quoted_paths` (PY and LIB with a space and a `'`: parsed back exactly); `test_malformed` (subTests: no line 3, 6 words, `exec` missing, relative PY, a folder named `tidepool`, unreadable file, not UTF-8: None); `test_relative_and_empty_path_entries_skipped`; `test_realpath_comparison` (LIB given through a linked folder matches). | real file system |
| 6 | A failed download exits non-zero, runs no installer and leaves the installation unchanged | `DownloadFailTest`, each with a `tests.test_install.snapshot` of `HOME` before and after (equal), `TMPDIR` empty afterwards, no installer log, exit 1: `test_curl_fails` (map answer `{"exit": 22, "stderr": "curl: (22) ... 404"}`: message `could not download U (curl exit 22): curl: (22) ... 404`); `test_empty` (`{"text": ""}`: `was empty`); `test_not_a_script` (`{"text": "<html>..."}`: `is not the installer (it starts with: <html>`); `test_no_curl` (PATH = an empty folder, launcher run by full path: `curl was not found on PATH`, exit 1). | fake curl |
| 7 | Interrupt does not kill the installer (own criterion, 5.3) | `InterruptTest.test_keyboard_interrupt_waits` (in-process, `subprocess.Popen` patched with a fake whose `wait()` raises `KeyboardInterrupt` once and then returns 130, and whose `kill`/`terminate` record calls; `curl` served by the fake map): returns 130, `kill` and `terminate` never called. `test_signal_status`: a fake `wait()` returning -15 gives 143. | fake Popen, in-process |
| 8 | End to end with the real installer (own criterion) | `EndToEndTest.test_real_installer_updates_in_place`: the map serves the **real** `install.sh` for `RAW/main/install.sh` and, for `https://github.com/rappdw/tidepool/archive/main.tar.gz`, a `make_tarball` of a source whose `__init__.py` says `9.9.9`, with commit comment `0123456` + 33 more hex digits. The lookup of `v9.9.9` is unmapped (fails). After `tidepool upgrade`: exit 0; stdout holds `tidepool: updated tidepool 9.9.9+0123456 at HOME/.local/bin/tidepool`; `tidepool --version` gives `tidepool 9.9.9+0123456`; the launcher's line 3 has the same PY and LIB as before. | fake curl, **real** install.sh |
| 9 | `--check` prints both versions and the right verdict with the documented exit status, and writes nothing | `CheckTest` (subprocess; per test a map, and the installed `_build` set or removed in the test's own install). Each asserts the three exact stdout lines, the exit status, the exact curl argv sequence, that no argv has `-o`, and that `snapshot(HOME)` and `TMPDIR` are unchanged. Cases: `test_release_up_to_date` (no label; C = SHA1; version at SHA1 is VI; `v`+VI is SHA1: `up to date`, 0, three calls A, B at SHA1, C); `test_release_behind` (`v`+VI is SHA2: `update available; run: tidepool upgrade`, 10); `test_release_lookup_failed` (C unmapped: `cannot tell ...: the commit of the release tag vVI could not be looked up`, 1); `test_newer_version` (V = 9.9.9: `update available`, 10, two calls only); `test_label_matches` (label `0123456`, C starts with it: `up to date`, 0, two calls); `test_label_differs` (10); `test_dirty` (label `0123456.dirty`, C starts with `0123456`: 10); `test_commit_unknown_same_version` (A unmapped; version fetched at `RAW/main/...`; `available: tidepool VI at main (commit unknown)`; `cannot tell ...: the commit main points to could not be looked up`, 1); `test_commit_unknown_other_version` (A unmapped, V differs: 10); `test_version_unreadable` (B fails: `available: unknown at main (the version at main could not be downloaded (curl exit 22))`, 1; and B serving `x = 1`: `has no readable __version__`, 1); `test_release_tag_ref` (`--ref vVI`, no label: `up to date`, 0, no lookup C); `test_ref_shown_in_hint` (`--ref build`, update available: `update available; run: tidepool upgrade --ref build`); `test_check_without_curl` (exit 1, message, nothing printed on stdout). | fake curl |
| 10 | The version file is parsed, never run (own criterion) | `ParseTest.test_not_executed`: in-process `parse_version_file` of `import os\nopen(MARKER, "w")\n__version__ = "1.2.3"\n` gives `1.2.3` and MARKER does not exist. Also: double-assigned (last wins), annotated assignment (None), `__version__ = 1` (None), `"1.2"` (None), non-UTF-8 bytes (None), a syntax error (None), 65,537 bytes (None). `test_check_does_not_run_served_file` repeats the marker case through `--check`. | real `ast` |
| 11 | `decide` table (own criterion) | `DecideTest`: every rule of 5.4 as a pure call, with `release_commit` a recording lambda. Asserts it is called only in rule 5, at most once, with `"v" + V`. | real |
| 12 | Docs | `tests/test_docs.py` with the edits listed (63 checks, `17.M1` and `17.M2` required, result rows in order; README `sh` lines and inline `tidepool upgrade ...` spans parse with real options) | real |
| 13 | Existing tests pass, except the named edits | `make check` | real |
| — | **Mac check** | I8 (17.M1) and I9 (17.M2), 6.4 | the real Mac, by Dan |

Notes for the implementer:
- Run the launcher by its absolute path (`HOME/.local/bin/tidepool`), with
  `stdin` given explicitly (`input="y\n"` for row 1, `DEVNULL` otherwise) and
  `timeout=60`.
- Row 8 needs `PATH=FAKEBIN:/usr/bin:/bin` (the real installer uses `tar`, `find` and so
  on). `FAKEBIN` holds `curl`, so the real one is never reached. Row 8's installer runs
  its own lookup of `v9.9.9` through the fake (unmapped, so it fails), as
  `BuildTest.test_lookup_failure_still_shows_commit` does.
- For the label cases of row 9, write `HOME/.local/share/tidepool/lib/tidepool/_build`
  after the test's own install, and take the snapshot after that.

### 6.3 Fake or real, summary

Everything that reaches GitHub is faked (`fake_curl_map.py`). The installer is the
fake one in rows 1 to 7 and 9, and the **real** `install.sh` in row 8 and in every
setup. The launcher, the library folder and their discovery are real files made by the
real installer. `/bin/bash` is real. Nothing touches the real `HOME`, the network or
iTerm2.

### 6.4 Mac checks to add (`docs/MAC-CHECKS.md`, "Install", after I7)

**I8. Upgrade from build, before promotion.** Source: `17.M1`. After I1 (installed from
`build`). Run:

```sh
tidepool upgrade --check --ref build; echo "exit $?"
sed -n 3p ~/.local/bin/tidepool
tidepool upgrade --ref build; echo "exit $?"
sed -n 3p ~/.local/bin/tidepool
tidepool upgrade --check --ref build; echo "exit $?"
```

Expect: the first check prints `installed: tidepool 0.10.0+XXXXXXX` (the version I1
showed), `available: tidepool ... at build (commit XXXXXXX)`, `up to date` and `exit 0`.
If `build` moved since I1, it prints `update available; run: tidepool upgrade --ref build`
and `exit 10` instead. The upgrade prints
`tidepool: upgrade: installing build with https://raw.githubusercontent.com/rappdw/tidepool/build/install.sh`,
then the installer's lines as in I1 with `updated` instead of `installed`, and `exit 0`.
Both `sed` lines are identical: the same Python path and library folder. The last check
says `up to date`, `exit 0`. If not: report the whole output (home folder replaced).

**I9. Upgrade to main, after promotion.** Source: `17.M2`. Run:

```sh
tidepool upgrade --check; echo "exit $?"
tidepool upgrade; echo "exit $?"
tidepool --version
tidepool upgrade --check; echo "exit $?"
```

Expect: the first check shows `available: tidepool VERSION... at main (commit ...)` and
`up to date` (exit 0) or `update available; run: tidepool upgrade` (exit 10). The upgrade
starts with `tidepool: upgrade: installing main with
https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh` and ends with exit 0.
`tidepool --version` shows the version the first check named as available (with the
commit when `main` is past the release). The last check says `up to date`, exit 0.

Also in MAC-CHECKS: result rows `| I8 | |` and `| I9 | |` after `| I7 | |`. **Order**
becomes "Before `build` is promoted to `main`: I1 (or I2), then I8, then H1 onwards.
After promotion: I6, I7 and I9." **Side effects** gains "I8 and I9 reinstall tidepool
on the Mac, as I1 and I6 do." Running a `tidepool upgrade` line in the I-checks needs a
version that has `upgrade`: the build installed by I1.

## 7. Verification

```sh
cd /home/sandy/dev/tidepool
make check                                           # whole suite, must be OK
python3 -m unittest -v tests.test_upgrade tests.test_install tests.test_version tests.test_docs
git diff --stat build | cat                          # only the files of section 3
git diff build -- install.sh tests/fakes/fake_curl.py tests/test_install.py   # empty
git diff build -- tests/test_docs.py                 # count, REQUIRED, comment only
git diff build -- docs/DESIGN.md | grep -n '^[-+]| D'    # empty: section 2 untouched
grep -n 'import ' tidepool/upgrade.py                # module-level only (5.3: none inside functions)
grep -n 'shell=True\|os.system\|urlopen\|socket' tidepool/upgrade.py tests/test_upgrade.py   # nothing
python3 -c 'import ast,sys; [ast.parse(open(f).read(), feature_version=(3,9)) for f in sys.argv[1:]]' tidepool/upgrade.py tidepool/cli.py tests/test_upgrade.py tests/fakes/fake_curl_map.py
bash -n tests/fakes/fake_install.sh
```

A hand run from the clone (refused, nothing contacted):

```sh
python3 -m tidepool upgrade; echo "exit $?"          # the "not an installed copy" message, exit 1
python3 -m tidepool upgrade --ref=..x; echo "exit $?"  # the --ref message, exit 2
```

The verifier should read `tidepool/upgrade.py` against 5.3 (Popen, never `kill`; the
temporary folder removed in `finally`; the flush before the installer) and 5.4 (lookup
order, rule order). They should check that `LAUNCHER_MARK` equals `install.sh`'s `MARK`
character for character. They should then read `README.md`, DESIGN 3 and 3.6, and
MAC-CHECKS I8 and I9 against section 8 and 6.4.

## 8. Documentation changes

- **README, Install.** Replace the **Update** paragraph with: update with
  `tidepool upgrade`. It downloads the installer from `main` and runs it with the
  Python and the command folder of the current install, so the package and the command
  are replaced in place, after all the installer's checks. `tidepool upgrade --ref build`
  (a branch, tag or commit) installs something else, and a later plain
  `tidepool upgrade` goes back to `main`: tidepool does not remember where it was
  installed from. `tidepool upgrade --check` says whether an upgrade would change
  anything and installs nothing: exit 0 up to date, 10 update available, 1 cannot tell
  (for example when GitHub's lookup limit of 60 an hour is reached). An install made
  before `upgrade` existed updates once with the one-liner. The one-liner still works
  and is still the way to install the first time. Keep the restart sentence and the
  existing `tidepool --version` console block. Commands shown as `sh` blocks or inline
  code only (2, test_docs).
- **DESIGN 3.** The subcommand list gains `upgrade`. The code-layout sentence gains
  "Step 17 adds `upgrade.py` (`tidepool upgrade`, 3.6)."
- **DESIGN 3.6.** The **Update** paragraph gains "or `tidepool upgrade` (below)". A new
  subsection at the end, **`tidepool upgrade`** (D34), states:
  - the command line;
  - how the installation is found (5.1, including the search order and "never
    `sys.executable`");
  - the download (URL, `curl` argv, the checks for an empty file and for one without
    `#!`);
  - the run (argv, environment with `TIDEPOOL_LOCAL_INSTALL` removed, stdin, output,
    exit status, interrupt);
  - `--check` (the lookups A, B and C, the verdict rules of 5.4, the output lines, exit
    0, 10 or 1, nothing written);
  - the messages of 4.4;
  - the limits: raw files by branch may be 5 minutes old; GitHub allows 60 unauthenticated
    lookups an hour; two launchers for one `LIB` (only the one found is rewritten); an
    install that predates `upgrade` needs the one-liner once.
- **MAC-CHECKS:** 6.4.

## 9. Deviations

- **`tests/test_docs.py` is edited** (count, `REQUIRED`, comment), as every step with
  new Mac checks has done; the brief asks for a Mac check but does not name this file.
- **Two Mac checks, not one** (I8 before promotion with `--ref build`, I9 after
  promotion with `main`). The brief's single check covers `main`, `--version` and
  `--ref build`. `main` can only be checked after promotion and `build` only before, so
  it is split along the existing Order paragraph.
- **`--check` refuses from a source tree too.** The brief requires this only of
  `upgrade`. Without an installed copy there is no "installed version" to compare.
- **A downloaded file that does not start with `#!` is refused**, besides an empty one
  (the brief names only failed and empty downloads). This catches a proxy or portal
  page served with status 200.
- **An explicit empty `--ref` is refused.** The installer maps an empty
  `TIDEPOOL_REF` to `main`, but an empty argument is a mistake.
- **No "run `tidepool iterm`" reminder is added**, because the installer already
  prints one on every run (2).
- **`--check` reads the version at the commit, not at the branch name.** The brief
  suggests "`tidepool/__init__.py` at that ref". Raw files by branch are cached for 5
  minutes (2), so the file at the commit is the one that matches the commit just looked
  up. It falls back to the ref when the commit is unknown.

## 10. Out of scope

- Recording in the installation where it was installed from (D34 says no).
- Changing `install.sh`, the launcher format or `tidepool --version`.
- Any check for updates that runs by itself (at start-up, on a timer, or from iTerm2).
- Restarting the iTerm2 script or rerunning `tidepool iterm` automatically.
- A version bump or release. The operator does those.

## Orchestrator additions (2026-12-17)

Tests added after mutation testing, with no code change (all in `tests/test_upgrade.py`):

1. `DecideTest.test_rules`: an installed `+COMMIT.dirty` with an unknown available commit gives `update available` (rule 3, not rule 4).
2. `CheckTest.test_commit_lookup_not_a_sha`: the commits API answers 200 with an HTML page; the commit is treated as unknown (the 40-hex check).
3. `ParseTest.test_values`: a file over `VERSION_FILE_MAX` that starts with a valid `__version__` gives `None`, so the limit is what refuses it.
4. `FindTest.test_symlink_to_valid_launcher_refused`: `read_launcher` on a symlink to a valid launcher gives `None` (the `lstat`/`S_ISREG` check).
