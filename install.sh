#!/bin/sh
# Thin launcher for Linux, the Steam Deck and macOS. It holds no install step: it finds (or sets up) a Python with the
# pinned modules and starts scripts/install_dlc.py, which does everything (check, install, verify, restore, extras).
# Without arguments the guided mode starts (install_dlc.py --wizard); any argument is passed on as it is, e.g.
#   ./install.sh --game "$HOME/.local/share/Steam/steamapps/common/Tomb Raider Underworld" --verify
# The first word picks another front end:
#   ./install.sh check [--game G] [--dlc D] [--json] [--lang de]   setup check (scripts/tru_setup.py, read only; needs
#                                                                   only a Python 3.8+ without modules, no venv)
#   ./install.sh gui [--lang de] [--theme dark]                     the window (scripts/tru_setup_gui.py, Tk)
#   ./install.sh build-copy --game G --dlc D --kit K --out O        build for another machine: the game folder is only
#                                                                   read, O/COPY_TO_GAME.txt lists what to copy
# macOS has no Windows game to run: it builds only (build-copy from a copy of the game files).
#
# Python: the system python3 when it is 3.12 - 3.14 and can make a venv, else uv (pinned version, SHA-256 checked)
# installs a private CPython 3.13 (SteamOS and Debian without python3-venv take this path). The modules go into a
# private venv under ${XDG_DATA_HOME:-~/.local/share}/trudlcport (or $TRU_INSTALLER_HOME), from
# scripts/requirements-installer.txt with --require-hashes. No root, nothing system-wide. $TRU_PYTHON names a Python.
set -eu
ROOT=$(cd "$(dirname "$0")" && pwd)
WORK=${TRU_INSTALLER_HOME:-${XDG_DATA_HOME:-$HOME/.local/share}/trudlcport}
REQ=$ROOT/scripts/requirements-installer.txt
UV_VERSION=0.13.10
UV_PYTHON=3.13
OS=$(uname -s)
case $OS:$(uname -m) in
    Linux:x86_64|Linux:amd64) UV_ASSET=uv-x86_64-unknown-linux-gnu.tar.gz; UV_SHA=bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c ;;
    Linux:aarch64|Linux:arm64) UV_ASSET=uv-aarch64-unknown-linux-gnu.tar.gz; UV_SHA=14590f644805a6234ffe071154340669e38137f38e60aa9629690119704107d2 ;;
    # TODO: pin the SHA-256 of the two macOS assets from the uv 0.13.10 release (its .sha256 files); until then the
    # launcher refuses the uv download on macOS and asks for a Python 3.12 - 3.14 (python.org or Homebrew).
    Darwin:arm64|Darwin:aarch64) UV_ASSET=uv-aarch64-apple-darwin.tar.gz; UV_SHA= ;;
    Darwin:x86_64) UV_ASSET=uv-x86_64-apple-darwin.tar.gz; UV_SHA= ;;
    *) UV_ASSET=; UV_SHA= ;;
esac

sha256_of() {   # sha256sum (Linux) or shasum -a 256 (macOS)
    if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1
    else shasum -a 256 "$1" | cut -d' ' -f1; fi
}

py_ok() {   # a Python 3.12 - 3.14
    "$@" -c 'import sys; sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 14) else 1)' 2>/dev/null
}

py_any() {   # a Python 3.8+ (enough for the read-only setup check: standard library only)
    "$@" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 8) else 1)' 2>/dev/null
}

get_uv() {
    dir=$WORK/uv-$UV_VERSION
    if [ -x "$dir/uv" ]; then echo "$dir/uv"; return; fi
    [ -n "$UV_ASSET" ] || { echo "No uv build for $OS $(uname -m): install Python 3.12 - 3.14 with venv and start again" >&2; exit 1; }
    [ -n "$UV_SHA" ] || { echo "No pinned SHA-256 for $UV_ASSET yet: install Python 3.12 - 3.14 (python.org or Homebrew) and start again" >&2; exit 1; }
    mkdir -p "$dir"
    url=https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_ASSET
    echo "Downloading uv $UV_VERSION ($url)" >&2
    if command -v curl >/dev/null 2>&1; then curl -fsSL -o "$dir/uv.tar.gz" "$url"
    else wget -q -O "$dir/uv.tar.gz" "$url"; fi
    sha=$(sha256_of "$dir/uv.tar.gz")
    if [ "$sha" != "$UV_SHA" ]; then echo "uv download has SHA-256 $sha, expected $UV_SHA: not used" >&2; exit 1; fi
    tar -xzf "$dir/uv.tar.gz" -C "$dir" --strip-components=1
    echo "$dir/uv"
}

# the read-only setup check needs no modules: any Python 3.8+ (the venv one when it is there)
if [ "${1:-}" = check ]; then
    shift
    for c in ${TRU_PYTHON:-} python3.13 python3.12 python3.14 python3; do
        if command -v "$c" >/dev/null 2>&1 && py_any "$c"; then exec "$c" -I "$ROOT/scripts/tru_setup.py" check "$@"; fi
    done
    echo "No Python 3.8+ found: install python3 and start again" >&2; exit 1
fi

# one venv per requirements file content: a changed pin makes a new venv, an old one is left alone
stamp=$(sha256_of "$REQ" | cut -c1-12)
VENV=$WORK/venv-$stamp

venv_ok() {   # the marker alone is not enough: the pinned modules must import (a broken venv is set up again)
    [ -f "$VENV/.trudlcport-ready" ] && [ -x "$VENV/bin/python" ] && "$VENV/bin/python" -I -c 'import bsdiff4, numpy' 2>/dev/null
}

if ! venv_ok; then
    if [ -f "$VENV/.trudlcport-ready" ]; then echo "The venv $VENV lacks its modules (bsdiff4, numpy): setting it up again"; fi
    if [ "${TRU_INSTALLER_NO_SETUP:-}" = 1 ]; then   # tests: stop here instead of setting up (no download)
        echo "TRU_INSTALLER_NO_SETUP=1: the venv is not ready and is not set up now" >&2; exit 3
    fi
    mkdir -p "$WORK"
    base=
    for c in ${TRU_PYTHON:-} python3.13 python3.12 python3.14 python3; do
        if command -v "$c" >/dev/null 2>&1 && py_ok "$c"; then base=$c; break; fi
    done
    ok=
    if [ -n "$base" ]; then
        echo "Python $("$base" -c 'import sys; print(sys.version.split()[0])') found ($base): setting up $VENV"
        if "$base" -m venv "$VENV" 2>/dev/null && "$VENV/bin/python" -m pip install --disable-pip-version-check --no-input \
                --require-hashes -r "$REQ"; then ok=1; fi
    fi
    if [ -z "$ok" ]; then
        echo "No usable Python 3.12 - 3.14 with venv: uv sets up a private Python $UV_PYTHON"
        uv=$(get_uv)
        export UV_PYTHON_INSTALL_DIR="$WORK/python"
        "$uv" python install --no-bin --no-registry "$UV_PYTHON"   # no shim in ~/.local/bin, no registry entry
        "$uv" venv --allow-existing --python "$UV_PYTHON" "$VENV"
        "$uv" pip install --python "$VENV/bin/python" --require-hashes -r "$REQ"
    fi
    echo "$stamp" > "$VENV/.trudlcport-ready"
    venv_ok || { echo "The venv $VENV was set up but bsdiff4 / numpy do not import: see the pip output above" >&2; exit 1; }
fi
case ${1:-} in
    gui) shift; exec "$VENV/bin/python" -I "$ROOT/scripts/tru_setup_gui.py" "$@" ;;
    build-copy) exec "$VENV/bin/python" -I "$ROOT/scripts/tru_setup.py" "$@" ;;
esac
[ $# -eq 0 ] && set -- --wizard
exec "$VENV/bin/python" -I "$ROOT/scripts/install_dlc.py" "$@"
