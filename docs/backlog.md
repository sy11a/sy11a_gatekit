# Backlog — sy11a_gatekit

## Open

- [ ] post-v0 (from review r4/r5, spec §YAML out-of-scope list is the ruling):
      multi-line plain scalars, multi-line flow lists, bare `-` bullets with keys
      on following lines, quoted keys, `$(` spans across block-scalar line breaks
- [ ] mutmut weekly boundary-module slot — belongs to the CONSUMER repo's test
      cadence, not gatekit (document when the first consumer wires it)
- [ ] upstream contribution: template-injection LinterRule PR to j3ssie/osmedeus
      (needs an upstream-facing fork flow; operator word before any public PR)
- [ ] osv-scanner advisory gate (nightly, exit 128 must fail) — consumer-side
      wiring once the pin is verified

- [ ] non-x86_64 shellcheck sha256 entries (pins.json) — before gates run on
      other machines
- [ ] pyright per-repo strictness presets (configs/ base pyrightconfig) — when
      the first python-heavy consumer lands

## Done

- [x] 2026-12-16 ~21:50: r2 landed (pyright + osv + install script + CLI
      type-honestified, 93 tests, review rounds 6-8 APPROVE; pins osv verified;
      shellcheck sha256 on desk); consumer pin bumped, both CIs green

- [x] 2026-12-16: v0 merged (ad0ec58) after 5 review rounds (APPROVE); dogfood CI
      green; first consumer wired (sy11a/target-scout: gates workflow @pin +
      writer profile gate chain)


## Decisions

- 2026-12-16: kit created per operator word on sy11a/target-scout issue #1 (one
  multi-stack repo; sibling of the .NET analyzers, which stay untouched); fast
  linters only; architecture-test depth stays .NET-only (no python/go arch gates).
