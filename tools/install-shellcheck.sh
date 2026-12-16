#!/bin/sh
# install-shellcheck.sh — bootstrap the pinned shellcheck for `gatekit shell`.
#
# Downloads the release named by pins.json (pins.shellcheck; override with
# SHELLCHECK_PIN), installs it as $PREFIX/shellcheck, verifies --version
# matches the pin, and is idempotent (a matching install is left alone).
# Default prefix follows docs/specs/gates.md (Shell): the kit's own bin dir
# (~/.local/share/gatekit/bin); PREFIX overrides for other layouts.
#
# Exit codes: 0 = installed or already matching, 1 = download/install/
# verification failure, 2 = usage/config error (bad pin, no fetcher).
set -eu

SCRIPT_DIR=$(dirname -- "$0")
SCRIPT_DIR=$(cd "$SCRIPT_DIR" && pwd)
PINS_FILE="$SCRIPT_DIR/../pins.json"

PIN="${SHELLCHECK_PIN:-}"
if [ -z "$PIN" ]; then
    if [ ! -f "$PINS_FILE" ]; then
        echo "install-shellcheck: pins.json not found at $PINS_FILE (set SHELLCHECK_PIN)" >&2
        exit 2
    fi
    PIN=$(python3 - "$PINS_FILE" <<'PYEOF'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    pin = json.load(fh)["pins"]["shellcheck"]
if isinstance(pin, dict):
    pin = pin["version"]
print(pin)
PYEOF
    ) || {
        echo "install-shellcheck: cannot read pins.shellcheck from $PINS_FILE" >&2
        exit 2
    }
fi
case "$PIN" in
    v[0-9]*.[0-9]*.[0-9]*) ;;
    *) echo "install-shellcheck: unusable pin '$PIN'" >&2; exit 2 ;;
esac
VERSION=${PIN#v}

PREFIX=${PREFIX:-"$HOME/.local/share/gatekit/bin"}
DEST="$PREFIX/shellcheck"

shellcheck_version() {
    "$1" --version 2>/dev/null | sed -n 's/^version: //p'
}

# Idempotent: an existing binary at the exact pinned version needs no work.
if [ -x "$DEST" ] && [ "$(shellcheck_version "$DEST")" = "$VERSION" ]; then
    echo "install-shellcheck: shellcheck $VERSION already installed at $DEST"
    exit 0
fi

case "$(uname -s)/$(uname -m)" in
    Linux/x86_64) TARGET=linux.x86_64 ;;
    Linux/aarch64 | Linux/arm64) TARGET=linux.aarch64 ;;
    Darwin/x86_64) TARGET=darwin.x86_64 ;;
    Darwin/arm64) TARGET=darwin.aarch64 ;;
    *)
        echo "install-shellcheck: unsupported platform $(uname -s)/$(uname -m)" >&2
        exit 1
        ;;
esac

URL="https://github.com/koalaman/shellcheck/releases/download/$PIN/shellcheck-$PIN.$TARGET.tar.xz"
TMPDIR_SC=$(mktemp -d)
trap 'rm -rf "$TMPDIR_SC"' EXIT INT TERM

if command -v curl >/dev/null 2>&1; then
    curl -fsSL --retry 3 -o "$TMPDIR_SC/sc.tar.xz" "$URL"
elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TMPDIR_SC/sc.tar.xz" "$URL"
else
    echo "install-shellcheck: need curl or wget to download the pinned release" >&2
    exit 2
fi

tar -xJf "$TMPDIR_SC/sc.tar.xz" -C "$TMPDIR_SC"
BIN=$(find "$TMPDIR_SC" -type f -name shellcheck | head -n 1)
if [ -z "$BIN" ]; then
    echo "install-shellcheck: downloaded archive holds no shellcheck binary" >&2
    exit 1
fi

mkdir -p "$PREFIX"
cp "$BIN" "$DEST"
chmod 0755 "$DEST"

# Verify: the installed binary must report exactly the pinned version.
GOT=$(shellcheck_version "$DEST")
if [ "$GOT" != "$VERSION" ]; then
    echo "install-shellcheck: version mismatch after install: got '$GOT', pin '$VERSION'" >&2
    exit 1
fi
echo "install-shellcheck: installed shellcheck $VERSION at $DEST"
echo "install-shellcheck: put $PREFIX on PATH or set GATEKIT_SHELLCHECK=$DEST for gatekit shell"
