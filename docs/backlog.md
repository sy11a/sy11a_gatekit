# Backlog — sy11a_gatekit

## Open

- [ ] **writer leg: bin/gatekit CLI v0** — implement docs/specs/gates.md
      (python/go/seam/yaml/shell/dotnet/all), stdlib-only
- [ ] **tests leg: tests/test_gatekit.py + synthetic fixtures** — good/bad per
      stack, exit-code assertions; writer must not touch tests/
- [ ] review leg over the writer run, then fix rounds
- [ ] CI: .github/workflows/ci.yml green on this repo (dogfood)
- [ ] consumer wiring: sy11a_targetScout profiles.json gate + .github/workflows
      (checkout gatekit@pin), UPSTREAM_PIN file + ledger Budget column
- [ ] verify staticcheck 2026.2.2 by running it once on desk (pins.json note)
- [ ] verify osv_scanner pin empirically before any advisory gate wires it
      (marked unverified in pins.json)
- [ ] tools/install-shellcheck.sh (pinned release bootstrap)
- [ ] mutmut weekly boundary-module slot — belongs to the CONSUMER repo's test
      cadence, not gatekit (document in gates.md §Consumer when first consumer lands)
- [ ] upstream contribution: template-injection LinterRule PR to j3ssie/osmedeus
      (needs an upstream-facing fork flow; operator word before any public PR)

## Decisions

- 2026-12-16: kit created per operator word on sy11a/target-scout issue #1 (one
  multi-stack repo; sibling of the .NET analyzers, which stay untouched); fast
  linters only; architecture-test depth stays .NET-only (no python/go arch gates).
