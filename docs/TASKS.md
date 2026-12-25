# Current work checklist

Current truth: [PROJECT_STATE](PROJECT_STATE.md). Acceptance and sequence: [NEXT-AGENT](NEXT-AGENT.md), [CLI-V2](CLI-V2.md), [release gates](REMAINING-STAGES.md). Older checklists are preserved at immutable v2.0.0 and in Git.

## Completed
- [x] v2.0.0 Stable Core published; main/release tag verified, v1.0.0 preserved.
- [x] Owner fresh install/reboot of 1.0.1 candidate, both DEMO status connections verified; exact-release VPS upgrade not performed.
- [x] Develop branch v2.1 created at stable core.
- [x] Compact onboarding and CLI/dashboard development contract (A2-0027, documentation only).

## v2.1.x — development candidate 2.1.0rc1

Actual command surface, remaining gaps and deployment: [CLI implementation](CLI-V2-IMPLEMENTATION.md).
- [x] Inventory existing commands, capabilities, public compatibility and baseline benchmarks.
- [x] Thin `mt5` entrypoint and presentation; standard text/JSON/help, meaningful exit status, install/upgrade/rollback.
- [ ] System status, observer lifecycle, metadata logs, backup, clock/watchdog and live view implemented; full terminal ownership/lifecycle still open.
- [ ] Account book/observer commands implemented; verify connected DEMO and bounded history/rows; editing/retirement limited to never-selected records.
- [ ] Model config catalogue created with protected bindings, stable IDs; simulation/dry-run start/stop remains explicitly unsupported pending approved mapping.
- [x] Strategy catalogue/info/config/test via registry; existing Immediate/Spike provenance preserved; new strategies require defined policy/approval.
- [ ] Isolated service tests, CLI contracts, privilege/failure tests, integration/legacy regression, benchmark deltas and exact candidate CI.
- [ ] Owner read-only DEMO VPS validation, release approval; publish v2.1.0.

## v2.2.x — gated on v2.1.0
- [ ] Create separate development branch from v2.1.0.
- [ ] Read-only status, balance/equity, health, role/account, model/strategy view via same services; no synthetic balances.
- [ ] Safe settings/account CRUD/selection, model/strategy configuration; auth/authorization, local-only initial access, credential redaction and no order enablement.
- [ ] API/UI contract and error/refresh/reconnection tests, resource usage and latency comparison, owner verification and v2.2.0 release.

## Independent blockers / explicitly out of scope
- [ ] Qualifying independent UTC attestation and per-account advancing-tick/offset validation.
- [ ] Broker execution permission, live order latency, live pair/recovery/partial execution, emergency behavior: no connected order test until independently approved.
- [ ] Forced live crash, exactly tagged release fresh install/upgrade where required: owner-only separate review; don't infer from fixtures.
