# Step 16: Remote documents open as read-only copies

Planned 2026-12-13 against `build` at `0ce3437` (branch `step-16-remote-documents`).

**Read this first.**

- **The step can be built as briefed. Section 2 of `docs/DESIGN.md` is not changed.**
  D33 (CONFIRMED 2026-12-13) is the brief's design: copy over the host's SSH alias into a
  per-user temporary folder, make the copy read-only, open it with the Mac's default app,
  and sync nothing back. No sandy interface is involved. The copy reads a file in the
  user's workspace through plain `ssh`, the same access VS Code Remote-SSH already uses.
  It reads nothing of sandy's (D2).
- **Two existing tests are replaced, because the brief changes what they assert.**
  `tests/test_openfile.py` `CliTest.test_remote_document_still_goes_to_code` (`.pptx`)
  and `CliTest.test_remote_html_still_goes_to_code` (`.html`) assert today's behaviour:
  a remote document goes to VS Code. The brief replaces that behaviour. Section 6.3, row
  13 gives their exact replacements. **`tests/test_docs.py` is edited** as in steps 10
  to 15: the Mac-check count `59` becomes `61`, and `REQUIRED` gains `"16.M1"` and
  `"16.M2"`. No other existing test or fixture changes.
- **No test may run a real `/usr/bin/open`, `osascript` or `ssh`.** On the macOS CI
  runner `/usr/bin/open` exists and would launch an app. Success paths are proved
  in-process, with `tidepool.openfile.OPEN_COMMAND` patched to a fake (section 6.2), or
  with `--print`.

## 1. Outcome

Cmd-clicking a document (any extension in `DOCUMENT_EXTENSIONS`) in a remote session's
tab now works like this. `tidepool open` resolves the clicked path as before (clean-up,
step 15's container-path mapping, then `resolve`). It then copies the file from the host
with one `ssh -n -T -o BatchMode=yes ... ALIAS '/bin/sh -c ...'` command into
`$TMPDIR/tidepool-open/ALIAS/HASH/BASENAME`. It writes the copy to a temporary name,
sets mode `0444` and renames it into place. Last, it runs `/usr/bin/open` on the copy.

The remote side checks before sending anything that the file exists, is a regular
readable file and is no larger than the new `[open] max_document_mb` limit (default
100). The Mac side enforces the limit and a 300-second time limit during the copy. It
also checks that exactly the announced number of bytes arrived after a strict header
line. Every failure exits 1, opens nothing, leaves nothing at the destination and raises
the existing "tidepool open failed" notification.

Copies older than a day are removed on later remote-document opens. `--print` shows the
`ssh` command, the destination and the `open` command, and runs and writes nothing.
Local documents, remote non-documents and URLs behave exactly as today.

## 2. Findings

### The code as it is (`0ce3437`)

- `cli._open_clicked` runs these steps in order: config, host, absolute `WORKSPACE`,
  `--container-path` validation, URL, `parse_clicked`, `map_target`, `resolve`. Then
  come the local existence check, the local `is_document` check (giving
  `document_argv(path)` = `[OPEN_COMMAND, path]`) and `code`. Every `_OpenFailed`
  goes through `_open`, which prints `tidepool: MESSAGE` and calls `notify_failure`
  unless `--print` was given or stderr is a terminal. `_run_or_print` prints
  `" ".join(shlex.quote(a) ...)` for `--print`, else runs the argv with stdin
  `/dev/null`.
- `openfile.document_argv` reads the module global `OPEN_COMMAND` at call time. So
  `mock.patch.object(tidepool.openfile, "OPEN_COMMAND", FAKE)` redirects it in-process.
  This is the test seam, and no production hook is added.
- `gather.run_host` finds `ssh` with `shutil.which("ssh", path=env PATH or os.defpath)`
  and runs it with `executable=exe`, `stdin=DEVNULL` and `start_new_session=True`. It
  kills the process group with `SIGKILL` on timeout. `GATHER_SSH_OPTIONS` is
  `("-n", "-T", "-o", "BatchMode=yes")`. `gather.describe_stderr(raw)` makes ssh's
  stderr one printable line, and `printstate.escape_head(raw, limit)` renders the first
  bytes of unexpected output. This step reuses both.
- `config.parse_config` rejects unknown sections and keys. `[iterm] activity_poll`
  shows the pattern for a bounded integer key (`re.fullmatch(r"[0-9]+", value,
  re.ASCII)` after `strip()`).
- `confedit`'s "nothing else changed" checks list Config fields by name. They do not
  list `activity_poll`, and the edits they guard only add `match` lines, so the new
  field needs no change there.
- `tests/fakes/FakeHosts` already has an **exec mode**
  (`add_remote_home(alias, with_sandy=False)`). Its fake `ssh` logs its argv to
  `FAKE_LOG` and runs the last argument with the real `/bin/sh -c`, with
  `PATH=/usr/bin:/bin` and `cwd` set to a fake home. Its **scripted mode**
  (`add_remote(alias, stdout=..., stderr=..., exit=..., sleep=...)`) gives fixed
  output, an exit status or a hang. An alias with no scenario exits 255 with
  `ssh: Could not resolve hostname ...`. No new fake program is needed.
- The gate: `make check` ran **986 tests, OK** here (Python 3.13.5; CI runs 3.9).

### The transfer: one `ssh` running a fixed `/bin/sh` script (checked 2026-12-13)

- **`scp` is a dead end.** `scp`'s usage on this machine (OpenSSH 10.0p2) lists `-O`,
  the legacy protocol. Since OpenSSH 9.0, `scp` uses SFTP by default, and there the
  remote path is not shell-parsed. In legacy mode it is. Quoting a clicked path
  correctly would depend on the Mac's OpenSSH version. `scp` also cannot check the size
  or the file type before sending, or say "directory" rather than fail generically.
- **The chosen form.** The remote command is one string, which the remote login shell
  runs:

  ```
  /bin/sh -c 'SCRIPT' tidepool-copy '/the/path' LIMIT_BYTES
  ```

  The path is a positional argument (`$1`) of a fixed script, quoted once with
  `shlex.quote`. It is never put into the script's text, so no clicked text can run
  anything. I ran exactly the script of section 4.1 through `dash -c` and `bash -c` (as
  a login shell would get it) for files named `a b.docx`, `it's.docx`, `q"x.pdf`,
  `$(touch PWNED).docx`, `` `touch PWNED2`.docx ``, `a;b&c|d.pdf`,
  `back\slash.pdf`, `*.pdf` and `é.docx`. Each copied the file (`tidepool-copy 6\n`
  then the bytes), and no marker file was created. A missing file exited 3, a folder 4,
  a symbolic link to `/dev/null` 5, and a file over the limit 7. zsh is not installed
  here. Its single-quote rules are POSIX, and README already says a quoted path "assumes
  a POSIX-like login shell (sh, bash, zsh)".
- **macOS `wc -c` pads its output with spaces.** The script removes them with
  `tr -d " \t"` before comparing. GNU `wc` does not pad. This could not be run on macOS
  here; Mac check F5 step 4 covers a remote Mac host if Dan has one.
- **The header line exists because of noisy shells.** CLAUDE.md warns that a remote
  shell's start-up files can print to stdout. A banner would silently corrupt a binary
  copy. The script therefore prints `tidepool-copy SIZE\n` before the bytes. tidepool
  requires the stream to **start** with exactly that line and then exactly SIZE bytes.
  It never searches past noise, in the same spirit as the strict `--print-state` parse.
- **ssh options** (checked with `ssh -G -F /dev/null -o ... host-x`, which parses
  without connecting): `BatchMode`, `ConnectTimeout`, `ServerAliveInterval`,
  `ServerAliveCountMax` and `ClearAllForwardings` are all accepted.
  `ClearAllForwardings=yes` stops a `LocalForward` in the user's `~/.ssh/config` from
  clashing with a port that an attached session or VS Code already holds.
- **`os.makedirs(mode=...)` applies the mode only to the last folder** (Python 3.7 and
  later). Each level (`tidepool-open`, `ALIAS`, `HASH`) is therefore made with its own
  `os.mkdir(path, 0o700)`.
- **`tempfile.gettempdir()` caches its answer and falls back to the current folder.**
  The root is taken from the `TMPDIR` that is passed in (section 5.3), not from
  `tempfile`.

### Not checkable here

- How Word, Preview and the browser treat a `0444` copy and a second click on the same
  path. That is Mac check F4.
- A real host's shell, `wc` and `tr` on macOS. That is Mac check F5.

## 3. Files

| File | Change |
|---|---|
| `tidepool/remotedoc.py` (new) | Copying a remote document: destination, remote command, `ssh` argv, folder preparation, clean-up of old copies, and the streamed, checked copy. Standard library only. |
| `tidepool/config.py` | `[open]` section with `max_document_mb`, and `Config.max_document_mb`. |
| `tidepool/cli.py` | `_open_clicked`: a remote document goes to `_open_remote_document` (after `resolve`, before the local checks). `--print` lines for it. |
| `tidepool/openfile.py` | Docstring only: remote documents are copied (see `remotedoc`). No behaviour change. |
| `tests/test_remote_document.py` (new) | Everything in section 6.3 except the replaced tests and the docs test. |
| `tests/test_openfile.py` | Only the two replacements of section 6.3, row 13. |
| `tests/test_docs.py` | Count `59` to `61`; `REQUIRED` gains `"16.M1", "16.M2"`; the source comment gains `16.Mn: steps/16 section 6.4`. |
| `README.md` | "Configure" and "Open files in VS Code" (section 8). |
| `docs/DESIGN.md` | 3 (code layout), 3.2 and 3.7 (section 8). Not section 2. |
| `docs/MAC-CHECKS.md` | F4 and F5, their result rows, and the side-effects note (section 6.4). |

No change to `iterm.py`, the profiles, the layout, the iTerm2 script, `gather.py`,
`hosts.py`, the fakes or the installer.

## 4. Interfaces

### 4.1 `tidepool/remotedoc.py`

```python
COPY_DIR = "tidepool-open"
COPY_TIMEOUT = 300.0            # seconds for the whole copy; read at call time
MAX_AGE = 24 * 3600             # seconds; older copies are removed
MB = 1_000_000                  # max_document_mb is in decimal megabytes (as Finder shows)
HEADER_MAX = 64                 # bytes allowed for the header line, newline included
COPY_SSH_OPTIONS = (
    "-n", "-T",
    "-o", "BatchMode=yes",
    "-o", "ConnectTimeout=15",
    "-o", "ServerAliveInterval=15",
    "-o", "ServerAliveCountMax=3",
    "-o", "ClearAllForwardings=yes",
)
EXIT_MISSING, EXIT_FOLDER, EXIT_NOT_REGULAR, EXIT_UNREADABLE, EXIT_TOO_LARGE, EXIT_NO_SIZE = 3, 4, 5, 6, 7, 8

REMOTE_SCRIPT = (                # exactly this text (tested under dash and bash, section 2)
    'f=$1; '
    'if [ -d "$f" ]; then exit 4; fi; '
    'if [ ! -e "$f" ]; then exit 3; fi; '
    'if [ ! -f "$f" ]; then exit 5; fi; '
    'if [ ! -r "$f" ]; then exit 6; fi; '
    'n=$(wc -c < "$f" | tr -d " \\t") || exit 8; '
    'case $n in ""|*[!0-9]*) exit 8;; esac; '
    'if [ "$n" -gt "$2" ]; then exit 7; fi; '
    'printf "tidepool-copy %s\\n" "$n" && exec cat < "$f"'
)
```

The script is one line on purpose: no newline inside the quoted argument, which some
shells handle badly.

```python
class CopyError(Exception):
    """A copy that failed; .message is the full line for the user (starts "open: ")."""
    def __init__(self, message: str) -> None: ...

def copies_root(environ: Mapping[str, str]) -> str:
    """os.path.join(T, COPY_DIR), where T is environ["TMPDIR"] when set, non-empty and
    absolute, else "/tmp". Pure."""

def copy_destination(root: str, alias: str, path: str) -> str:
    """root/ALIAS/HASH/BASENAME. HASH = sha256(path.encode("utf-8", "surrogateescape"))
    .hexdigest()[:16]; BASENAME = posixpath.basename(path). PATH is the resolved,
    absolute, normalised host path (never "/"). Pure."""

def remote_copy_command(path: str, limit_bytes: int) -> str:
    """"/bin/sh -c " + shlex.quote(REMOTE_SCRIPT) + " tidepool-copy "
    + shlex.quote(path) + " " + str(limit_bytes). Pure."""

def copy_argv(ssh: str, alias: str, path: str, limit_bytes: int) -> List[str]:
    """[ssh, *COPY_SSH_OPTIONS, alias, remote_copy_command(path, limit_bytes)]. Pure."""

def remove_old_copies(root: str, now: float, max_age: float = MAX_AGE) -> int:
    """Best effort; returns how many entries were removed. Never raises OSError."""

def prepare_folder(root: str, dest: str) -> None:
    """Make root, root/ALIAS and root/ALIAS/HASH (each os.mkdir(p, 0o700) if missing).
    Raise CopyError if root is not a real folder owned by this user, or any level
    cannot be made."""

def fetch(argv: Sequence[str], executable: str, dest: str, limit_bytes: int,
          label: str, alias: str, env: Mapping[str, str],
          timeout: Optional[float] = None) -> None:
    """Run argv; write the checked bytes to a temporary file in dest's folder, chmod
    0o444 and os.replace onto dest. On any failure remove the temporary file and any
    file at dest, then raise CopyError. timeout None means COPY_TIMEOUT, looked up when
    called. LABEL is "ALIAS:PATH" for messages."""

def copy_document(alias: str, path: str, max_document_mb: int,
                  environ: Mapping[str, str], now: Optional[float] = None) -> str:
    """The whole real run: find ssh, prepare, clean up, fetch. Returns dest."""
```

`copy_document` runs in this order:

1. `ssh = shutil.which("ssh", path=environ.get("PATH") or os.defpath)`. If there is
   none, raise `CopyError("open: ssh was not found on PATH; it is needed to copy a
   document from ALIAS")`.
2. `root = copies_root(environ)` and `dest = copy_destination(root, alias, path)`.
3. Make `root` only (as in `prepare_folder`), then `remove_old_copies(root, now or
   time.time())`, then `prepare_folder(root, dest)`.
4. `fetch(copy_argv(ssh, alias, path, mb * MB), ssh, dest, mb * MB,
   alias + ":" + path, alias, environ)`. `env` is `dict(environ)`.
5. Return `dest`.

### 4.2 `tidepool/config.py`

```python
DEFAULT_MAX_DOCUMENT_MB = 100
MAX_DOCUMENT_MB_MIN = 1
MAX_DOCUMENT_MB_MAX = 1024

@dataclass(frozen=True)
class Config:
    ...                                    # unchanged, then last:
    max_document_mb: int = DEFAULT_MAX_DOCUMENT_MB
```

This is the INI surface (DESIGN 3.2):

```ini
[open]
# optional: largest document, in MB, that a Cmd-click copies from a remote host (default 100)
max_document_mb = 100
```

- Any other key in `[open]` is an error: `[open]: unknown key KEY`.
- The value is stripped, must match `[0-9]+` (ASCII) and must be from 1 to 1024. Else
  the error is `[open]: max_document_mb must be a whole number of megabytes from 1 to
  1024, not RAW!r`, where RAW is the unstripped value. Exit 2 wherever the config is
  loaded, as for every config error.
- The section may be empty, and a file without it gets 100.

### 4.3 `tidepool open` (DESIGN 3.7)

The synopsis is unchanged:
`tidepool open [--config PATH] [--container-path PATH] [--print] -- HOST WORKSPACE TEXT`.

In `_open_clicked`, directly after `resolve` and the "not a path" check, and before the
local existence check:

```python
if not host.local and is_document(target.path):
    return _open_remote_document(host.alias, target.path, config.max_document_mb,
                                 args.print_only)
```

`_open_remote_document` works as follows.

- **`--print`:** find `ssh` as in 4.1 step 1 (the same `CopyError` message, raised as
  `_OpenFailed(..., 1)`, if absent). Print exactly three lines, then return 0, having
  made no folder, run nothing and removed nothing:

  ```
  <" ".join(shlex.quote(w) for w in copy_argv(ssh, alias, path, mb * MB))>
  copy to <shlex.quote(dest)>
  <" ".join(shlex.quote(w) for w in document_argv(dest))>
  ```

- **Otherwise:** `dest = copy_document(alias, path, mb, os.environ)`, with
  `CopyError` turned into `_OpenFailed(e.message, 1)`, then
  `_run_or_print(document_argv(dest), False)`.

`--print` example for host `host-b`, path `/home/user/dev/p/r.docx` and
`TMPDIR=/tmp/x` (the first line is abbreviated here; the script is quoted in full):

```
/usr/bin/ssh -n -T -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ClearAllForwardings=yes host-b '/bin/sh -c '"'"'f=$1; ...'"'"' tidepool-copy /home/user/dev/p/r.docx 100000000'
copy to /tmp/x/tidepool-open/host-b/<16 hex>/r.docx
/usr/bin/open /tmp/x/tidepool-open/host-b/<16 hex>/r.docx
```

### 4.4 Messages (exact; `P` is `printable(PATH)`, `A` the alias, `L` = `A:P`)

| Case | Message (`tidepool: ` is prefixed on stderr by `_open`) |
|---|---|
| no `ssh` | `open: ssh was not found on PATH; it is needed to copy a document from A` |
| cannot launch | `open: cannot run SSH: STRERROR` |
| root not a private folder | `open: ROOT is not a folder of yours; remove it and try again` |
| folder or temporary file cannot be made, write fails, chmod or rename fails | `open: cannot write the copy of L to DEST: STRERROR` (DEST the path that failed) |
| exit 255 | `open: ssh could not reach A (exit 255): STDERR` |
| exit 3 | `open: L: no such file` |
| exit 4 | `open: L is a folder, not a file` |
| exit 5 | `open: L is not a regular file` |
| exit 6 | `open: L cannot be read` |
| exit 8 | `open: L: its size could not be read` |
| exit 7, or the limit is exceeded on the Mac | `open: L is larger than N MB, the limit ([open] max_document_mb in tidepool.conf)` |
| time limit | `open: copying L did not finish within S seconds` (S formatted `%g`) |
| bad header | `open: A printed something before the file (first bytes: ESC); check the shell start-up files on A` (ESC = `escape_head(first, 64)`) |
| exit 0, nothing at all | `open: A sent nothing for P` |
| byte count wrong | `open: L changed while it was copied, or the copy was cut short (got G bytes, expected E)` |
| died on a signal not sent by tidepool | `open: ssh was killed by signal N while copying L` |
| any other non-zero exit | `open: copying L failed (exit N): STDERR` |

STDERR is `describe_stderr` of ssh's stderr. Every one of these exits 1, and the
existing notification shows it when the run is a click (not `--print`, stderr not a
terminal).

## 5. Behaviour and edge cases

### 5.1 Which clicks are affected

- Only a **remote** host (`local` false) **and** a resolved path for which
  `is_document` is true. URLs are handled earlier and are unchanged. Remote
  non-documents still go to `code --remote`. Local documents still get the existence
  check and `/usr/bin/open PATH`. All three give exactly today's output.
- The path used is the one after the step 15 mapping and `resolve`. So a relative path,
  an absolute host path and a mapped container path all copy the same host file (the
  same hash, so the same destination).
- `~/x.docx` on a remote host is still "not a path tidepool can open" (exit 1), as today.
- The `:LINE[:COLUMN]` position is ignored, as for a local document.

### 5.2 The copy (`fetch`)

1. Make the temporary file first:
   `tempfile.mkstemp(prefix=".tidepool-copy-", dir=dirname(dest))` (mode 0600). A
   failure here is the write error, and **ssh is not run**.
2. Start `argv` with `executable=executable`, `stdin=DEVNULL`, `stdout=PIPE`,
   **stderr to a `tempfile.TemporaryFile()`** (never a pipe, so a chatty stderr cannot
   block the copy), `env=dict(env)` and `start_new_session=True`. An `OSError` is
   "cannot run".
3. Read stdout in chunks of up to 64 KiB. Use `select` or `os.read` with the remaining
   time as the timeout, so the deadline holds even when the remote sends nothing. Until
   the header is complete, keep the bytes in a buffer:
   - The header is `re.fullmatch(rb"tidepool-copy ([0-9]{1,19})\n", line)`, where line
     is the buffer up to and including the first `\n`.
   - If the buffer reaches `HEADER_MAX` bytes without `\n`, or the first line does not
     match, the header is **bad**: kill the process group and remember the first 64
     bytes.
   - If the announced size is greater than `limit_bytes`, the copy is **too large**:
     kill the group.
   - Bytes after the header go to the temporary file. If the total ever exceeds the
     announced size or `limit_bytes`, the copy is **changed** or **too large**
     respectively: kill the group.
4. At the deadline, kill the group (`os.killpg(pid, SIGKILL)`, ignoring
   `ProcessLookupError` and `PermissionError`, as gather does) and mark the copy
   **timed out**. After EOF, `wait()` for the rest of the remaining time. Past the
   deadline, kill and mark it timed out.
5. Decide in this order, first match wins: timed out; too large (local); bad header;
   changed (local); the exit status is negative (a signal tidepool did not send); 255;
   3, 4, 5, 6, 7, 8; any other non-zero; exit 0 with no header at all (an empty
   stream: "sent nothing"; else a bad header); exit 0 with a byte count different from
   the announced size ("changed"). Otherwise it succeeded.
6. On success: close the file, `os.chmod(tmp, 0o444)` and `os.replace(tmp, dest)`. A
   failure here (for example a folder at `dest`) is the write error.
7. On every failure, including `KeyboardInterrupt` (a `finally` block): kill the group
   if it is still running, remove the temporary file, and remove any file at `dest`
   (`os.unlink`, errors ignored; a folder at `dest` is left alone). A failed open
   therefore never leaves a copy that could be mistaken for the current one. Then
   raise `CopyError`, or re-raise `KeyboardInterrupt` (the CLI prints
   `tidepool: interrupted` and exits 130, as today).

### 5.3 Where copies live

- `ROOT` is `$TMPDIR/tidepool-open`, or `/tmp/tidepool-open` when `TMPDIR` is unset,
  empty or relative. On a Mac, `TMPDIR` is the per-user `/var/folders/.../T/`, which
  iTerm2's sessions inherit. A trailing `/` on `TMPDIR` is fine (`os.path.join`).
- `ROOT` is made with `os.mkdir(ROOT, 0o700)`, never with its parents. A missing
  `TMPDIR` folder is a write error. It must then be, by `os.lstat`, a directory (not a
  symbolic link) whose `st_uid` is `os.getuid()`. Else the error is "not a folder of
  yours". This protects the shared `/tmp` fallback.
- `ROOT/ALIAS` and `ROOT/ALIAS/HASH` are made the same way (0700). The alias is safe as
  a folder name: config aliases match `[A-Za-z0-9_][A-Za-z0-9_.@-]*`, so they never
  contain `/` and are never `.` or `..`.
- The basename is the remote file's own name, so the copy keeps its extension and the
  title the app shows. The same name at different paths gives different HASH folders.
- **Reopening** the same path replaces the copy (a new temporary file, then
  `os.replace`). An app that still has the old copy open keeps it. Mac check F4 records
  what Word does on the second click.

### 5.4 Cleaning up old copies

- This runs on each real remote-document open, after `ROOT` is checked and before the
  copy, whatever the copy's outcome. `--print` never runs it. Local opens never run it.
- For each entry `H` of `ROOT` that is a real directory (by `lstat`), and each entry `E`
  of `H`: if `E`'s `lstat` `st_mtime` is older than `now - MAX_AGE`, remove it.
  `shutil.rmtree(E, ignore_errors=True)` is used for a real directory and `os.unlink`
  for anything else, a symbolic link included. Symbolic links are never followed. Then
  `os.rmdir(H)` is tried, and fails harmlessly if `H` is not empty.
- A HASH folder's mtime is the time of its last copy, because making the temporary file
  and renaming it both update it. A fresh copy is kept and an old one goes. If the old
  one is the path being opened now, it is removed and then made again: the end result
  is the same.
- Every `OSError` is ignored. Clean-up never fails an open.

### 5.5 Limits and time

- `limit_bytes = max_document_mb * 1_000_000`. The remote script refuses a larger file
  before sending a byte (exit 7). The Mac enforces it again against the header and the
  bytes received, in case the file grew or the remote side misbehaves.
- `COPY_TIMEOUT` (300 s) covers the whole copy, connection included. `ConnectTimeout=15`
  and the keepalives make a dead host fail sooner (exit 255). The limit is a constant,
  not a config key (section 9).
- A click gives no feedback while the copy runs. That is acceptable for typical
  documents, and the README says so.

### 5.6 What is not changed

Profiles, the layout, the iTerm2 script, `tidepool list`, `attach`, `start`, `groups`,
`gather` and `hosts.py` (the copy's options live in `remotedoc.py`).

## 6. Tests

All tests use `unittest`, write only to temporary directories, and run no real ssh,
sandy, `/usr/bin/open`, `osascript`, tmux, docker or iTerm2.

### 6.1 The "remote" files

Each test makes a temporary folder `WS` that stands for the remote workspace. The fake
ssh's exec mode runs the real `/bin/sh` on this machine, so the remote file system is
the test's temporary folder. Files are written with unique contents (such as the file's
own name as bytes) so a test can tell which file was copied.

### 6.2 Fakes and harness (in `tests/test_remote_document.py`)

- **Fake ssh:** `tests.fakes.FakeHosts`.
  - `fh.add_remote_home("host-b", with_sandy=False)` gives exec mode (the real script
    runs).
  - `fh.add_remote("host-b", stdout=..., exit=..., sleep=...)` gives scripted output.
  - An alias with no scenario gives exit 255.
  - `fh.log()` returns each ssh argv.
  - The config is written with `fh.write_config("[host host-b]\n\n[host mac]\nlocal = yes\n" + extra)`.
- **Fake `code` and `osascript`:** written into a `bin` folder in `setUp`, as in
  `tests/test_container_path_open.py`, each logging its argv as JSON to a log file.
  Copy that pattern. Do not import a `TestCase` subclass from another test module.
- **Subprocess runs:** `tests.test_list_cli.run_tidepool(args, env)`. `env` is
  `fh.env(TMPDIR=..., CODE_LOG=..., NOTIFY_LOG=...)` with
  `PATH = fh.bin_dir : fake-code-and-osascript bin : /usr/bin:/bin`. Never use the
  inherited `PATH`, so a real `osascript` on macOS CI is never first.
- **In-process runs** (only where the real `/usr/bin/open` would otherwise run, or the
  300 s limit must be shortened): a helper
  `run_main(argv, env, open_cmd, timeout=None) -> (status, stdout, stderr)`. It uses
  `mock.patch.dict(os.environ, env, clear=True)`,
  `mock.patch.object(tidepool.openfile, "OPEN_COMMAND", open_cmd)`, optionally
  `mock.patch.object(tidepool.remotedoc, "COPY_TIMEOUT", timeout)`, and
  `contextlib.redirect_stdout` and `redirect_stderr` to `io.StringIO`. StringIO is not
  a terminal, so the notification path runs as for a click. It calls
  `tidepool.cli.main(argv)`. The fake opener `open_cmd` is a script that logs its argv
  **and** the octal mode and contents of the file it was given, so the test proves the
  copy was complete and `0444` at the moment it was opened.

### 6.3 Criteria and tests

| # | Criterion | Tests (`tests/test_remote_document.py` unless named) | Proof against |
|---|---|---|---|
| 1 | A remote `.docx` by **relative** path is copied to the expected destination, made 0444 and opened with the opener | `OpenTest.test_relative_docx_copied_and_opened` (in-process: exit 0; the fake opener got exactly `[DEST]`, where DEST = `copy_destination(TMPDIR/tidepool-open, "host-b", WS/docs/r.docx)` worked out in the test from the documented formula, `sha256(...)[:16]`, not by calling the function; it saw mode `0o444` and the file's exact bytes; DEST is still there afterwards with mode 0444; the ROOT, ALIAS and HASH folders are mode 0700; no `.tidepool-copy-*` file is left; no `code` call) | fake ssh (exec mode, real `/bin/sh`), fake opener |
| 2 | The same for an **absolute host path** and a **container path mapped by step 15** | `test_absolute_host_path_copied`; `test_mapped_container_path_copied` (`--container-path=/home/sandy/dev/proj`, click `/home/sandy/dev/proj/out/r.pptx:3`: the file at `WS/out/r.pptx` is copied, and the ssh argv's path is `WS/out/r.pptx`); `test_three_spellings_one_destination` (relative, absolute and mapped spellings of one file give the same DEST) | as 1 |
| 3 | ssh gets the expected argv, with the remote path quoted, for paths with spaces, quotes and shell metacharacters | `ArgvTest.test_exact_argv` (`fh.log()[-1]["argv"]` equals `COPY_SSH_OPTIONS + ["host-b", "/bin/sh -c " + shlex.quote(remotedoc.REMOTE_SCRIPT) + " tidepool-copy " + shlex.quote(P) + " 100000000"]`); `test_awkward_names` (in-process, one subTest per name: `a b.docx`, `it's.docx`, `q"x.pdf`, `$(touch PWNED).docx`, `` `touch PWNED2`.docx ``, `a;b&c\|d.pdf`, `back\slash.pdf`, `*.pdf`, `é.docx`. Each copy's bytes equal that file's, the argv's last word `shlex.split`s back to `["/bin/sh", "-c", REMOTE_SCRIPT, "tidepool-copy", P, "100000000"]`, and no `PWNED` or `PWNED2` file exists in WS, the fake home or the current folder); `test_limit_in_argv` (`max_document_mb = 2` gives `2000000`) | fake ssh (exec mode, real sh) |
| 4 | Local documents, remote non-documents and URLs give exactly today's commands | `UnchangedTest.test_local_document` (`mac`, existing `docs/Plan.docx`, `--print`: `/usr/bin/open WS/docs/Plan.docx\n`, and the fake ssh log is empty); `test_remote_non_document` (`host-b`, `src/x.py:4`, no `--print`: `code` logged `["--remote", "ssh-remote+host-b", "-g", "WS/src/x.py:4"]`, no ssh call); `test_url` (both hosts, `--print`: `/usr/bin/open https://example.com/r.docx\n`, no ssh call); `test_local_missing_document` (exit 1, `no such file`, no ssh call); plus every other existing `test_openfile.py` and `test_container_path_open.py` test, unchanged | CLI, fakes |
| 5 | **Missing file** fails cleanly | `FailTest.test_missing` (subprocess, no `--print`, exec mode: exit 1; stderr `tidepool: open: host-b:WS/docs/nope.docx: no such file`; one notification with that message; no `code` call (the failure is raised before the opener would run); no file at DEST; the HASH folder holds nothing) | fake ssh (exec mode) |
| 6 | **Directory** fails cleanly | `test_directory` (`WS/d.docx` is a folder: `is a folder, not a file`, as 5) | as 5 |
| 7 | **Non-zero ssh** fails cleanly | `test_unreachable` (no scenario for the alias: exit 1, `ssh could not reach host-b (exit 255): ssh: Could not resolve hostname host-b...`, notification, nothing at DEST); `test_other_exit` (scripted `exit: 1, stderr: "boom"`: `copying ... failed (exit 1): boom`); `test_not_regular` (a symbolic link to `/dev/null`: `is not a regular file`); `test_unreadable_exit` (scripted `exit: 6`: `cannot be read`); `test_no_size_exit` (scripted `exit: 8`) | fake ssh |
| 8 | **Timeout** fails cleanly | `test_timeout` (in-process with `COPY_TIMEOUT` patched to 1, scripted `sleep: 30`: exit 1 within 10 s; `did not finish within 1 seconds`; one notification; opener not called; nothing at DEST; the fake ssh process is gone (its pid from `fh.log()`, checked with `tests.test_list_cli.pid_gone`)) | fake ssh, in-process |
| 9 | **Over the limit** fails cleanly, checked before copying | `test_too_large_remote_check` (`max_document_mb = 1`, a 1,000,001-byte file made with `truncate`: exit 1, `is larger than 1 MB, the limit ([open] max_document_mb in tidepool.conf)`, nothing at DEST, notification); `test_exactly_at_limit` (1,000,000 bytes: copied, opened, in-process) | fake ssh (exec mode) |
| 10 | The limit is **enforced during the copy regardless** | `FetchTest.test_header_over_limit` (`fetch(..., limit_bytes=10)` with scripted `stdout: "tidepool-copy 11\n" + 11 bytes`: too large); `test_stream_over_announced` (`"tidepool-copy 3\nabcdef"`, exit 0: `changed while it was copied ... (got 6 bytes, expected 3)` or a smaller G if killed early, so assert the message prefix and `expected 3`); `test_stream_short` (`"tidepool-copy 9\nabc"`, exit 0: `got 3 bytes, expected 9`); `test_stream_past_header_within_limit` (limit 5, header `tidepool-copy 4\n` followed by 8 bytes: refused as changed, never written past 5 bytes; the temporary file is gone). After each: no temporary file and no DEST. | fake ssh (scripted), function level |
| 11 | A noisy remote shell is refused, never parsed around (own criterion, CLAUDE.md) | `FetchTest.test_banner_before_header` (`"Welcome\ntidepool-copy 3\nabc"`: `printed something before the file (first bytes: Welcome\ntid...`); `test_empty_stream` (exit 0, no stdout: `sent nothing`); `test_no_newline_within_64` (65 bytes with no newline: bad header) | fake ssh (scripted) |
| 12 | **Unwritable destination** fails cleanly, before ssh runs | `FailTest.test_unwritable_destination` (`TMPDIR/tidepool-open/host-b` is a regular file: exit 1, `cannot write the copy of host-b:... to ...`, notification, **the fake ssh log is empty**, nothing at DEST); `test_root_not_private` (`TMPDIR/tidepool-open` is a symbolic link to another folder: `is not a folder of yours`, no ssh call, nothing written in the link's target); `test_tmpdir_missing` (`TMPDIR` names a folder that does not exist: write error, no ssh call); `FetchTest.test_rename_fails` (a folder already at DEST: write error, temporary file removed, folder left) | real file system, fake ssh |
| 13 | Replaced existing tests (the brief changes this behaviour) | `tests/test_openfile.py`: `test_remote_document_still_goes_to_code` becomes **`test_remote_document_is_copied_not_code`**, and `test_remote_html_still_goes_to_code` becomes **`test_remote_html_is_copied_not_code`** (`docs/Deck.pptx` and `site/index.html` on `host-b`). Each builds its own env (do not change `run_open`'s signature): `PATH` = a test-local `sbin` holding an `ssh` script that only exits 99 (it must never run under `--print`), then `self.bin`, `self.nbin`, `/usr/bin:/bin`; `TMPDIR` = a new empty temporary folder; `HOME`, `CODE_LOG` and `NOTIFY_LOG` as `run_open` sets them. It calls `run_tidepool([... "open", "--config", cfg, "--print", "--", "host-b", WS, TEXT], env)`. Assert exit 0; exactly three stdout lines; line 1 starts with `shlex.quote(str(sbin / "ssh")) + " -n -T -o BatchMode=yes"`; line 2 is `copy to ` + DEST, DEST matching `TMPDIR/tidepool-open/host-b/[0-9a-f]{16}/Deck.pptx`; line 3 is `/usr/bin/open ` + DEST; no `code` call; `TMPDIR` still empty. No other test in the file changes. | CLI |
| 14 | Reopening replaces the copy | `CopyTest.test_reopen_replaces` (in-process twice, the remote file's contents changed between the clicks: the same DEST, its contents are the new ones, mode 0444, exactly one file in the HASH folder, and the opener called twice with DEST) | fake ssh (exec), in-process |
| 15 | A failed reopen leaves nothing at the destination (own criterion, 5.2 step 7) | `test_failed_reopen_removes_old_copy` (first click succeeds; the remote file is deleted; second click: exit 1, `no such file`, DEST gone) | as 14 |
| 16 | An old copy is cleaned up; a fresh one is not | `CleanupTest.test_old_removed_fresh_kept` (`ROOT/host-a/OLDHASH/x.pdf` with the HASH folder's mtime set 2 days back by `os.utime`, `ROOT/host-a/NEWHASH/y.pdf` 1 hour back, a stale plain file `ROOT/host-b/stray` 2 days back. After a subprocess open of a **missing** remote document (clean-up runs whatever the copy's outcome): OLDHASH and `stray` are gone, NEWHASH and `y.pdf` remain); `test_function_level` (`remove_old_copies(root, now)` returns the count, ignores a symbolic link at the top level, removes an old symbolic link at the second level without following it (its target survives), removes an empty host folder, and survives a folder it cannot list); `test_print_does_not_clean` (`--print` leaves the old copy) | real file system, fake ssh |
| 17 | `--print` writes nothing and runs nothing | `PrintTest.test_print_remote_document` (exit 0; exactly 3 lines: line 1 is `shlex.join`-style quoting of `copy_argv(<the fake ssh's absolute path>, "host-b", P, 100000000)`, line 2 `copy to ` + quoted DEST, line 3 `/usr/bin/open ` + quoted DEST; the fake ssh log is empty; TMPDIR is empty afterwards (no `tidepool-open` folder); no notification; no `code` call); `test_print_without_ssh` (no ssh on `PATH`: exit 1, `ssh was not found on PATH`, no notification); `test_print_path_with_space` (DEST and the remote path are quoted) | CLI, fakes |
| 18 | The config key: default, valid values, invalid values with a clear message | `ConfigTest.test_default` (no `[open]` and an empty `[open]` both give 100); `test_valid` (`1`, `100`, `1024`, ` 50 ` gives 50); `test_invalid` (one subTest each for `0`, `1025`, `-1`, `1.5`, `abc`, an empty value, `1e3`, `+5` and `١٢` (Arabic-Indic digits): `ConfigError` whose text is exactly `x.conf: [open]: max_document_mb must be a whole number of megabytes from 1 to 1024, not 'RAW'`); `test_unknown_key` (`[open]\nmax_mb = 5`: `[open]: unknown key max_mb`); `test_cli_config_error_exit_2` (`tidepool open` with an invalid value: exit 2, the message, nothing run) | real parser, CLI |
| 19 | Pure helpers are deterministic (own criterion) | `PureTest.test_copies_root` (`TMPDIR` `/t/` gives `/t/tidepool-open`; unset, empty and `rel/x` give `/tmp/tidepool-open`); `test_copy_destination` (hash of a known path checked against `hashlib` in the test, basename kept, a non-UTF-8 path with surrogate escapes does not raise); `test_remote_copy_command` (exact string for one simple path) | real |
| 20 | The remote script itself behaves on this machine's `sh` (own criterion) | `ScriptTest.test_script_outcomes` (runs `["/bin/sh", "-c", remote_copy_command(P, L)]` directly for: a file under the limit (stdout is `tidepool-copy N\n` + the bytes), over it (7), missing (3), a folder (4), `/dev/null` (5), a path with every awkward name of row 3 (copied, no marker file)) | real `/bin/sh`, no ssh |
| 21 | Docs | `tests/test_docs.py` with the edits listed (61 checks, `16.M1` and `16.M2` required, result rows in order; README `ini` blocks load, including the new `[open]` example; any `tidepool open ...` span names real options) | real |
| 22 | Existing tests pass, except the named edits | `make check` | real |
| — | **Mac check** | F4 (16.M1) and F5 (16.M2), section 6.4 | the real Mac, by Dan |

Notes for the implementer:
- For row 8, `pid_gone` is in `tests/test_list_cli.py`.
- For row 9, make the big file with `os.truncate` (sparse) so the test is fast.
- Rows 5 to 7 use subprocess runs: a failure raises before the opener, so no real
  `/usr/bin/open` can run.
- Rows 1 to 3, 8, 9 (success), 14 and 15 use the in-process harness.

### 6.4 Mac checks to add (`docs/MAC-CHECKS.md`, "File windows", after F3)

**F4. A remote document opens as a read-only copy.** Source: `16.M1`. Run:

1. In a tidepool tab for a session on a remote host, have the agent write a Word file
   (or copy one into the workspace) and print its name, such as `report.docx`. Attach
   and Cmd-click it.
2. In Word, type a character and press Cmd-S.
3. Cmd-click a `.pdf` in the same way, and an `.html` page.
4. Have the agent change `report.docx`, then Cmd-click it again.
5. In a terminal: `ls -l "$TMPDIR/tidepool-open/ALIAS"/*/` and
   `tidepool open --print -- ALIAS WORKSPACE report.docx`.

Expect:
- (1) Word opens `report.docx` within a few seconds.
- (2) Word says the file is read-only or asks for a new name. Nothing changes on the
  host.
- (3) The PDF opens in Preview and the page in the browser. The page's images and
  styles may be missing; that is a known limit.
- (4) Record what Word does with the second click: it shows the new contents, or keeps
  the old window.
- (5) Each copy is listed as `-r--r--r--` under a 16-hex folder. `--print` prints three
  lines: an `ssh ... ALIAS '/bin/sh -c ...'` line, `copy to /var/folders/.../tidepool-open/ALIAS/.../report.docx`
  and `/usr/bin/open ...`.

If not: report the notification's text and the output of step 5.

**F5. Failures are reported and open nothing.** Source: `16.M2`. Run:

1. Cmd-click a document name that does not exist on the host (have the agent print
   `missing.docx`).
2. In a terminal, put `[open]` with `max_document_mb = 1` in a copy of the config:
   `cp ~/.sandy/tidepool.conf /tmp/tp.conf && printf '\n[open]\nmax_document_mb = 1\n' >> /tmp/tp.conf`.
   Then run `tidepool open --config /tmp/tp.conf -- ALIAS WORKSPACE BIG.pdf` for a PDF
   over 1 MB on that host.
3. With Wi-Fi off, Cmd-click a document in a remote tab.
4. If one of your remote hosts is a Mac, repeat F4 step 1 in a tab for that host.

Expect:
- (1) A notification "tidepool open failed" with `ALIAS:.../missing.docx: no such
  file`. No app opens.
- (2) Exit status 1 and `tidepool: open: ALIAS:...BIG.pdf is larger than 1 MB, the
  limit ([open] max_document_mb in tidepool.conf)`. Nothing opens.
- (3) Within about 20 seconds, a notification that ssh could not reach the host.
- (4) The document opens, which shows that the script works with macOS's `sh`, `wc` and
  `tr`.

If not: report the notification text, or run the clicked command with `--print` and
report it.

Both checks get rows `| F4 | |` and `| F5 | |` after `| F3 | |` in the results table.
The "Side effects" paragraph gains: "F4 and F5 write copies only under
`$TMPDIR/tidepool-open` on the Mac; they change nothing on the hosts."

## 7. Verification

```sh
cd /home/sandy/dev/tidepool
make check                                          # whole suite, must be OK
python3 -m unittest -v tests.test_remote_document tests.test_openfile tests.test_container_path_open tests.test_docs
git diff --stat build | cat                         # only the files of section 3
git diff build -- tests/test_openfile.py            # only the two replaced tests (and run_open's optional fake-ssh support, if any)
git diff build -- tests/test_docs.py                # count, REQUIRED, comment only
git diff build -- docs/DESIGN.md | grep -n '^[-+]| D'   # empty: section 2 untouched
git diff build -- tests/fixtures tests/fakes        # empty
grep -n 'urlopen\|socket\|/usr/bin/open' tests/test_remote_document.py   # /usr/bin/open only in expected strings, never executed
```

A hand run of `--print` (nothing is contacted or written):

```sh
d=$(mktemp -d); printf '[host host-b]\n' > "$d/t.conf"; mkdir -p "$d/tmp"
TMPDIR="$d/tmp" python3 -m tidepool open --config "$d/t.conf" --print -- host-b /home/user/dev/p "docs/it's a.docx:3"
# expect three lines:
#   1. /usr/bin/ssh -n -T -o BatchMode=yes ... -o ClearAllForwardings=yes host-b '...'
#      (python3 -c 'import shlex,sys; print(shlex.split(shlex.split(sys.argv[1])[-1]))' "LINE1"
#       gives ['/bin/sh', '-c', SCRIPT, 'tidepool-copy', "/home/user/dev/p/docs/it's a.docx", '100000000'])
#   2. copy to '<d>/tmp/tidepool-open/host-b/<16 hex>/it'"'"'s a.docx'
#   3. /usr/bin/open followed by the same quoted path
ls -A "$d/tmp"        # expect: nothing
rm -rf "$d"
```

The verifier should also run the remote script by hand under `dash` (`sh` here) and
`bash`, as in section 2, with the printed command's `sh -c` part. They should then read
`README.md`, `docs/DESIGN.md` 3, 3.2 and 3.7, and `docs/MAC-CHECKS.md` F4 and F5
against section 8.

## 8. Documentation changes

- **DESIGN 3 (code layout):** "Step 16 adds `remotedoc.py` (copying a remote document
  for `tidepool open`)."
- **DESIGN 3.2:** after the `activity_poll` paragraph, add: "`[open]` (step 16, D33)
  accepts `max_document_mb`: the largest document, in megabytes of 1,000,000 bytes,
  that `tidepool open` copies from a remote host. A whole number from 1 to 1024; default
  100. Anything else, or another key in `[open]`, is a configuration error, exit 2."
  Also add `[open]` to the sentence listing where tidepool's sections are described.
- **DESIGN 3.7:**
  - In **Documents**, replace "A document on a remote host also goes to VS Code, since
    the file is not on the Mac." with "A document on a remote host is copied to the
    Mac and the copy is opened the same way (below)."
  - Add a bullet, **Remote documents** (step 16, D33), with the rules of 4.1 and 5:
    - when it applies;
    - the `ssh` options and the remote command with the path as `$1`;
    - the header line and exact byte count;
    - the remote checks and their exit codes;
    - the limit (before and during);
    - the 300 s limit;
    - the destination, the 0700 folders and the ownership check;
    - temporary file, 0444 and rename;
    - removal of the temporary file and of any copy at the destination on failure;
    - clean-up of entries older than a day;
    - `/usr/bin/open COPY`;
    - the three `--print` lines;
    - the messages of 4.4;
    - the limits: edits are not synced back, a page's assets are not copied, no
      progress is shown, and a POSIX-like login shell is needed on the host (as for
      `sandy = PATH`).
  - In "Exit status", note that copy failures are 1.
- **README, "Configure":** a bullet:
  "`max_document_mb`, in `[open]`: the largest document (in MB) that a Cmd-click copies
  from a remote host (default 100; 1 to 1024)". Add an `ini` example:

  ```ini
  [open]
  max_document_mb = 200
  ```
- **README, "Open files in VS Code":** replace "and so does a document on a remote host,
  since the file is not on the Mac" with a description of remote documents:
  - the document is copied from the host into `$TMPDIR/tidepool-open` on the Mac, as a
    read-only copy, and opened in its default app;
  - edits are not saved back, and the app warns because the copy is read-only;
  - copies older than a day are removed;
  - the size limit;
  - a web page's images and styles are not copied;
  - the copy takes a moment for large files and shows nothing meanwhile.

  Add a `sh` example:
  `tidepool open --print -- host-a /home/user/dev/project docs/report.docx`.
  Add the new failure reasons to the notification sentence ("the file isn't there, it is
  too large, the host can't be reached, ...").
- **`docs/MAC-CHECKS.md`:** section 6.4.
- **`tidepool/openfile.py` docstring:** "A document on a remote host is copied to the
  Mac first (`tidepool.remotedoc`) and the copy opened the same way."

## 9. Deviations

- **ssh options differ from gather's.** They are `-n -T -o BatchMode=yes` as in
  gather, plus `ConnectTimeout=15`, `ServerAliveInterval=15` and
  `ServerAliveCountMax=3` (as attach and start use) and `ClearAllForwardings=yes`. The
  first three make a dead host fail within about 15 to 45 seconds rather than at the
  300 s limit. The last stops a configured `LocalForward` from clashing with a running
  session's (section 2). The brief asks for "the way tidepool already runs SSH": `ssh`
  found on `PATH`, `BatchMode` and no terminal all hold.
- **A header line and a fixed remote script**, rather than a bare `cat`. A bare `cat`
  cannot tell a missing file from a folder, cannot check the size first, and would
  silently pass a shell banner into the copy. The brief leaves the transfer to the
  planner. This is the choice, and section 2 gives the reasons.
- **The time limit is a constant (300 s), not a config key.** The brief asks only for
  "a time limit". The existing `[tidepool] timeout` (default 10 s) is for a short
  `--print-state` answer and would cut off ordinary documents. A key can be added later
  if Dan needs one.
- **The size unit is the decimal megabyte (1,000,000 bytes)**, as Finder shows sizes.
  **The range is 1 to 1024**, so a slip cannot copy many gigabytes into the temporary
  folder. The brief says "integer, default around 100, validated".
- **A failure also removes an earlier copy at the destination** (5.2 step 7). The brief
  says a failure leaves "no file at the final destination". This keeps that true even
  when an earlier click had made a copy, so a leftover copy is never mistaken for the
  current file.
- **The copies' folder is checked to be the user's own** (not a symbolic link, owned by
  this user) because the fallback `/tmp` is shared. The brief says "per-user temporary
  directory".
- `docs/DESIGN.md` 3, 3.2 and 3.7 change as the brief asks. Nothing in section 2
  changes.

## 10. Out of scope

- Syncing edits back, watching the copy, or locking the remote file (D33: view only).
- Copying a page's assets (images, CSS) or a document's linked files.
- A progress indicator or a "copying" notification.
- Opening remote folders, or remote files outside `DOCUMENT_EXTENSIONS`, other than in
  VS Code as today.
- Changing the local-host document path, URLs, the profiles or the iTerm2 script.
- A configurable copy time limit, or a configurable clean-up age.

## Orchestrator additions (2026-12-13)

Deviations made while implementing, approved by the orchestrator:

- `prepare_folder(root, dest, label=None)` takes an optional third argument, so its
  write errors can name `ALIAS:PATH` as section 4.4 requires. Without it the function
  has no alias or path to name.
- `remove_old_copies` counts only the entries it removes one level below the alias
  folders (HASH folders and strays). Alias folders it empties are not counted.
- `test_awkward_names` calls `copy_document` in-process instead of going through the
  click cleaner, which strips backticks and quotes. The argv and no-`PWNED` checks are
  as in row 3.
- `test_banner_before_header` asserts the full escaped first bytes
  (`Welcome\ntidepool-copy 3\nabc`), not the abbreviated text of row 11.

Test gaps closed after verification (tests only; code unchanged), approved by the
orchestrator:

1. `FailTest.test_timeout` and `FailTest.test_unreachable` now put a stale earlier copy
   at DEST first, and assert DEST is gone and the HASH folder is empty afterwards
   (rows 7 and 8).
2. `FailTest.test_root_checked_before_cleanup`: the root is a symbolic link to a folder
   holding an old copy (mtime 3 days back); the click fails with "is not a folder of
   yours" and the old file survives. It fails when the `_make_root` and
   `remove_old_copies` calls in `copy_document` are swapped (checked, then restored).
3. Row 17: `PrintTest.test_print_path_with_space` added as its own test.
