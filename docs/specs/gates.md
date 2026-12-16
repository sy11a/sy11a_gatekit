# Gates spec — sy11a_gatekit

The gate set is the ts-pair-001/002 verdicts (operator-ruled 2026-12-16,
sy11a/target-scout issue #1), reduced to FAST deterministic checks. Deep analysis
(cross-function taint, mutation) stays out of the gate path. Every gate: stable
argv, pinned tool, stable exit codes (0 = pass, 1 = findings, 2 = usage/config
error), one finding per line on stdout.

## Python (`gatekit python [--paths ...]`)

- `uvx ruff@<pin> format --check <paths>` then `uvx ruff@<pin> check --output-format
  concise <paths>`, config: nearest ruff.toml (kit default `configs/ruff.toml`).
  Exit: ruff's own exit status (0/1).
- Rule families: S,B,TID251,ASYNC,DTZ,PTH,RUF; preview off; E501 off (formatter owns
  layout; long hostile-URL strings would false-trip). S603/S607 allowed only in
  modules matching `**/subprocess_wrapper.py` (per-file-ignores).
- basedpyright (`gatekit pyright --paths ...`) is a SEPARATE gate, deliberately
  NOT in `all`: typechecking is seconds-to-minutes and needs config context.
  Runs `uvx basedpyright@<pin>` on the given paths only (changed files), picks
  the nearest `pyrightconfig.json` walking up from the first path, else none
  (basedpyright defaults) — concretely: the gate checks BOTH `pyrightconfig.json`
  AND `pyproject.toml` (whose `[tool.basedpyright]`/`[tool.pyright]` section
  counts as config) walking up from the first path; if neither is found, the gate
  runs basedpyright from the first path's directory and its own upward discovery
  applies (spec wording: "else the tool's own discovery", not "no config"). Exit
  codes per discipline; a wall timeout (default
  300s, `--timeout`) = exit 2 with a stderr line (fail closed — a timed-out
  typecheck is never a pass; the timeout kills the WHOLE process group — uvx
  spawns a Python wrapper and then node, all must die). When the walk-up finds a
  config, the gate passes it EXPLICITLY (`-p <cfg>`) — tool's own discovery may
  otherwise load a different (outer) config than the one the gate found.
  Consumers wire it as
  their own CI step with a warm
  uv cache.

## Advisory (`gatekit osv [--lock <path>] [--lock-file-format <fmt>]`)

Dependency-vulnerability scan, advisory class — never in `all`, never blocking
per-PR (ts-pair-001 verdict): runs the pinned osv-scanner on a lockfile, parses
JSON output (exit codes NOT trusted — like govulncheck, scan results are in the
payload). New findings = exit 1 with one line per advisory (`pkg ecosystem@version
→ osv-id`); clean = exit 0; scanner failure/empty lockfile = exit 2 (fail closed;
empty lockfile must not look clean). Scanner return codes: 0 and 1 are scan
outcomes decided from the JSON payload; ANY other rc = exit 2. Schema drift is
never clean: a payload without the `results` key = exit 2, and scanner rc 1 with
zero parsed advisories = exit 2. Advisory lines are
sorted and deduplicated. Runs nightly/on image build in consumer CI.

## Go (`gatekit go [--paths ...]`)

- `gofmt -l <paths>` — listed file = finding (exit 1 if any).
- `go vet ./...` and `go build ./...` run only when a go.mod exists in the consumer
  repo; gatekit invokes them in the consumer root (not path-scoped). **Pass/fail is
  decided by the tool's return code** (gofmt/vet/build): exit≠0 = findings=1 line
  naming the gate + the tool's stderr forwarded to stderr. Never count stderr lines
  as findings (`go: downloading …` on a cold cache must not flip the gate).
- staticcheck (`go run honnef.co/go/tools/cmd/staticcheck@<pin>`, checks from
  `configs/staticcheck.conf` passed via `-checks`, all minus ST*/QF*) runs ONLY on
  explicit `--paths` given by the consumer (its own dirs), never on default paths
  and never on upstream files; file arguments are converted to package patterns
  with an explicit `./` prefix (`./ourdir/...`) so they match as filesystem paths,
  not import paths. Pin is verified (see pins.json).

## Seam (`gatekit seam --pin <ref> [--ledger <upstream-patches.md>] [--ours-dirs d1,d2]`)

Fork discipline made deterministic (target-scout D7):
1. `git diff --name-only --no-renames -z <pin>..HEAD` (or --diff <range>) run from
   the repo top level → every changed path that predates the pin (upstream file)
   must appear in the ledger's patch table, and the diff's line count for that file
   (from `--numstat -z` with `core.quotePath=false`, binary = 1 line) must be
   within the ledger's Budget column. Any git failure = exit 2 (fail closed).
   `--no-renames` so an upstream file cannot be smuggled into ours-dirs by
   renaming; quoted/`-z` output so non-ASCII paths survive end to end.
2. Every ADDED `.go` file must live under an `--ours-dirs` prefix (component-wise:
   `ours/` does not match `ours-x/`; entries normalized — stripped of `./` and
   whitespace). "Added" = path absent from the pin, decided by
   `git ls-tree <pin> -- <path>` being empty (locale-independent; never by
   parsing git stderr; the pin tree is listed once per run, not per file).
3. Ledger missing / unparseable = exit 2 (fail closed); non-integer budget = exit 2.
Ledger format: the existing `docs/upstream-patches.md` table — columns mapped BY
HEADER NAME (`File`, `Budget`; `# | File | Change | Reason | Upstream PR? | Budget`),
rows split on unescaped `|`, table ends at the first non-table line.

## YAML (`gatekit yaml [--paths ...]`)

Narrow template-injection check for osmedeus workflow YAML (pure Python, no deps).
Real osmedeus schema (verified against upstream `platform/osmedeus-dashboard/
mock-workflows/`): steps carry `type:` (`bash`, `remote-bash`, ...) and shell
fields `command:` (string), `commands:` / `parallel_commands:` (lists).
- For every STEP — including steps nested under `parallel_steps:` lists and a
  `foreach` step's `step:` key — buffer the whole step block and decide its
  `type:` when the step ends (`command:` may legitimately appear BEFORE
  `type: bash`); a nested step carries its own type/values and NEVER mutates the
  enclosing step's state. Scan `command`/`commands`/`parallel_commands`
  (inline scalars, `- ` list items INCLUDING indentless sequences, and `|`/`>`
  block-scalar multi-line values; a block-scalar header may carry a trailing
  comment, `command: | # note`) for `type:` in {`bash`, `remote-bash`} (quoted
  or not). Lines INSIDE a collected block-scalar body are data — never parsed as
  step keys. Flow-style steps (`- {type: bash, command: …}`) are OUT OF SCOPE for
  this gate (upstream `workflow validate` owns structure; the gate targets the
  block-style YAML the osmedeus docs use) and are not mentioned in findings.
  Per scan, every LINE of every collected value is checked for:
  - command substitution with template interpolation: `{{` appearing INSIDE a
    `$( … )` or `` ` … ` `` span — the span scan counts BOTH `$(…)` openings and
    bare `(` while inside a span, so `n=$(grep -E '(a|b)' {{T}})` is caught;
  - `| sh` / `| bash` / `|sh` / `|bash` at a word boundary;
  - `eval ` as a command prefix (any line, so `^\s*eval\s` semantics).
- Flag `pre_condition:`/`condition:` JS fields containing `eval(` or `Function(` —
  including multi-line `condition: |` bodies; a `|`/`>` block scalar under ANY key
  is body data (never step keys), and JS-field bodies still get the JS regex.
- A key whose value is only a comment (`commands: # setup`) counts as EMPTY — the
  key opens its list/child scope and is never a scanned value.
- Out of scope, post-v0 (do not report): multi-line plain scalars (a value
  continued on following lines), multi-line flow lists (`[ … ]` across lines),
  bare `-` bullets with keys on the following lines, quoted keys (`"command":`),
  and `$(` spans crossing a block-scalar line break.
- Do NOT flag: `$(` without template interpolation inside (`echo $(date) > {{O}}/b`
  is legitimate), plain redirects/composition (`>`, `<`, `;`, single `|`, `&&`),
  `{{…}}` outside substitution spans. A `type:` on a list-item line applies to that
  step only, never to the next.
- Unknown top-level keys are NOT checked here (upstream `workflow validate` owns
  that; contribute the injection rule upstream as a LinterRule — backlog).
- Unreadable explicit path = exit 2 (usage error), not a finding.

## Shell (`gatekit shell [--paths ...]`)

`shellcheck --severity=warning <paths>`; binary resolved from PATH or
`$GATEKIT_SHELLCHECK` (bootstrap `tools/install-shellcheck.sh` downloads the pinned
release into `~/.local/share/gatekit/bin`). Info-level findings (e.g. SC2086) pass
by design — the gate sits at warning severity to stay fast and low-noise. If the
resolved shellcheck's `--version` differs from the pin, print a warning line but do
not fail (version drift is a pins-discipline matter, tracked in the kit).

## .NET (`gatekit dotnet [--project <sln>]`)

Thin delegate: `dotnet tool run sy11a-lint -- check` / `sy11a-arch check` when the
consumer has them. Skip is decided ONLY by the absence of the dotnet binary or a
local-tools manifest — NEVER by parsing tool output ("not found" in a finding line
is a finding, not a skip). A dotnet run that exits 1 with zero counted findings
falls under the all-gates zero-findings rule (FAIL). Skip (exit 0, one "skipped"
line) when no .NET project exists.

## All (`gatekit all [--base <ref>] [--paths ...]`)

Union of changed files vs `--base` (required outside a git repo) intersected with
each gate's file mask, plus repo-level gates (go build/vet) when applicable.
Changed files = `git diff --name-only --diff-filter=ACMR --no-renames <base>...HEAD`
(deleted files excluded). Explicit `--paths` entries that are directories are
expanded to their matching files; absolute `--paths` pass through unchanged
(relative paths are repo-top-relative). All gates run against repo-top-relative
paths (resolved against the repo root), never the caller's cwd — a run from a
subdirectory behaves identically. Missing stack = one `skip` line, exit 0.
**A gate that exits 1 with zero counted findings = FAIL** (emit one finding line
carrying the tool's stderr) — this rule covers EVERY stack gate including dotnet.
Finding counting counts real per-line findings only (`ruff check --quiet` for
clean per-line output; format check contributes exactly 1 finding when it fails).
This is the lean-worker/CI entrypoint: one command, stable summary,
last line = `gatekit: PASS` or `gatekit: FAIL n findings`.

## Consumer wiring

- lean-worker profile gate: one command — `path/to/gatekit all --base <ref>`
  (see `examples/`).
- CI: checkout consumer + gatekit at a pinned SHA; `uv` cache warm; run the same.
- pyright/staticcheck/shellcheck opt-ins are consumer decisions, not gatekit's.
