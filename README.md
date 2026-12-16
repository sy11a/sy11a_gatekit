# sy11a_gatekit

Deterministic multi-stack code gates: fast linters, pinned tools, diff-scoped,
stable exit codes. Serves the sy11a desk's repos (first consumer:
`sy11a/target-scout`). Composition partner of the .NET analyzers
(`sy11a_analyzers` — sy11a-lint / sy11a-arch), which stay the .NET gate path.

- **Spec:** `docs/specs/gates.md` — every gate's argv, exit codes, output shape
- **Pins:** `pins.json` — the only place tool versions live (empirically verified)
- **Configs:** `configs/` — shared ruff/staticcheck defaults for consumers

## Quickstart

```bash
bin/gatekit all --base origin/main     # everything changed since base
bin/gatekit python --paths src/        # one stack
bin/gatekit seam --pin <upstream-sha> --ledger docs/upstream-patches.md --ours-dirs ours/
```

Exit codes: 0 = pass/skip, 1 = findings, 2 = usage/config error (fail closed).

## Status

v0 under construction (writer→tests→review via lean-worker). Consumers: none wired
yet — see `docs/backlog.md`.
