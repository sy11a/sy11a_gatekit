# Gates spec — sy11a_gatekit

The gate set is the ts-pair-001/002 verdicts (operator-ruled 2026-12-16,
sy11a/target-scout issue #1), reduced to FAST deterministic checks. Deep analysis
(cross-function taint, mutation) stays out of the gate path. Every gate: stable
argv, pinned tool, stable exit codes (0 = pass, 1 = findings, 2 = usage/config
error), one finding per line on stdout.

## Python (`gatekit python [--paths ...]`)

- `uvx ruff@<pin> format --check <paths>` then `uvx ruff@<pin> check --output-format
  concise <paths>`, config: nearest ruff.toml (kit default `configs/ruff.toml`).
- Rule families: S,B,TID251,ASYNC,DTZ,PTH,RUF; preview off; E501 off (formatter owns
  layout; long hostile-URL strings would false-trip). S603/S607 allowed only in
  modules matching `**/subprocess_wrapper.py` (per-file-ignores).
- basedpyright is NOT in the fast gate path: it runs scoped (consumer repos opt in
  via `gatekit pyright --paths`) because a cold run is seconds-to-minutes.
- Exit: ruff's own exit status (0/1).

## Go (`gatekit go [--paths ...]`)

- `gofmt -l <paths>` — listed file = finding (exit 1 if any).
- `go vet ./...` and `go build ./...` run only when a go.mod exists in the consumer
  repo; gatekit invokes them in the consumer root (not path-scoped).
- staticcheck (`go run honnef.co/go/tools/cmd/staticcheck@<pin>`, config
  `configs/staticcheck.conf`: all checks minus ST*/QF*) is OUR-DIRS-ONLY — the
  consumer passes its own dirs via `--paths`; never on upstream code.

## Seam (`gatekit seam --pin <ref> [--ledger <upstream-patches.md>] [--ours-dirs d1,d2]`)

Fork discipline made deterministic (target-scout D7):
1. `git diff --name-only <pin>..HEAD` (or --diff <range>) → every changed path that
   predates the pin (upstream file) must appear in the ledger's patch table, and the
   diff's line count for that file must be within the ledger's budget column.
2. Every ADDED `.go` file must live under an `--ours-dirs` prefix.
3. Ledger missing / unparseable = exit 2 (fail closed).
Ledger format: the existing `docs/upstream-patches.md` table — columns:
`# | File | Change | Reason | Upstream PR?` plus a `Budget` column (max changed
lines; `|`-escaped). Budget absent = 0 (any change fails).

## YAML (`gatekit yaml [--paths ...]`)

Narrow template-injection check for osmedeus workflow YAML (pure Python, no deps):
- Flag `bash`/`remote-bash` step `command` values containing `$(`, backtick,
  `| sh`, `| bash`, `eval ` or `{{` interpolation directly adjacent to shell
  metacharacters (`{{var}}$( `, `` `{{var}}` ``).
- Flag `condition:`/JS fields containing `eval(` or `Function(`.
- Unknown top-level keys are NOT checked here (upstream `workflow validate` owns
  that; contribute the injection rule upstream as a LinterRule — backlog).

## Shell (`gatekit shell [--paths ...]`)

`shellcheck --severity=warning <paths>`; binary resolved from PATH or
`$GATEKIT_SHELLCHECK` (bootstrap `tools/install-shellcheck.sh` downloads the pinned
release into `~/.local/share/gatekit/bin`).

## .NET (`gatekit dotnet [--project <sln>]`)

Thin delegate: `dotnet tool run sy11a-lint -- check` / `sy11a-arch check` when the
consumer has them; skip (exit 0, one "skipped" line) when no .NET project exists.

## All (`gatekit all [--base <ref>] [--paths ...]`)

Union of changed files vs `--base` (default: repo HEAD if not a git repo? no —
`--base` required outside a git repo) intersected with each gate's file mask, plus
repo-level gates (go build/vet) when applicable. Missing stack = one `skip` line,
exit 0. This is the lean-worker/CI entrypoint: one command, stable summary,
last line = `gatekit: PASS` or `gatekit: FAIL n findings`.

## Consumer wiring

- lean-worker profile gate: one command — `path/to/gatekit all --base <ref>`
  (see `examples/`).
- CI: checkout consumer + gatekit at a pinned SHA; `uv` cache warm; run the same.
- pyright/staticcheck/shellcheck opt-ins are consumer decisions, not gatekit's.
