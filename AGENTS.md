# sy11a_gatekit — Project Instructions

Deterministic multi-stack code gates for the sy11a desk: fast linters, pinned tools,
diff-scoped checks, stable exit codes. Stacks: Python (ruff, basedpyright), Go
(gofmt/staticcheck/seam gate), YAML workflows (template-injection check), Shell
(shellcheck), .NET (delegates to the existing `sy11a-lint`/`sy11a-arch` tools).
Design source: `docs/specs/gates.md` (from the ts-pair-001/002 verdicts archived in
`sy11a_targetScout/docs/research/pairing/`).

**Precedence:** this file > `docs/specs/` > upstream tool docs.

## Law

- **Deterministic gates:** every gate must produce the same verdict for the same
  input — tools pinned in `pins.json`, no wall-clock bytes in outputs, exit codes
  stable and documented. A gate that cannot be pinned does not enter the kit.
- **Fast first:** gate target < 10 s warm on a diff. Deep analysis (taint across
  functions, mutation testing) is explicitly OUT of the gate path — the assurance
  stack is container isolation → trusted-side re-validation → fuzz/mutation →
  static gates last (ts-pair-001 verdict).
- **Leak wall:** no engagement names, hosts, IPs, credentials in any tracked
  artifact; fixtures are synthetic only (example.com, RFC 5737/3849 addresses).
  Target-masking law applies
  (`~/Knowledge/homelab-sec/Reference/Target Name Masking.md`).
- **Language:** English in every tracked artifact.
- **Decision gate** (operator rule 2026-11-16, automatic triage 2026-11-20, every
  `~/Repository_v2` repo): findings outside the approved task are filed as GitHub
  issues here with `needs-decision` and are not worked on until triaged. New gate
  rules and gate loosening are reserved for the operator (`triage:operator`).
  Full text: sy11a_analyzers sy11a/sy11a_analyzers#1331.

## Wiring

- Gate spec (what each gate checks, exits, costs): `docs/specs/gates.md`
- Tool pins (the only place versions live): `pins.json` — every pin empirically
  verified before entry; unverified pins marked and must not ship in gates
- Shared configs: `configs/` (consumers copy or extend; gatekit never edits a
  consumer's config)
- Evidence: the pairing verdicts live in `sy11a_targetScout/docs/research/pairing/`
- Queue: `docs/backlog.md`
- Session handoff: `docs/handoff/next-session.md` (gitignored)
- Code work: writer (code-glm) → tests (claude-family) → review, via lean-worker
  (`.lean-worker/profiles.json`); the orchestrating session does not write
  production code
- **Dogfood:** gatekit gates itself — CI runs `bin/gatekit all` + pytest on this
  repo; a red self-gate blocks everything
