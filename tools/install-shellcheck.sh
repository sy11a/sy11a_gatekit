#!/bin/sh
# install-shellcheck.sh — bootstrap the pinned shellcheck for `gatekit shell`.
#
# Downloads the release named by pins.json (pins.shellcheck), verifies the
# tarball's sha256 (per-target `sha256.<target>` inside the pins.shellcheck
# object; override with SHELLCHECK_SHA256), installs it atomically as
# $GATEKIT_BIN_DIR/shellcheck, verifies --version matches the pin, and is
# idempotent (a matching install is left alone).  A failed download or a
# failed verification NEVER leaves a bad binary at the destination.
# Default bin dir follows docs/specs/gates.md (Shell): the kit's own bin dir
# (~/.local/share/gatekit/bin).  GATEKIT_BIN_DIR overrides; PREFIX still
# works as a DEPRECATED alias (it names a bin directory, not a prefix root).
#
# Exit codes: 0 = installed or already matching, 1 = download/install/
# verification failure (network, checksum, version), 2 = usage/config error
# (bad pin, no fetcher, no checksum available).
set -eu

SCRIPT_DIR=$(dirname -- "$0")
SCRIPT_DIR=$(cd "$SCRIPT_DIR" && pwd)
PINS_FILE="$SCRIPT_DIR/../pins.json"

PIN="${SHELLCHECK_PIN:-}"
PIN_OBJ_SHA=""
if [ -z "$PIN" ]; then
    if [ ! -f "$PINS_FILE" ]; then
        echo "install-shellcheck: pins.json not found at $PINS_FILE (set SHELLCHECK_PIN)" >&2
        exit 2
    fi
    # The pin may be a plain string or an annotated object carrying the
    # per-target sha256 map next to the version.
    PIN_INFO=$(python3 - "$PINS_FILE" <<'PYEOF'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as fh:
    pin = json.load(fh)["pins"]["shellcheck"]
if isinstance(pin, dict):
    print(pin.get("version", ""))
    print(json.dumps(pin.get("sha256", {})))
else:
    print(pin)
    print("{}")
PYEOF
    ) || {
        echo "install-shellcheck: cannot read pins.shellcheck from $PINS_FILE" >&2
        exit 2
    }
    PIN=$(printf '%s\n' "$PIN_INFO" | sed -n '1p')
    PIN_OBJ_SHA=$(printf '%s\n' "$PIN_INFO" | sed -n '2p')
fi

# Pin discipline: SHAPE check only (`v<MAJOR>.<MINOR>.<PATCH>`) — versions
# live ONLY in pins.json, so the script must not hardcode a release; the
# sha256 verification below enforces the exact pinned tarball.
printf '%s' "$PIN" | grep -Eq '^v[0-9]+\.[0-9]+\.[0-9]+$' || {
    echo "install-shellcheck: unusable pin '$PIN' (expected vX.Y.Z)" >&2
    exit 2
}
VERSION=${PIN#v}

if [ -n "${GATEKIT_BIN_DIR:-}" ]; then
    BIN_DIR=$GATEKIT_BIN_DIR
elif [ -n "${PREFIX:-}" ]; then
    BIN_DIR=$PREFIX
    echo "install-shellcheck: PREFIX is deprecated; use GATEKIT_BIN_DIR" >&2
else
    BIN_DIR="$HOME/.local/share/gatekit/bin"
fi
DEST="$BIN_DIR/shellcheck"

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

WANT_SHA=${SHELLCHECK_SHA256:-}
if [ -z "$WANT_SHA" ]; then
    WANT_SHA=$(python3 - "$PIN_OBJ_SHA" "$TARGET" <<'PYEOF'
import json
import sys

table = json.loads(sys.argv[1])
sha = table.get(sys.argv[2], "")
print(sha if isinstance(sha, str) else "")
PYEOF
    ) || WANT_SHA=""
    if [ -z "$WANT_SHA" ]; then
        echo "install-shellcheck: no sha256 for $TARGET in pins.shellcheck (add it or set SHELLCHECK_SHA256)" >&2
        exit 2
    fi
fi

URL="https://github.com/koalaman/shellcheck/releases/download/$PIN/shellcheck-$PIN.$TARGET.tar.xz"
TMPDIR_SC=$(mktemp -d)
cleanup() { rm -rf "$TMPDIR_SC"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if command -v curl >/dev/null 2>&1; then
    curl -fsSL --retry 3 -o "$TMPDIR_SC/sc.tar.xz" "$URL" || {
        echo "install-shellcheck: download failed (curl): $URL" >&2
        exit 1
    }
elif command -v wget >/dev/null 2>&1; then
    wget -qO "$TMPDIR_SC/sc.tar.xz" "$URL" || {
        echo "install-shellcheck: download failed (wget): $URL" >&2
        exit 1
    }
else
    echo "install-shellcheck: need curl or wget to download the pinned release" >&2
    exit 2
fi

# Integrity: the tarball must match the pinned sha256 BEFORE anything is
# installed; a mismatch leaves the destination untouched.
GOT_SHA=$(sha256sum "$TMPDIR_SC/sc.tar.xz" 2>/dev/null | cut -d' ' -f1) || GOT_SHA=$(shasum -a 256 "$TMPDIR_SC/sc.tar.xz" | cut -d' ' -f1)
if [ "$GOT_SHA" != "$WANT_SHA" ]; then
    echo "install-shellcheck: sha256 mismatch for $PIN/$TARGET: got $GOT_SHA, want $WANT_SHA" >&2
    exit 1
fi

tar -xJf "$TMPDIR_SC/sc.tar.xz" -C "$TMPDIR_SC" || {
    echo "install-shellcheck: tarball extraction failed" >&2
    exit 1
}
BIN=$(find "$TMPDIR_SC" -type f -name shellcheck | head -n 1)
if [ -z "$BIN" ]; then
    echo "install-shellcheck: downloaded archive holds no shellcheck binary" >&2
    exit 1
fi

# Atomic install: stage inside the DEST directory, verify the staged binary,
# only then mv over DEST.  Any failure removes the stage file and leaves a
# previous install untouched.
mkdir -p "$BIN_DIR"
STAGE="$BIN_DIR/.shellcheck.tmp.$$"
cp "$BIN" "$STAGE" || {
    echo "install-shellcheck: staging copy failed" >&2
    rm -f "$STAGE"
    exit 1
}
chmod 0755 "$STAGE"
GOT=$(shellcheck_version "$STAGE")
if [ "$GOT" != "$VERSION" ]; then
    echo "install-shellcheck: version check failed: got '${GOT:-nothing}', pin '$VERSION'" >&2
    rm -f "$STAGE"
    exit 1
fi
mv -f "$STAGE" "$DEST"

echo "install-shellcheck: installed shellcheck $VERSION at $DEST"
echo "install-shellcheck: put $BIN_DIR on PATH or set GATEKIT_SHELLCHECK=$DEST for gatekit shell"
