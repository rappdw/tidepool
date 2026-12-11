#!/bin/bash
# tidepool installer. Usage:
#   curl -fsSL https://raw.githubusercontent.com/rappdw/tidepool/main/install.sh | bash
#   TIDEPOOL_LOCAL_INSTALL=. bash install.sh          (from a clone)
# Settings are environment variables: TIDEPOOL_INSTALL_DIR, TIDEPOOL_PYTHON,
# TIDEPOOL_REF, TIDEPOOL_LOCAL_INSTALL (docs/DESIGN.md 3.6).
#
# Safe to pipe: the top level holds only comments and functions, and the last
# line calls main, so a download cut short runs nothing. bash 3.2 syntax only.

say() {
  printf 'tidepool: %s\n' "$*"
}

warn() {
  printf 'tidepool: warning: %s\n' "$*" >&2
}

die() {
  _code=$1
  shift
  printf 'tidepool: error: %s\n' "$*" >&2
  exit "$_code"
}

cleanup() {
  if [ -n "${TMP:-}" ]; then
    rm -rf "$TMP"
  fi
}

has_newline() {
  _nl=$(printf '\nx')
  _nl=${_nl%x}
  case $1 in
    *"$_nl"*) return 0 ;;
  esac
  return 1
}

# Q(x): x in sh single quotes, each ' written '\''.
shquote() {
  printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"
}

# Version string D+.D+[.D+] only; sets V_MAJOR and V_MINOR.
parse_version() {
  case $1 in
    ''|.*|*.|*..*|*[!0-9.]*) return 1 ;;
    *.*) ;;
    *) return 1 ;;
  esac
  V_MAJOR=${1%%.*}
  _rest=${1#*.}
  V_MINOR=${_rest%%.*}
  case $_rest in
    *.*)
      _last=${_rest#*.}
      case $_last in
        *.*) return 1 ;;
      esac
      ;;
  esac
  return 0
}

check_settings() {
  case ${HOME:-} in
    /*) ;;
    *) die 1 "HOME is not an absolute path" ;;
  esac
  has_newline "$HOME" && die 1 "HOME contains a newline"

  INSTALL_DIR=${TIDEPOOL_INSTALL_DIR:-$HOME/.local/bin}
  case $INSTALL_DIR in
    /*) ;;
    *) die 1 "TIDEPOOL_INSTALL_DIR must be an absolute path" ;;
  esac
  has_newline "$INSTALL_DIR" && die 1 "TIDEPOOL_INSTALL_DIR contains a newline"

  REF=${TIDEPOOL_REF:-}
  LOCAL=${TIDEPOOL_LOCAL_INSTALL:-}
  if [ -n "$LOCAL" ] && [ -n "$REF" ]; then
    die 1 "set TIDEPOOL_LOCAL_INSTALL or TIDEPOOL_REF, not both"
  fi
  if [ -n "$LOCAL" ]; then
    has_newline "$LOCAL" && die 1 "TIDEPOOL_LOCAL_INSTALL contains a newline"
  fi
  if [ -z "$REF" ]; then
    REF=main
  fi
  case $REF in
    -*|/*|*..*) die 1 "TIDEPOOL_REF must be a branch, tag or commit name" ;;
    *[!abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._/-]*)
      die 1 "TIDEPOOL_REF must be a branch, tag or commit name" ;;
  esac
}

# Sets PY (absolute path as found on PATH) and PY_VERSION.
check_python() {
  _want=${TIDEPOOL_PYTHON:-python3}
  _found=$(command -v "$_want" 2>/dev/null </dev/null)
  case $_found in
    */*) ;;
    *)
      die 1 "$_want not found; tidepool needs Python 3.9 or later. On a Mac, install the Command Line Tools: xcode-select --install"
      ;;
  esac
  case $_found in
    /*) PY=$_found ;;
    *)
      _dir=${_found%/*}
      _dir=$(cd "$_dir" 2>/dev/null && pwd) || die 1 "$_want not found; tidepool needs Python 3.9 or later. On a Mac, install the Command Line Tools: xcode-select --install"
      PY=$_dir/${_found##*/}
      ;;
  esac
  has_newline "$PY" && die 1 "TIDEPOOL_PYTHON contains a newline"

  PY_VERSION=$("$PY" -c 'import sys; print("%d.%d.%d" % tuple(sys.version_info[:3]))' </dev/null 2>"$TMP/py.err")
  _rc=$?
  if [ "$_rc" -ne 0 ]; then
    printf 'tidepool: error: %s did not run (exit %s); on a Mac, install the Command Line Tools: xcode-select --install\n' "$PY" "$_rc" >&2
    cat "$TMP/py.err" >&2
    exit 1
  fi
  parse_version "$PY_VERSION" || die 1 "$PY did not report its version"
  if [ "$V_MAJOR" -lt 3 ] || { [ "$V_MAJOR" -eq 3 ] && [ "$V_MINOR" -lt 9 ]; }; then
    die 1 "tidepool needs Python 3.9 or later; $PY is $PY_VERSION. Install a newer python3, or set TIDEPOOL_PYTHON to one"
  fi
}

# Sets UPDATING=1 when BIN is a launcher this installer wrote.
check_target() {
  UPDATING=0
  if [ -L "$BIN" ] || [ -e "$BIN" ]; then
    if [ -f "$BIN" ] && [ ! -L "$BIN" ] && [ "$(sed -n 2p "$BIN" </dev/null)" = "$MARK" ]; then
      UPDATING=1
    else
      die 1 "$BIN exists and was not written by this installer; move it away, or set TIDEPOOL_INSTALL_DIR"
    fi
  fi
}

# Sets SRC to a folder holding tidepool/. Downloads into $TMP when needed.
fetch_source() {
  if [ -n "$LOCAL" ]; then
    if [ ! -d "$LOCAL" ]; then
      die 1 "TIDEPOOL_LOCAL_INSTALL: $LOCAL is not a folder"
    fi
    SRC=$(cd "$LOCAL" && pwd) || die 1 "TIDEPOOL_LOCAL_INSTALL: $LOCAL is not a folder"
    has_newline "$SRC" && die 1 "TIDEPOOL_LOCAL_INSTALL contains a newline"
    SRC_NAME=$SRC
    return 0
  fi
  command -v curl >/dev/null 2>&1 </dev/null || die 1 "curl not found"
  curl -fsSL -o "$TMP/source.tar.gz" "$URL" </dev/null
  _rc=$?
  if [ "$_rc" -ne 0 ]; then
    die 1 "could not download $URL (curl exit $_rc)"
  fi
  mkdir "$TMP/unpack" || die 1 "could not write $TMP/unpack"
  tar -xzf "$TMP/source.tar.gz" -C "$TMP/unpack" </dev/null || die 1 "could not unpack $URL"
  _top=$(find "$TMP/unpack" -mindepth 1 -maxdepth 1 </dev/null)
  [ -n "$_top" ] || die 1 "could not unpack $URL"
  has_newline "$_top" && die 1 "could not unpack $URL"
  [ -d "$_top" ] && [ ! -L "$_top" ] || die 1 "could not unpack $URL"
  SRC=$_top
  SRC_NAME=$URL
}

check_source() {
  for _f in cli.py __init__.py iterm_tabs.py; do
    if [ ! -f "$SRC/tidepool/$_f" ]; then
      die 1 "$SRC_NAME is not a tidepool source (no tidepool/$_f)"
    fi
  done
}

# Copy the package to $TMP/stage/lib and prove it runs with $PY.
stage_package() {
  STAGE=$TMP/stage/lib
  mkdir -p "$STAGE" || die 1 "could not write $STAGE"
  cp -R "$SRC/tidepool" "$STAGE/tidepool" </dev/null || die 1 "could not write $STAGE/tidepool"
  find "$STAGE" -name __pycache__ -type d -prune -exec rm -rf {} \; </dev/null
  find "$STAGE" -name '*.pyc' -exec rm -f {} \; </dev/null
  find "$STAGE" -type d -exec chmod 755 {} \; </dev/null
  find "$STAGE" -type f -exec chmod 644 {} \; </dev/null
  _out=$("$PY" -I -B -c "$PYCODE" "$STAGE" --version </dev/null 2>&1)
  _rc=$?
  case $_out in
    "tidepool "[0-9]*) _good=1 ;;
    *) _good=0 ;;
  esac
  if [ "$_rc" -ne 0 ] || [ "$_good" -ne 1 ]; then
    printf 'tidepool: error: the new tidepool did not run with %s; nothing was changed\n' "$PY" >&2
    printf '%s\n' "$_out" >&2
    exit 1
  fi
  STAGE_VERSION=${_out#tidepool }
}

# Sets BUILD to the source's short commit when it is known and is not the
# release commit (the tag vVERSION); empty otherwise. A download's commit is
# the comment GitHub's archive carries in its pax header; a local source's is
# git's HEAD (with .dirty for uncommitted changes), when git is there.
find_build() {
  BUILD=
  _sha=
  _rel=
  _dirty=
  if [ -n "$LOCAL" ]; then
    command -v git >/dev/null 2>&1 </dev/null || return 0
    _top=$(git -C "$SRC" rev-parse --show-toplevel 2>/dev/null </dev/null) || return 0
    [ "$_top" = "$(cd "$SRC" && pwd -P)" ] || return 0
    _sha=$(git -C "$SRC" rev-parse --verify -q HEAD 2>/dev/null </dev/null) || return 0
    _rel=$(git -C "$SRC" rev-parse --verify -q "v$STAGE_VERSION^{commit}" 2>/dev/null </dev/null)
    git -C "$SRC" diff --quiet HEAD -- 2>/dev/null </dev/null || _dirty=.dirty
  else
    [ "$REF" = "v$STAGE_VERSION" ] && return 0
    _sha=$("$PY" -I -B -c "$TARCOMMIT" "$TMP/source.tar.gz" </dev/null 2>/dev/null)
  fi
  case $_sha in
    ''|*[!0123456789abcdef]*) return 0 ;;
  esac
  [ "${#_sha}" -eq 40 ] || return 0
  if [ -z "$LOCAL" ]; then
    _rel=$(curl -fsS --max-time 10 -H 'Accept: application/vnd.github.sha' \
      "$API/commits/v$STAGE_VERSION" </dev/null 2>/dev/null)
  fi
  if [ "$_sha" = "$_rel" ] && [ -z "$_dirty" ]; then
    return 0
  fi
  BUILD=${_sha%"${_sha#???????}"}$_dirty
  printf '%s\n' "$BUILD" >"$STAGE/tidepool/_build" || die 1 "could not write $STAGE/tidepool/_build"
  chmod 644 "$STAGE/tidepool/_build"
}

swap_package() {
  _share=$HOME/.local/share/tidepool
  mkdir -p "$_share" || die 1 "could not write $_share"
  rm -rf "$_share"/.lib-new.* "$_share"/.lib-old.*
  cp -R "$STAGE" "$_share/.lib-new.$$" </dev/null || die 1 "could not write $_share/lib"
  if [ -e "$_share/lib" ]; then
    mv "$_share/lib" "$_share/.lib-old.$$" || die 1 "could not write $_share/lib"
  fi
  if ! mv "$_share/.lib-new.$$" "$_share/lib"; then
    if [ -e "$_share/.lib-old.$$" ]; then
      mv "$_share/.lib-old.$$" "$_share/lib"
    fi
    die 1 "could not write $_share/lib"
  fi
  rm -rf "$_share/.lib-old.$$"
  LIB=$_share/lib
}

write_launcher() {
  mkdir -p "$INSTALL_DIR" || die 1 "could not write $INSTALL_DIR"
  _tmpbin=$INSTALL_DIR/.tidepool.$$.tmp
  {
    printf '%s\n' '#!/bin/sh'
    printf '%s\n' "$MARK"
    printf 'exec %s -I -c %s %s "$@"\n' "$(shquote "$PY")" "$(shquote "$PYCODE")" "$(shquote "$LIB")"
  } >"$_tmpbin" || die 1 "could not write $_tmpbin"
  chmod 755 "$_tmpbin" || die 1 "could not write $_tmpbin"
  mv -f "$_tmpbin" "$BIN" || die 1 "could not write $BIN"
}

install_iterm_script() {
  _iterm="$HOME/Library/Application Support/iTerm2"
  if [ ! -d "$_iterm" ]; then
    say "iTerm2 not found (no $_iterm); the iTerm2 script was not installed. Start iTerm2 once, then run the installer again"
    return 0
  fi
  _dir=$_iterm/Scripts/AutoLaunch
  _target=$_dir/tidepool_tabs.py
  _from=$STAGE/tidepool/iterm_tabs.py
  _existed=0
  [ -e "$_target" ] && _existed=1
  if [ "$_existed" -eq 1 ] && cmp -s "$_from" "$_target" </dev/null; then
    say "the iTerm2 script at $_target is up to date"
  else
    mkdir -p "$_dir" || die 1 "could not write $_dir"
    _tmpscript=$_dir/.tidepool_tabs.py.$$.tmp
    cp "$_from" "$_tmpscript" </dev/null || die 1 "could not write $_tmpscript"
    chmod 644 "$_tmpscript" || die 1 "could not write $_tmpscript"
    mv -f "$_tmpscript" "$_target" || die 1 "could not write $_target"
    if [ "$_existed" -eq 1 ]; then
      say "updated the iTerm2 script at $_target; restart it (Scripts > AutoLaunch in iTerm2, or restart iTerm2)"
    else
      say "installed the iTerm2 script at $_target; start it from Scripts > AutoLaunch in iTerm2, or restart iTerm2"
    fi
  fi
  if [ -e "$_iterm/Scripts/tidepool_tabs.py" ]; then
    warn "an older copy of the iTerm2 script is at $_iterm/Scripts/tidepool_tabs.py; remove it (two copies clash over tidepool_refresh())"
  fi
}

main() {
  set -u
  TMP=
  trap cleanup EXIT
  trap 'cleanup; exit 130' INT TERM

  if [ "$#" -ne 0 ]; then
    die 2 "install.sh takes no arguments; its settings are environment variables (see the README)"
  fi
  check_settings

  BASE=https://github.com/rappdw/tidepool
  URL=$BASE/archive/$REF.tar.gz
  MARK='# tidepool launcher, written by tidepool'"'"'s install.sh; replaced on update.'
  PYCODE='import sys; sys.path.insert(0, sys.argv.pop(1)); from tidepool.cli import main; raise SystemExit(main())'
  BIN=$INSTALL_DIR/tidepool
  API=https://api.github.com/repos/rappdw/tidepool
  TARCOMMIT='import sys, tarfile; print(tarfile.open(sys.argv[1]).pax_headers.get("comment", ""))'

  TMP=$(mktemp -d "${TMPDIR:-/tmp}/tidepool-install.XXXXXX") || die 1 "could not write a temporary folder under ${TMPDIR:-/tmp}"

  if [ -n "$LOCAL" ]; then
    if [ -d "$LOCAL" ]; then
      say "installing from $(cd "$LOCAL" && pwd)"
    else
      say "installing from $LOCAL"
    fi
  else
    say "installing from $URL"
  fi

  check_python
  say "using Python $PY_VERSION at $PY"
  check_target
  fetch_source
  check_source
  stage_package
  find_build

  swap_package
  write_launcher

  _out=$("$BIN" --version </dev/null 2>&1) || die 1 "the installed $BIN did not run"
  if [ "$UPDATING" -eq 1 ]; then
    say "updated tidepool ${_out#tidepool } at $BIN"
  else
    say "installed tidepool ${_out#tidepool } at $BIN"
  fi

  install_iterm_script

  case ":${PATH:-}:" in
    *":$INSTALL_DIR:"*) ;;
    *)
      say "note: $INSTALL_DIR is not on your PATH; add this line to your shell's start-up file (~/.zshrc for zsh): export PATH=\"$INSTALL_DIR:\$PATH\""
      ;;
  esac
  _other=$(command -v tidepool 2>/dev/null </dev/null)
  if [ -n "$_other" ] && [ "$_other" != "$BIN" ] && ! [ "$_other" -ef "$BIN" ]; then
    warn "another tidepool comes first on your PATH: $_other"
  fi

  _conf=${SANDY_HOME:-$HOME/.sandy}/tidepool.conf
  if [ -e "$_conf" ]; then
    say "config: $_conf exists; left as it is"
  else
    say "next: put your hosts in $_conf (how: $BASE/blob/$REF/README.md#configure)"
  fi
  say "next: run tidepool iterm once, so the iTerm2 profiles and the refresh key use this command"
  return 0
}

main "$@"
