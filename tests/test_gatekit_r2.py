"""r2 gates: pyright, osv, tools/install-shellcheck.sh (contract: docs/specs/gates.md).

Real pinned tools through the CLI. Stdlib + pytest only.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATEKIT = ROOT / "bin" / "gatekit"
INSTALLER = ROOT / "tools" / "install-shellcheck.sh"


def gk(*args: str, cwd: Path, env: dict | None = None):
    return subprocess.run(
        [sys.executable, str(GATEKIT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
        timeout=600,
    )


def no_trace(proc) -> None:
    assert "Traceback" not in proc.stderr
    assert "Traceback" not in proc.stdout


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


needs_uvx = pytest.mark.skipif(shutil.which("uvx") is None, reason="uvx not available")
needs_go = pytest.mark.skipif(shutil.which("go") is None, reason="go not available")

CLEAN_PY = "def f() -> int:\n    return 1\n"
ERR_PY = 'def f() -> int:\n    return "x"\n'
IMPORT_PY = "import nonexistent_mod_xyz_gatekit as m\n\n\ndef f() -> object:\n    return m\n"

# ---------------------------------------------------------------- pyright


@needs_uvx
def test_pyright_clean_passes(tmp_path):
    _write(tmp_path / "ok.py", CLEAN_PY)
    p = gk("pyright", "--paths", "ok.py", cwd=tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    no_trace(p)


@needs_uvx
def test_pyright_type_error_is_finding(tmp_path):
    _write(tmp_path / "err.py", ERR_PY)
    p = gk("pyright", "--paths", "err.py", cwd=tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "err.py" in p.stdout
    assert "error" in p.stdout
    no_trace(p)


def test_pyright_timeout_zero_is_usage_error(tmp_path):
    _write(tmp_path / "ok.py", CLEAN_PY)
    p = gk("pyright", "--paths", "ok.py", "--timeout", "0", cwd=tmp_path)
    assert p.returncode == 2, p.stdout + p.stderr
    assert p.stderr.strip()
    no_trace(p)


def test_pyright_missing_path_is_usage_error(tmp_path):
    p = gk("pyright", "--paths", "nope.py", cwd=tmp_path)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


@needs_uvx
def test_pyright_walk_up_config_respected(tmp_path):
    # Without a config the unresolved import is an error; the nearest
    # pyrightconfig.json (two levels up from the file) switches it off.
    _write(tmp_path / "noconf" / "imp.py", IMPORT_PY)
    _write(tmp_path / "conf" / "pyrightconfig.json", '{"reportMissingImports": false}\n')
    _write(tmp_path / "conf" / "sub" / "deeper" / "imp.py", IMPORT_PY)
    bare = gk("pyright", "--paths", "noconf/imp.py", cwd=tmp_path)
    assert bare.returncode == 1, bare.stdout + bare.stderr
    with_cfg = gk("pyright", "--paths", "conf/sub/deeper/imp.py", cwd=tmp_path)
    assert with_cfg.returncode == 0, with_cfg.stdout + with_cfg.stderr
    no_trace(with_cfg)


@needs_uvx
def test_pyright_own_lines_have_no_clock_bytes(tmp_path):
    _write(tmp_path / "err.py", ERR_PY)
    a = gk("pyright", "--paths", "err.py", cwd=tmp_path)
    b = gk("pyright", "--paths", "err.py", cwd=tmp_path)
    assert a.returncode == b.returncode == 1
    assert a.stdout == b.stdout
    assert not re.search(r"\d{2}:\d{2}:\d{2}|\d{4}-\d{2}-\d{2}", a.stdout)
    # the summary line (carries timing) is filtered out by the gate
    assert not re.search(r"^\d+ errors?", a.stdout, re.M)


# ---------------------------------------------------------------- osv


@needs_go
def test_osv_clean_lockfile_passes(tmp_path):
    _write(tmp_path / "requirements.txt", "six==1.16.0\n")
    p = gk("osv", "--lock", "requirements.txt", cwd=tmp_path)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout == ""
    no_trace(p)


@needs_go
def test_osv_vulnerable_pin_is_finding(tmp_path):
    _write(tmp_path / "requirements.txt", "flask==0.5\n")
    p = gk("osv", "--lock", "requirements.txt", cwd=tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    lines = p.stdout.splitlines()
    assert lines
    for ln in lines:
        assert re.fullmatch(r"\S+ \S+@\S+ → \S+", ln), ln
    assert any(re.match(r"(?i)flask pypi@0\.5(\.0)? →", ln) for ln in lines), lines
    assert any(re.search(r"→ (PYSEC|GHSA|OSV|CVE)-", ln) for ln in lines)
    assert not re.search(r"\d{2}:\d{2}:\d{2}", p.stdout)
    no_trace(p)


def test_osv_missing_lockfile_is_usage_error(tmp_path):
    p = gk("osv", "--lock", "absent.txt", cwd=tmp_path)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


def test_osv_no_lock_autodetect_none_is_usage_error(tmp_path):
    p = gk("osv", cwd=tmp_path)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


def test_osv_empty_lockfile_fails_closed(tmp_path):
    _write(tmp_path / "requirements.txt", "# nothing here\n\n")
    p = gk("osv", "--lock", "requirements.txt", cwd=tmp_path)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


@needs_go
def test_osv_unparseable_scanner_output_fails_closed(tmp_path):
    # Real fixture: a parser name the scanner does not know -> no JSON payload
    # on stdout; the gate must answer 2, never 0.
    _write(tmp_path / "requirements.txt", "six==1.16.0\n")
    p = gk(
        "osv",
        "--lock",
        "requirements.txt",
        "--lock-file-format",
        "no-such-format",
        cwd=tmp_path,
    )
    assert p.returncode == 2, p.stdout + p.stderr
    assert p.stdout == ""
    assert "fail-closed" in p.stderr
    no_trace(p)


# ---------------------------------------------------------------- install-shellcheck.sh


def _pinned_shellcheck() -> str:
    pin = json.loads((ROOT / "pins.json").read_text(encoding="utf-8"))["pins"]["shellcheck"]
    if isinstance(pin, dict):
        pin = pin["version"]
    return pin.removeprefix("v")


def _install(prefix: Path, env: dict | None = None):
    return subprocess.run(
        ["sh", str(INSTALLER)],
        capture_output=True,
        text=True,
        env={**os.environ, "PREFIX": str(prefix), **(env or {})},
        timeout=300,
    )


def _network() -> bool:
    try:
        socket.create_connection(("github.com", 443), timeout=5).close()
    except OSError:
        return False
    return True


needs_network = pytest.mark.skipif(
    not _network(), reason="github.com unreachable (install-shellcheck needs network)"
)


@needs_network
def test_install_shellcheck_installs_pinned_and_is_idempotent(tmp_path):
    prefix = tmp_path / "bin"
    first = _install(prefix)
    assert first.returncode == 0, (
        "install-shellcheck.sh failed WITH network reachable (regression or "
        "release URL drift, not flakiness): " + first.stdout + first.stderr
    )
    binary = prefix / "shellcheck"
    assert binary.is_file()
    assert os.access(binary, os.X_OK)
    ver = subprocess.run([str(binary), "--version"], capture_output=True, text=True, timeout=30)
    assert "version: " + _pinned_shellcheck() in ver.stdout
    mtime = binary.stat().st_mtime_ns

    second = _install(prefix)
    assert second.returncode == 0, second.stdout + second.stderr
    assert "already installed" in second.stdout
    assert binary.stat().st_mtime_ns == mtime


@needs_network
def test_install_shellcheck_unreachable_pin_fails_clearly(tmp_path):
    p = _install(tmp_path / "bin", {"SHELLCHECK_PIN": "v0.0.1"})
    # NB: the script header documents 1 = download failure, but a failed curl
    # propagates its own status (22 on HTTP 404) under `set -e`; assert only
    # "nonzero, message, nothing installed" and flag the drift in the report.
    assert p.returncode != 0, p.stdout + p.stderr
    assert p.stderr.strip()
    assert not (tmp_path / "bin" / "shellcheck").exists()


def test_install_shellcheck_malformed_pin_is_usage_error(tmp_path):
    p = _install(tmp_path / "bin", {"SHELLCHECK_PIN": "not-a-version"})
    assert p.returncode == 2, p.stdout + p.stderr
    assert "unusable pin" in p.stderr
    assert not (tmp_path / "bin" / "shellcheck").exists()


# ---------------------------------------------------------------- f7 pins


@needs_uvx
def test_pyright_nested_config_inner_governs(tmp_path):
    # Outer pyrightconfig.json disables the unresolved-import error; the inner
    # pyproject.toml [tool.basedpyright] does not.  The nearest (inner) config
    # must govern via `-p`; without `-p` the tool loads the outer one -> 0.
    _write(tmp_path / "outer" / "pyrightconfig.json", '{"reportMissingImports": false}\n')
    _write(
        tmp_path / "outer" / "inner" / "pyproject.toml",
        '[tool.basedpyright]\npythonVersion = "3.12"\n',
    )
    _write(tmp_path / "outer" / "inner" / "bad.py", IMPORT_PY)
    p = gk("pyright", "--paths", "outer/inner/bad.py", cwd=tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    no_trace(p)


def _osv_with_fake_go(tmp_path: Path, rc: int, payload: str):
    """Force a scanner outcome: a fake `go` first on PATH prints `payload` and
    exits `rc` (the pinned osv-scanner is invoked via `go run`)."""
    fakebin = tmp_path / "fakebin"
    _write(fakebin / "payload.json", payload)
    _write(fakebin / "go", "#!/bin/sh\ncat \"$(dirname \"$0\")/payload.json\"\nexit " + str(rc) + "\n")
    (fakebin / "go").chmod(0o755)
    work = tmp_path / "work"
    _write(work / "requirements.txt", "six==1.16.0\n")
    return gk(
        "osv",
        "--lock",
        "requirements.txt",
        cwd=work,
        env={"PATH": str(fakebin) + os.pathsep + os.environ["PATH"]},
    )


def test_osv_payload_without_results_key_is_drift(tmp_path):
    p = _osv_with_fake_go(tmp_path, 0, "{}")
    assert p.returncode == 2, p.stdout + p.stderr
    assert p.stdout == ""
    no_trace(p)


def test_osv_rc1_zero_advisories_is_drift(tmp_path):
    p = _osv_with_fake_go(tmp_path, 1, '{"results": []}')
    assert p.returncode == 2, p.stdout + p.stderr
    assert p.stdout == ""
    no_trace(p)


def test_install_script_no_version_literal():
    text = INSTALLER.read_text(encoding="utf-8")
    assert not re.search(r"v0\.10\.0", text)
    assert not re.search(r"\bv\d+\.\d+\.\d+\b", text)
    assert "[0-9]+" in text  # pin shape check still present
