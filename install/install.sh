#!/bin/sh
# Ominis-OSINT CLI source installer for Linux and macOS (per-user, no sudo).
#
# Option 1 (main installer): install/install.sh  (or the released setup.exe on Windows)
# Option 2 (pip):            python -m pip install ominis-osint-suite
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/.." && pwd)
REQUIREMENTS="$HERE/requirements.txt"
APP_DIR="${OMINIS_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/ominis-osint}"
BIN_DIR="${OMINIS_BIN_DIR:-${XDG_BIN_HOME:-$HOME/.local/bin}}"
VENV="$APP_DIR/venv"
WRAPPER="$BIN_DIR/ominis"
MIN_VERSION="3.11.5"

usage() {
    cat <<EOF
Usage: install/install.sh [--uninstall] [--help]

Installs the Ominis-OSINT CLI into an isolated Python virtual environment.

  APP_DIR  $APP_DIR
           override with OMINIS_INSTALL_DIR
  BIN_DIR  $BIN_DIR
           override with OMINIS_BIN_DIR
  PYTHON   ${OMINIS_PYTHON:-auto}
           override with OMINIS_PYTHON=/path/to/python3

Requires Python $MIN_VERSION or newer. On Debian/Ubuntu install the venv
module first: sudo apt install python3 python3-venv python3-pip

Update later with: ominis --update   (or: ominis -up)
EOF
}

python_ok() {
    "$1" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11, 5) else 1)' >/dev/null 2>&1
}

find_python() {
    if [ -n "${OMINIS_PYTHON:-}" ]; then
        if [ -x "$OMINIS_PYTHON" ] && python_ok "$OMINIS_PYTHON"; then
            printf '%s\n' "$OMINIS_PYTHON"
            return 0
        fi
        echo "error: OMINIS_PYTHON=$OMINIS_PYTHON is not an executable Python $MIN_VERSION+." >&2
        return 1
    fi
    for candidate in python3.13 python3.12 python3.11 python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            path=$(command -v "$candidate")
            if python_ok "$path"; then
                printf '%s\n' "$path"
                return 0
            fi
        fi
    done
    return 1
}

do_uninstall() {
    if [ -f "$WRAPPER" ] && grep -Fq "$VENV" "$WRAPPER" 2>/dev/null; then
        rm -f "$WRAPPER"
        echo "Removed wrapper $WRAPPER"
    elif [ -e "$WRAPPER" ]; then
        echo "Left $WRAPPER in place (it was not created by this installer)."
    fi
    if [ -d "$APP_DIR" ]; then
        rm -rf "$APP_DIR"
        echo "Removed $APP_DIR"
    fi
    echo "Ominis-OSINT CLI uninstalled. Open a new terminal to refresh PATH."
}

case "${1:-}" in
    --help|-h)
        usage
        exit 0
        ;;
    --uninstall|uninstall)
        do_uninstall
        exit 0
        ;;
    "")
        ;;
    *)
        echo "error: unknown option: $1" >&2
        usage >&2
        exit 2
        ;;
esac

PYTHON=$(find_python || true)
if [ -z "$PYTHON" ]; then
    cat >&2 <<EOF
error: Ominis-OSINT needs Python $MIN_VERSION or newer, but none was found.

Install it first, for example:
  Debian/Ubuntu : sudo apt update && sudo apt install python3 python3-venv python3-pip
  Fedora        : sudo dnf install python3 python3-pip
  Arch Linux    : sudo pacman -S python
  macOS         : brew install python@3.12
EOF
    exit 1
fi
PY_VERSION=$("$PYTHON" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')
echo "Using Python $PY_VERSION: $PYTHON"

if [ ! -f "$REQUIREMENTS" ]; then
    echo "error: missing dependency manifest: $REQUIREMENTS" >&2
    exit 1
fi
mkdir -p "$APP_DIR" "$BIN_DIR"

venv_ok() {
    [ -x "$VENV/bin/python" ] && python_ok "$VENV/bin/python"
}

if ! venv_ok; then
    if [ -d "$VENV" ]; then
        echo "Replacing an existing environment that is older than Python $MIN_VERSION or incomplete..."
        rm -rf "$VENV"
    fi
    echo "Creating isolated Python environment in $VENV ..."
    if ! "$PYTHON" -m venv "$VENV" >/dev/null 2>&1; then
        rm -rf "$VENV" 2>/dev/null || true
        if "$PYTHON" -m venv --without-pip "$VENV" >/dev/null 2>&1 && [ -x "$VENV/bin/python" ]; then
            echo "This Python has no ensurepip; created the environment and will bootstrap pip."
        else
            rm -rf "$VENV" 2>/dev/null || true
            cat >&2 <<EOF
error: could not create a virtual environment.

On Debian/Ubuntu, install the venv module first:
  sudo apt update && sudo apt install python3-venv
Then run this installer again.
EOF
            exit 3
        fi
    fi
fi

if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
    "$VENV/bin/python" -m ensurepip --upgrade >/dev/null 2>&1 || true
fi
if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
    echo "pip is not bundled with this Python; downloading the official get-pip.py bootstrap ..."
    GET_PIP="${TMPDIR:-/tmp}/ominis-get-pip-$$.py"
    rm -f "$GET_PIP"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 --connect-timeout 15 -o "$GET_PIP" https://bootstrap.pypa.io/get-pip.py || true
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$GET_PIP" https://bootstrap.pypa.io/get-pip.py || true
    else
        "$VENV/bin/python" - "$GET_PIP" <<'PYEOF' || true
import sys
import urllib.request
urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", sys.argv[1])
PYEOF
    fi
    if [ -s "$GET_PIP" ]; then
        "$VENV/bin/python" "$GET_PIP" --disable-pip-version-check --no-input || true
    fi
    rm -f "$GET_PIP"
fi
if ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
    cat >&2 <<EOF
error: pip is missing from $VENV and the get-pip bootstrap did not succeed.

Check your network connection, or on Debian/Ubuntu install python3-venv and
python3-pip, delete $VENV and run this installer again.
EOF
    exit 4
fi

echo "Installing hash-pinned dependencies ..."
if ! "$VENV/bin/python" -m pip install --disable-pip-version-check --no-input --require-hashes -r "$REQUIREMENTS"; then
    echo "error: could not install pinned dependencies. Check your network or proxy settings and retry." >&2
    exit 5
fi

SETUP_VERSION=$(sed -n 's/^[[:space:]]*version="\([^"]*\)".*/\1/p' "$ROOT/setup.py" 2>/dev/null | head -n 1 || true)
WHEEL=""
if [ -n "$SETUP_VERSION" ] && [ -f "$ROOT/dist/ominis_osint_suite-${SETUP_VERSION}-py3-none-any.whl" ]; then
    WHEEL="$ROOT/dist/ominis_osint_suite-${SETUP_VERSION}-py3-none-any.whl"
fi
if [ -n "$WHEEL" ]; then
    echo "Installing $(basename "$WHEEL") ..."
    if ! "$VENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --force-reinstall "$WHEEL"; then
        echo "error: could not install the bundled wheel." >&2
        exit 6
    fi
elif [ -f "$ROOT/setup.py" ]; then
    echo "Installing Ominis-OSINT from source ..."
    if ! "$VENV/bin/python" -m pip install --disable-pip-version-check --no-input --no-deps --force-reinstall "$ROOT"; then
        echo "error: could not install Ominis-OSINT from source." >&2
        exit 6
    fi
else
    echo "error: no matching wheel in $ROOT/dist and no setup.py found." >&2
    exit 6
fi

printf '#!/bin/sh\nexec "%s/bin/ominis" "$@"\n' "$VENV" > "$WRAPPER"
chmod +x "$WRAPPER"

case ":${PATH}:" in
    *":$BIN_DIR:"*)
        echo "PATH already includes $BIN_DIR."
        ;;
    *)
        echo ""
        echo "Add $BIN_DIR to your PATH once, for example:"
        echo "  echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> ~/.profile   # bash/sh"
        echo "  echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> ~/.zshrc   # zsh"
        ;;
esac

VERSION=$(cd / && "$VENV/bin/python" -I -c 'import ominis_src; print(ominis_src.__version__)' 2>/dev/null || true)
if [ -z "$VERSION" ]; then
    echo "error: Ominis was installed but could not be imported." >&2
    exit 7
fi
echo "Installed Ominis-OSINT $VERSION in $APP_DIR"
echo "Wrapper: $WRAPPER"
if command -v ominis >/dev/null 2>&1; then
    echo "Run: ominis --version   (update later with: ominis --update)"
else
    echo "Run now: \"$WRAPPER\" --version"
    echo "Then open a new terminal and run: ominis --version  (update later with: ominis --update)"
fi
