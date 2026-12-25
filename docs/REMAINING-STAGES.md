# Remaining stages and release gates

Version 2.1.0 release tree is prepared; check GitHub for publication. rc3 owner upgrade/startup/rollback verified. Open items and actual behavior are in [CLI implementation](CLI-V2-IMPLEMENTATION.md).

See [TASKS](TASKS.md) for active checklist and [NEXT-AGENT](NEXT-AGENT.md) for development sequence. Only current gates here; RC-era plan remains available at v2.0.0.

| Gate | Required evidence |
|---|---|
| 2.1 core contract | Every supported command has help, actual behavior, correct errors, stable JSON schema; legacy CLI compatibility; no stub/fabricated broker state |
| Modularity | Independent admin, accounts, models, strategies, execution, Risk, Time, reporting/storage; module boundary tests; dashboard not in hot path |
| Safety | No secret leakage, no role ambiguity, no account replacement/removal with unresolved exposure/receipts, no live/demo orders enabled, manual stop/boot holds preserved; partition/partial/unknown fail closed |
| Performance | Comparable before/after warm read-only and simulator measurements, p50/p95/p99/max, CPU/RSS, throughput and leg skew where relevant. Report sample size, shared resources and broker/network separately; no unjustified regression or hard realtime promise |
| Release artifact | Consistent package/CLI/banner version and installer/upgrade/rollback docs; local focused and full regressions; exact SHA CI both workflows including Pair Stress; no generated-doc drift |
| v2.1.0 promotion | rc3 owner coordinated upgrade/rollback and documented CLI checks completed; final tree version/pin/docs only. Exact final SHA CI and owner approval of documented scope required; exact final VPS fresh install/upgrade is separate evidence. Never run broker orders. Keep `main` and previous tags until gates pass |
| v2.2.0 promotion | v2.1 stable ancestor; lightweight UI + shared management API, auth and privacy, no public exposure by default, error/refresh tests, resource benchmarks, owner acceptance and CI |

UTC and independent offset validation are separate from read-only management readiness. Keep `CLOCK_EVIDENCE_MISSING` entry gate closed; stale quote does not itself invalidate a fresh authenticated account balance. Protective exits/reconciliation remain independent of entry gate. Release labels describe management readiness, not authorized or verified live trading.

If a gate fails, report exact SHA, reason, evidence and next action; fix the smallest relevant component and retest, do not reset user data or release flags. No new stable tag until approved evidence. Existing VPS uses [coordinated upgrade](COORDINATED-DEPLOYMENT.md), not fresh bootstrap.
