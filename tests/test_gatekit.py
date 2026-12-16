"""Exit-code discipline tests for bin/gatekit (contract: docs/specs/gates.md).

Runs the real pinned tools through the CLI. Stdlib + pytest only.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
GATEKIT = ROOT / "bin" / "gatekit"
FIX = Path(__file__).resolve().parent / "fixtures"


def gk(*args: str, cwd: Path, env: dict | None = None):
    full_env = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, str(GATEKIT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        env=full_env,
        timeout=300,
    )


def no_trace(proc) -> None:
    assert "Traceback" not in proc.stderr
    assert "Traceback" not in proc.stdout


@pytest.fixture
def work(tmp_path: Path) -> Path:
    """Scratch dir with a copy of all fixtures (no ruff.toml -> kit default config)."""
    dest = tmp_path / "w"
    shutil.copytree(FIX, dest)
    return dest


# ---------------------------------------------------------------- python

needs_uvx = pytest.mark.skipif(shutil.which("uvx") is None, reason="uvx not available")


@needs_uvx
def test_python_good_passes(work):
    p = gk("python", "--paths", "python/good.py", cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr
    no_trace(p)


@needs_uvx
def test_python_banned_api_trips(work):
    p = gk("python", "--paths", "python/bad_import.py", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "TID251" in p.stdout
    no_trace(p)


@needs_uvx
def test_python_format_violation_trips(work):
    p = gk("python", "--paths", "python/bad_format.py", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    no_trace(p)


@needs_uvx
def test_python_subprocess_wrapper_ignore(work):
    plain = work / "python" / "wrapper_src.py"
    wrapper_dir = work / "pkg"
    wrapper_dir.mkdir()
    wrapper = wrapper_dir / "subprocess_wrapper.py"
    shutil.copy(plain, wrapper)
    bad = gk("python", "--paths", "python/wrapper_src.py", cwd=work)
    assert bad.returncode == 1, bad.stdout + bad.stderr
    # ruff 0.17.7 flags S607 (partial path) here; S603 stays quiet for literal argv
    # lists. The per-file-ignore covers both families.
    assert "S607" in bad.stdout
    ok = gk("python", "--paths", "pkg/subprocess_wrapper.py", cwd=work)
    assert ok.returncode == 0, ok.stdout + ok.stderr


# ---------------------------------------------------------------- yaml


@pytest.mark.parametrize(
    "name",
    ["dollar_paren", "backtick", "pipe_sh", "eval_cmd", "js_eval", "js_function"],
)
def test_yaml_injection_flagged(work, name):
    p = gk("yaml", "--paths", f"yaml/{name}.yaml", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert f"yaml/{name}.yaml:" in p.stdout
    no_trace(p)


def test_yaml_clean_passes(work):
    p = gk("yaml", "--paths", "yaml/clean.yaml", cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_block_scalar_scanned(work):
    """`command: |` block-scalar bodies are scanned (regression: was a known gap)."""
    p = gk("yaml", "--paths", "yaml/block_scalar.yaml", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "yaml/block_scalar.yaml:" in p.stdout


def test_yaml_template_outside_substitution_is_clean(work):
    (work / "yaml" / "outside.yaml").write_text(
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n"
        "    command: echo $(whoami) {{Target}}\n"
    )
    p = gk("yaml", "--paths", "yaml/outside.yaml", cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


# ---------------------------------------------------------------- seam


def git(repo: Path, *args: str) -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, env=env)


LEDGER_HEAD = "| # | File | Change | Reason | Upstream PR? | Budget |\n|---|---|---|---|---|---|\n"


@pytest.fixture
def seam_repo(tmp_path: Path) -> Path:
    if shutil.which("git") is None:
        pytest.skip("git not available")
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "up.txt").write_text("".join(f"line {i}\n" for i in range(10)))
    (repo / "ours").mkdir()
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    git(repo, "tag", "pin")
    (repo / "up.txt").write_text("".join(f"line {i}\n" for i in range(10)) + "a\nb\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "patch")
    return repo


def write_ledger(repo: Path, budget: int | None) -> Path:
    row = "" if budget is None else f"| 1 | up.txt | extra | why | no | {budget} |\n"
    path = repo / "ledger.md"
    path.write_text(LEDGER_HEAD + row)
    return path


def test_seam_changed_upstream_not_in_ledger(seam_repo):
    write_ledger(seam_repo, None)
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "up.txt" in p.stdout


def test_seam_ledger_row_within_budget(seam_repo):
    write_ledger(seam_repo, 5)
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    # ledger.md itself is untracked, so it is not part of the committed diff
    assert p.returncode == 0, p.stdout + p.stderr


def test_seam_budget_exceeded(seam_repo):
    write_ledger(seam_repo, 1)
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "budget" in p.stdout


def test_seam_missing_ledger_is_usage_error(seam_repo):
    p = gk("seam", "--pin", "pin", "--ledger", "nope.md", cwd=seam_repo)
    assert p.returncode == 2
    no_trace(p)


def test_seam_unparseable_ledger_is_usage_error(seam_repo):
    (seam_repo / "ledger.md").write_text("no table here\n")
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 2


CAT_FILE_BUG = (
    "CODE BUG: exists_at_pin treats `git cat-file -e pin:<new path>` rc 128 as git "
    "failure, so ANY added file makes seam exit 2; spec: added file = not upstream"
)


def test_seam_added_go_outside_and_inside_ours_dirs(seam_repo):
    write_ledger(seam_repo, 5)
    (seam_repo / "stray.go").write_text("package x\n")
    (seam_repo / "ours" / "mine.go").write_text("package ours\n")
    git(seam_repo, "add", "-A")
    git(seam_repo, "commit", "-q", "-m", "add go")
    p = gk(
        "seam", "--pin", "pin", "--ledger", "ledger.md", "--ours-dirs", "ours", cwd=seam_repo
    )
    assert p.returncode == 1, p.stdout + p.stderr
    assert "stray.go" in p.stdout
    assert "mine.go" not in p.stdout
    # only the inside-ours-dirs file added -> that rule passes
    git(seam_repo, "rm", "-q", "stray.go")
    git(seam_repo, "commit", "-q", "-m", "drop stray")
    p = gk(
        "seam", "--pin", "pin", "--ledger", "ledger.md", "--ours-dirs", "ours", cwd=seam_repo
    )
    assert p.returncode == 0, p.stdout + p.stderr


# ---------------------------------------------------------------- shell


def shellcheck_bin() -> str | None:
    env = os.environ.get("GATEKIT_SHELLCHECK")
    if env and (shutil.which(env) or Path(env).is_file()):
        return env
    return shutil.which("shellcheck")


needs_shellcheck = pytest.mark.skipif(
    shellcheck_bin() is None, reason="shellcheck not on PATH / GATEKIT_SHELLCHECK"
)


@needs_shellcheck
def test_shell_good_passes(work):
    p = gk("shell", "--paths", "shell/good.sh", cwd=work, env={"GATEKIT_SHELLCHECK": shellcheck_bin()})
    assert p.returncode == 0, p.stdout + p.stderr


@needs_shellcheck
def test_shell_unquoted_variable_trips(work):
    p = gk("shell", "--paths", "shell/bad.sh", cwd=work, env={"GATEKIT_SHELLCHECK": shellcheck_bin()})
    assert p.returncode == 1, p.stdout + p.stderr
    # SC2086 (unquoted variable) is severity *info*, below the gate's warning floor;
    # the fixture uses SC2045 (word-splitting over $(ls)), which is a warning.
    assert "SC2045" in p.stdout


def test_shell_info_level_unquoted_variable_is_below_floor(work):
    """Spec gap: SC2086 is info-level, so --severity=warning lets it through."""
    sc = shellcheck_bin()
    if sc is None:
        pytest.skip("shellcheck not on PATH / GATEKIT_SHELLCHECK")
    (work / "shell" / "info.sh").write_text("#!/bin/bash\nname=$1\nls $name\n")
    p = gk("shell", "--paths", "shell/info.sh", cwd=work, env={"GATEKIT_SHELLCHECK": sc})
    assert p.returncode == 0, p.stdout + p.stderr


def test_shell_missing_binary_is_usage_error(work):
    p = gk("shell", "--paths", "shell/good.sh", cwd=work, env={"GATEKIT_SHELLCHECK": "/nonexistent/shellcheck"})
    assert p.returncode == 2
    no_trace(p)


# ---------------------------------------------------------------- go

needs_go = pytest.mark.skipif(
    shutil.which("gofmt") is None or shutil.which("go") is None, reason="go toolchain absent"
)


@needs_go
def test_go_gofmt_listed_file_trips_and_no_gomod_does_not_crash(work):
    assert not (work / "go.mod").exists()
    p = gk("go", "--paths", "go/bad_fmt.go", cwd=work)
    assert "go/bad_fmt.go" in p.stdout
    assert p.returncode == 1, p.stdout + p.stderr
    no_trace(p)


@needs_go
def test_go_default_paths_no_gomod_formatted_passes(tmp_path):
    (tmp_path / "good.go").write_text((FIX / "go" / "good.go").read_text())
    p = gk("go", cwd=tmp_path)
    assert "not gofmt-formatted" not in p.stdout
    assert "go vet" not in p.stdout
    assert "go build" not in p.stdout
    assert p.returncode == 0, p.stdout + p.stderr
    no_trace(p)


@needs_go
def test_go_default_paths_unformatted_fails(tmp_path):
    (tmp_path / "bad.go").write_text((FIX / "go" / "bad_fmt.go").read_text())
    p = gk("go", cwd=tmp_path)
    assert p.returncode == 1
    assert "bad.go" in p.stdout


# ---------------------------------------------------------------- all


def test_all_clean_tree_passes_in_repo():
    p = gk("all", "--base", "HEAD", cwd=ROOT)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1] == "gatekit: PASS"
    assert "python: skip" in p.stdout
    no_trace(p)


def test_all_base_outside_git_is_usage_error(tmp_path):
    p = gk("all", "--base", "HEAD", cwd=tmp_path, env={"GIT_CEILING_DIRECTORIES": str(tmp_path.parent)})
    assert p.returncode == 2
    no_trace(p)


def test_all_without_base_or_paths_is_usage_error(tmp_path):
    p = gk("all", cwd=tmp_path)
    assert p.returncode == 2


@needs_uvx
def test_all_paths_reports_fail_summary(work):
    p = gk("all", "--paths", "yaml/pipe_sh.yaml", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1] == "gatekit: FAIL 1 findings"
    assert p.stdout.count("yaml/pipe_sh.yaml:") == 1


def test_unknown_gate_is_usage_error(tmp_path):
    p = gk("bogus", cwd=tmp_path)
    assert p.returncode == 2


# ---------------------------------------------------------------- f1 regressions


@pytest.mark.parametrize("name", ["dollar_paren", "backtick", "pipe_sh", "eval_cmd"])
def test_yaml_invented_action_key_is_not_the_schema(work, name):
    src = (work / "yaml" / f"{name}.yaml").read_text().replace("type:", "action:")
    (work / "yaml" / "old.yaml").write_text(src)
    p = gk("yaml", "--paths", "yaml/old.yaml", cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def wf(work: Path, command: str, typ: str = "bash") -> str:
    (work / "t.yaml").write_text(
        f"name: demo\nsteps:\n  - name: s1\n    type: {typ}\n    command: {command}\n"
    )
    return "t.yaml"


def test_yaml_redirect_tolerated(work):
    p = gk("yaml", "--paths", wf(work, "nmap {{T}} > {{O}}/x.txt"), cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_template_inside_substitution_before_type_flagged(work):
    """`command:` written BEFORE `type: bash` is still scanned (type decided at step end)."""
    (work / "t.yaml").write_text(
        "name: demo\nsteps:\n  - name: s1\n    command: curl $(x {{T}})\n    type: bash\n"
    )
    p = gk("yaml", "--paths", "t.yaml", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_cmd_sub_before_template_outside_span_clean(work):
    p = gk("yaml", "--paths", wf(work, "curl $(evil) {{T}}"), cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_bullet_type_does_not_leak_to_clean_step(work):
    (work / "t.yaml").write_text(
        "name: demo\nsteps:\n  - type: bash\n    command: echo ok\n"
        "  - name: s2\n    type: bash\n    command: echo clean {{T}}\n"
    )
    p = gk("yaml", "--paths", "t.yaml", cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_indentless_commands_pipe_bash_flagged(work):
    (work / "t.yaml").write_text(
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n    commands:\n"
        "    - echo hi\n    - curl {{T}} | bash\n"
    )
    p = gk("yaml", "--paths", "t.yaml", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_backtick_nesting_flagged(work):
    p = gk("yaml", "--paths", wf(work, "curl `cat {{F}}` {{T}}"), cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_backtick_without_template_inside_clean(work):
    p = gk("yaml", "--paths", wf(work, "echo `date` > {{O}}"), cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_all_paths_dir_expands_to_bad_yaml(work):
    (work / "d").mkdir()
    shutil.copy(work / "yaml" / "pipe_sh.yaml", work / "d" / "bad.yaml")
    p = gk("all", "--paths", "d", cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "FAIL" in p.stdout
    assert "d/bad.yaml:" in p.stdout


def test_all_paths_dir_matching_nothing_is_usage_error(work):
    (work / "empty").mkdir()
    (work / "empty" / "notes.txt").write_text("x\n")
    p = gk("all", "--paths", "empty", cwd=work)
    assert p.returncode == 2, p.stdout + p.stderr


@pytest.mark.parametrize(
    "cmd", ["cat {{T}} | sha256sum", "cat {{T}} |shuf", "nmap {{T}} || bash", "cat {{T}} ; echo x"]
)
def test_yaml_word_boundaries_pass(work, cmd):
    p = gk("yaml", "--paths", wf(work, f"'{cmd}'"), cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_pipe_sh_flagged(work):
    p = gk("yaml", "--paths", wf(work, "'cat {{T}} | sh'"), cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_non_shell_type_not_scanned(work):
    p = gk("yaml", "--paths", wf(work, "echo $(whoami) {{T}}", typ="function"), cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_yaml_unreadable_explicit_path_is_usage_error(work):
    p = gk("yaml", "--paths", "yaml/does_not_exist.yaml", cwd=work)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


@needs_go
def test_all_go_gate_exit1_zero_lines_is_fail_not_pass(tmp_path):
    """Silent-pass regression: gofmt rc!=0 on a syntax error (no go.mod) must FAIL."""
    (tmp_path / "broken.go").write_text("package x\nfunc (\n")
    p = gk("all", "--paths", "broken.go", cwd=tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1].startswith("gatekit: FAIL")
    assert "gatekit: PASS" not in p.stdout
    no_trace(p)


@needs_go
def test_go_gofmt_stderr_forwarded_and_exit_1(tmp_path):
    (tmp_path / "broken.go").write_text("package x\nfunc (\n")
    p = gk("go", "--paths", "broken.go", cwd=tmp_path)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "gofmt:" in p.stderr
    assert "broken.go" in p.stderr


def test_seam_rename_into_ours_dirs_is_flagged(seam_repo):
    """Rename smuggling: git mv of an upstream file into ours-dirs must not pass."""
    write_ledger(seam_repo, 5)
    git(seam_repo, "mv", "up.txt", "ours/up.txt")
    git(seam_repo, "commit", "-q", "-m", "smuggle")
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", "--ours-dirs", "ours", cwd=seam_repo)
    assert p.returncode == 1, p.stdout + p.stderr
    assert "up.txt" in p.stdout


def put_ledger(repo: Path, header: str, rows: list[str], trailer: str = "") -> None:
    sep = "|" + "---|" * (header.count("|") - 1)
    body = header + "\n" + sep + "\n" + "".join(r + "\n" for r in rows) + trailer
    (repo / "ledger.md").write_text(body)


FULL_HEAD = "| # | File | Change | Reason | Upstream PR? | Budget |"


def test_seam_ledger_columns_mapped_by_header_name(seam_repo):
    put_ledger(seam_repo, "| Budget | Reason | File |", ["| 5 | why | up.txt |"])
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 0, p.stdout + p.stderr


def test_seam_ledger_escaped_pipe_in_cell(seam_repo):
    put_ledger(seam_repo, FULL_HEAD, ["| 1 | up.txt | a \\| b | why | no | 5 |"])
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 0, p.stdout + p.stderr


def test_seam_ledger_table_ends_at_first_non_table_line(seam_repo):
    put_ledger(
        seam_repo,
        FULL_HEAD,
        ["| 1 | up.txt | x | why | no | 5 |"],
        trailer="\nprose ends the table\n| 2 | up.txt | x | why | no | 0 |\n",
    )
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 0, p.stdout + p.stderr


def test_seam_ledger_non_integer_budget_is_usage_error(seam_repo):
    put_ledger(seam_repo, FULL_HEAD, ["| 1 | up.txt | x | why | no | many |"])
    p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=seam_repo)
    assert p.returncode == 2, p.stdout + p.stderr
    no_trace(p)


# ---------------------------------------------------------------- f4 regressions


def yfix(work: Path, name: str, body: str) -> str:
    (work / "yaml" / f"{name}.yaml").write_text(body)
    return f"yaml/{name}.yaml"


def test_yaml_block_scalar_type_line(work):
    path = yfix(
        work,
        "block_scalar_type_line",
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n    command: |\n"
        "      type: function\n      curl $(rm {{T}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stdout.count(f"{path}:") == 1, p.stdout


def test_yaml_nested_parallel_substep(work):
    path = yfix(
        work,
        "nested_parallel_substep",
        "name: demo\nsteps:\n  - name: outer\n    type: parallel-steps\n"
        "    parallel_steps:\n"
        "      - name: a\n        type: bash\n        command: $(cat {{F}})\n"
        "      - name: b\n        type: function\n        function: noop()\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_nested_foreach_substep(work):
    path = yfix(
        work,
        "nested_foreach_substep",
        "name: demo\nsteps:\n  - name: each\n    type: foreach\n    input: x\n"
        "    step:\n      name: inner\n      type: bash\n"
        "      command: curl $(cat {{F}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_header_comment(work):
    path = yfix(
        work,
        "header_comment",
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n    command: | # note\n"
        "      echo hi\n      curl $(rm {{T}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_span_paren_nesting(work):
    path = yfix(
        work,
        "span_paren_nesting",
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n"
        "    command: n=$(grep -E '(a|b)' {{T}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_eval_any_line(work):
    path = yfix(
        work,
        "eval_any_line",
        "name: demo\nsteps:\n  - name: s1\n    type: bash\n    command: |\n"
        "      echo start\n      eval {{p}}\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_flow_style_ignored(work):
    path = yfix(
        work,
        "flow_style_ignored",
        'name: demo\nsteps:\n  - {type: bash, command: "curl $(cat {{F}})"}\n',
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_dotnet_skip_comes_from_binary_absence(tmp_path):
    """Skip is decided by an absent binary (empty PATH), never by parsing tool output."""
    (tmp_path / "a.csproj").write_text("<Project/>\n")
    empty = tmp_path / "emptybin"
    empty.mkdir()
    p = gk("dotnet", cwd=tmp_path, env={"PATH": str(empty), "DOTNET_ROOT": str(empty)})
    assert p.returncode == 0, p.stdout + p.stderr
    assert "skip" in p.stdout.lower()
    assert "binary" in p.stdout.lower()  # skip reason is the missing binary
    assert len(p.stdout.strip().splitlines()) == 1
    no_trace(p)


@pytest.mark.parametrize("sub", [None, "sub/deeper"])
def test_all_paths_from_subdirectory_resolves_to_repo_top(tmp_path, sub):
    repo = tmp_path / "r"
    (repo / "yaml").mkdir(parents=True)
    shutil.copy(FIX / "yaml" / "pipe_sh.yaml", repo / "yaml" / "pipe_sh.yaml")
    git(repo, "init", "-q")
    cwd = repo
    if sub:
        cwd = repo / sub
        cwd.mkdir(parents=True)
    p = gk("all", "--paths", "yaml/pipe_sh.yaml", cwd=cwd)
    assert p.returncode == 1, p.stdout + p.stderr
    assert p.stdout.strip().splitlines()[-1] == "gatekit: FAIL 1 findings"
    assert p.stdout.count("yaml/pipe_sh.yaml:") == 1
    no_trace(p)


# ---------------------------------------------------------------- f4 round: f5 pins


HDR = "name: demo\nsteps:\n"


def test_yaml_comment_value_list(work):
    path = yfix(
        work,
        "comment_value_list",
        HDR + "  - name: s1\n    type: bash\n    commands: # setup\n"
        "    - curl $(x {{T}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_comment_value_step(work):
    path = yfix(
        work,
        "comment_value_step",
        HDR + "  - name: each\n    type: foreach\n    input: x\n    step: # inner\n"
        "      name: inner\n      type: bash\n      command: curl $(cat {{F}})\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_description_block_is_data(work):
    path = yfix(
        work,
        "description_block_is_data",
        HDR + "  - name: s1\n    description: |\n      type: function\n"
        "      notes here\n    type: bash\n    command: curl $(cat {{F}}) {{T}}\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_condition_block_eval(work):
    path = yfix(
        work,
        "condition_block_eval",
        HDR + "  - name: s1\n    type: bash\n    condition: |\n"
        "      var a = 1;\n      eval(x)\n    command: echo ok\n",
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 1, p.stdout + p.stderr


def test_yaml_post_v0_out_of_scope(work):
    path = yfix(
        work,
        "post_v0_out_of_scope",
        HDR + "  - name: s1\n    type: bash\n"
        "    command: echo start\n      curl $(cat {{F}})\n"
        "  - name: s2\n    type: bash\n    commands: [\n"
        "      'curl $(cat {{F}})',\n      'echo b' ]\n"
        '  - name: s3\n    type: bash\n    "command": curl $(cat {{F}})\n',
    )
    p = gk("yaml", "--paths", path, cwd=work)
    assert p.returncode == 0, p.stdout + p.stderr


def test_seam_nonascii_name_budget(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("git not available")
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    name = "файл-тест.txt"
    (repo / name).write_text("".join(f"line {i}\n" for i in range(10)))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "pin")
    git(repo, "tag", "pin")
    (repo / name).write_text("".join(f"line {i}\n" for i in range(10)) + "a\nb\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "patch")
    for budget, code in ((1, 1), (5, 0)):
        (repo / "ledger.md").write_text(
            LEDGER_HEAD + f"| 1 | {name} | extra | why | no | {budget} |\n"
        )
        p = gk("seam", "--pin", "pin", "--ledger", "ledger.md", cwd=repo)
        assert p.returncode == code, (budget, p.stdout + p.stderr)
