#!/bin/sh
# PlumbDoctor one-line installer for macOS and Linux.
#
#   curl -fsSL https://raw.githubusercontent.com/plumbnote/plumbdoctor/main/install.sh | sh
#
# Installs the CLI and the desktop app with pipx when available, then uv, then a
# private venv. It never uses sudo, never edits your shell startup files, and
# never executes a downloaded binary. Overrides: PLUMBDOCTOR_REF (branch or tag,
# default v1.3.0), PLUMBDOCTOR_PYTHON, PLUMBDOCTOR_INSTALL_DIR, PLUMBDOCTOR_BIN_DIR,
# PLUMBDOCTOR_SOURCE, PLUMBDOCTOR_ARCHIVE_URL, PLUMBDOCTOR_METHOD
# (auto|pipx|uv|venv). PLUMBDOCTOR_INSTALL_DRY_RUN=1 prints the plan only.
set -eu

REPO="${PLUMBDOCTOR_REPO:-plumbnote/plumbdoctor}"
REF="${PLUMBDOCTOR_REF:-v1.3.0}"
ASSET_URL="${PLUMBDOCTOR_ARCHIVE_URL:-https://github.com/${REPO}/archive/${REF}.tar.gz}"
SOURCE="${PLUMBDOCTOR_SOURCE:-}"
DRY_RUN="${PLUMBDOCTOR_INSTALL_DRY_RUN:-0}"
METHOD="${PLUMBDOCTOR_METHOD:-auto}"
DONE="Done. First run: plumbdoctor demo   (desktop app: plumbdoctor-gui)"
case "$METHOD" in
    auto|pipx|uv|venv) ;;
    *) echo 'plumbdoctor install: PLUMBDOCTOR_METHOD must be auto, pipx, uv or venv' >&2; exit 1 ;;
esac

say() {
    printf '%s\n' "$*"
}

die() {
    printf 'plumbdoctor install: %s\n' "$*" >&2
    exit 1
}

run() {
    if [ "$DRY_RUN" = "1" ]; then
        say "dry-run: $*"
        return 0
    fi
    "$@"
}

if [ -n "$SOURCE" ]; then
    SPEC="$SOURCE"
    say "Source: $SPEC"
else
    SPEC="plumbdoctor[gui] @ $ASSET_URL"
    say "Source: $ASSET_URL"
fi

if [ "$METHOD" = "pipx" ] && ! command -v pipx >/dev/null 2>&1; then
    die "PLUMBDOCTOR_METHOD=pipx but pipx is not installed"
fi
if [ "$METHOD" = "uv" ] && ! command -v uv >/dev/null 2>&1; then
    die "PLUMBDOCTOR_METHOD=uv but uv is not installed"
fi

if { [ "$METHOD" = "auto" ] || [ "$METHOD" = "pipx" ]; } && command -v pipx >/dev/null 2>&1; then
    say "Installing PlumbDoctor with pipx..."
    run pipx install --force "$SPEC"
    say "$DONE"
    exit 0
fi

if { [ "$METHOD" = "auto" ] || [ "$METHOD" = "uv" ]; } && command -v uv >/dev/null 2>&1; then
    say "Installing PlumbDoctor with uv tool..."
    run uv tool install --force "$SPEC"
    say "$DONE"
    exit 0
fi

PYTHON="${PLUMBDOCTOR_PYTHON:-}"
if [ -z "$PYTHON" ]; then
    for candidate in python3 python; do
        if command -v "$candidate" >/dev/null 2>&1; then
            PYTHON="$candidate"
            break
        fi
    done
fi
[ -n "$PYTHON" ] || die "Python 3.11 or newer is required (https://www.python.org/downloads/)"
"$PYTHON" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' \
    || die "Python 3.11 or newer is required; found $($PYTHON --version 2>&1)"

BASE="${PLUMBDOCTOR_INSTALL_DIR:-${XDG_DATA_HOME:-$HOME/.local/share}/plumbdoctor}"
VENV="$BASE/venv"
BIN_DIR="${PLUMBDOCTOR_BIN_DIR:-$HOME/.local/bin}"

say "Installing PlumbDoctor into $VENV ..."
run "$PYTHON" -m venv "$VENV"
run "$VENV/bin/python" -m pip install --disable-pip-version-check --upgrade "$SPEC"

if [ "$DRY_RUN" = "1" ]; then
    say "dry-run: write $BIN_DIR/plumbdoctor and $BIN_DIR/plumbdoctor-gui"
else
    mkdir -p "$BIN_DIR"
    cat > "$BIN_DIR/plumbdoctor" <<EOF
#!/bin/sh
exec "$VENV/bin/python" -m plumbdoctor "\$@"
EOF
    cat > "$BIN_DIR/plumbdoctor-gui" <<EOF
#!/bin/sh
exec "$VENV/bin/plumbdoctor-gui" "\$@"
EOF
    chmod 755 "$BIN_DIR/plumbdoctor" "$BIN_DIR/plumbdoctor-gui"
fi

case ":${PATH:-}:" in
    *":$BIN_DIR:"*) ;;
    *) say "Add $BIN_DIR to PATH, then run: plumbdoctor demo" ;;
esac
say "$DONE"
