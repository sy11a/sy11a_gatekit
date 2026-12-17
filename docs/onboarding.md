# Onboarding — wire gatekit into a new repo (5 minutes)

The two-file recipe. No analyzers live in consumer repos; they only REFERENCE
gatekit (a pinned checkout in CI, a path on the desk).

## 0. Choose the gate set (one line per stack)

| Project stack | Gates |
|---|---|
| C#/.NET | your `sy11a_analyzers` tools (sy11a-lint / sy11a-arch) — gatekit only wraps them (`gatekit dotnet`) |
| Python | `gatekit python` (+ `gatekit pyright` opt-in step, `gatekit osv` nightly) |
| Go fork | `gatekit go` + `gatekit seam` (if it is a fork of an upstream repo) |
| YAML workflows | `gatekit yaml` (+ upstream validator where one exists) |
| Shell glue | `gatekit shell` |
| Mixed | just `gatekit all` — routes by extension |

Fast gates only in the blocking path (formatters/linters, <10 s per diff);
deep analysis (types/taint/mutation) is opt-in and never push-blocking.

## 1. Local run (desk)

```bash
/home/admin/Repository_v2/sy11a_gatekit/bin/gatekit all --base origin/main
```

Last line `gatekit: PASS` / `gatekit: FAIL n findings`; exit codes 0/1/2.
Per stack: `gatekit python --paths src/`, etc. Fork? Add the seam gate:

```bash
gatekit seam --pin $(cat docs/upstream-pin) \
  --ledger docs/upstream-patches.md --ours-dirs ours/
```

## 2. lean-worker writer gate (`.lean-worker/profiles.json`)

Add one command to the profile's `gate.commands` (the launcher runs it after
every writer round; failures loop the writer automatically):

```json
{
  "name": "gatekit",
  "command": [
    "/home/admin/Repository_v2/sy11a_gatekit/bin/gatekit",
    "all", "--base", "origin/main"
  ],
  "timeoutMinutes": 15
}
```

Reference: `sy11a_targetScout/.lean-worker/profiles.json`.

## 3. CI (`.github/workflows/gates.yml`)

Copy `sy11a_targetScout/.github/workflows/gates.yml` and bump the gatekit
`ref:` to the current gatekit HEAD SHA (or your chosen pin). It runs:
checkout (full history) → gatekit@pin → uv/go/python setup → seam (forks) →
`gatekit all --base <pin>`. Nightly `gatekit osv` → separate schedule job
(see `sy11a_gatekit/.github/workflows/ci.yml` advisory job).

## 4. Rules of the road

- Tool versions live ONLY in `gatekit/pins.json`; every pin must be verified
  live before a gate uses it.
- Gate rules (adding/removing/loosening) are operator decisions
  (`needs-decision` / `triage:operator`) — not consumer-repo choices.
- Consumer configs (ruff.toml etc.) may extend `gatekit/configs/` defaults;
  gatekit never edits a consumer's config.
- Keep the blocking path fast: if a check is slow, it is a separate opt-in
  step, not a gate.

## Worked examples

- Go fork + seam: `sy11a_targetScout` (gates workflow + writer profile).
- Python kit self-hosting: `sy11a_gatekit` itself (dogfood CI).
