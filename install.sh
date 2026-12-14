#!/bin/sh
# Thin launcher for Linux and the Steam Deck. It holds no install step: it finds (or sets up) a Python with the pinned
# modules and starts scripts/install_dlc.py, which does everything (check, install, verify, restore, extras). Without
# arguments the guided mode starts (install_dlc.py --wizard); any argument is passed on as it is, e.g.
#   ./install.sh --game "$HOME/.local/share/Steam/steamapps/common/Tomb Raider Underworld" --verify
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
case $(uname -m) in
    x86_64|amd64) UV_ASSET=uv-x86_64-unknown-linux-gnu.tar.gz; UV_SHA=bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c ;;
    aarch64|arm64) UV_ASSET=uv-aarch64-unknown-linux-gnu.tar.gz; UV_SHA=14590f644805a6234ffe071154340669e38137f38e60aa9629690119704107d2 ;;
    *) UV_ASSET=; UV_SHA= ;;
esac

py_ok() {   # a Python 3.12 - 3.14
    "$@" -c 'import sys; sys.exit(0 if (3, 12) <= sys.version_info[:2] <= (3, 14) else 1)' 2>/dev/null
}

get_uv() {
    dir=$WORK/uv-$UV_VERSION
    if [ -x "$dir/uv" ]; then echo "$dir/uv"; return; fi
    [ -n "$UV_ASSET" ] || { echo "No uv build for $(uname -m): install Python 3.12 - 3.14 with venv and start again" >&2; exit 1; }
    mkdir -p "$dir"
    url=https://github.com/astral-sh/uv/releases/download/$UV_VERSION/$UV_ASSET
    echo "Downloading uv $UV_VERSION ($url)" >&2
    if command -v curl >/dev/null 2>&1; then curl -fsSL -o "$dir/uv.tar.gz" "$url"
    else wget -q -O "$dir/uv.tar.gz" "$url"; fi
    sha=$(sha256sum "$dir/uv.tar.gz" | cut -d' ' -f1)
    if [ "$sha" != "$UV_SHA" ]; then echo "uv download has SHA-256 $sha, expected $UV_SHA: not used" >&2; exit 1; fi
    tar -xzf "$dir/uv.tar.gz" -C "$dir" --strip-components=1
    echo "$dir/uv"
}

# one venv per requirements file content: a changed pin makes a new venv, an old one is left alone
stamp=$(sha256sum "$REQ" | cut -c1-12)
VENV=$WORK/venv-$stamp
if [ ! -f "$VENV/.trudlcport-ready" ]; then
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
fi
[ $# -eq 0 ] && set -- --wizard
exec "$VENV/bin/python" -I "$ROOT/scripts/install_dlc.py" "$@"
