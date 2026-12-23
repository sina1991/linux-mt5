# Linux MT5

- Communicate in Persian. Technical symbols and source code remain English.
- Read README.md, docs/architecture.md and docs/contracts.md before changes.
- Support simulator and MT5 bridge backends. Account type is user-selected and must not be an execution gate.
- Preserve identity, Terminal assignment and broker permissions for every account type.
- Developing broker I/O does not authorize executing trades in a user account or changing VPS services.
- Preserve the eight CLI units, versioned JSON contracts, account identity and unique assignment.
- Every entry must go through Risk, including direct CLI. Closing is a separate path.
- Preserve persistent request receipts. Unknown execution must never trigger automatic resend.
- Legacy signal provenance and immutable fixtures are documented in docs/legacy-signals.md. Preserve contrarian Prop direction for Immediate and momentum direction for Spike.
- Keep historical clock overrides in pure generation only. Dispatch must recheck current signal freshness and the entry session.
- Pair execution is non-atomic. Keep review/reservation state when either leg is uncertain.
- Keep operator-observed phase books separate from verified broker receipts. Phase Preview is a policy calculation and must never authorize orders by itself.
- Keep runtime dependencies standard-library-only for the simulator. No credentials in files, logs or arguments.
- Run PYTHONPATH=src python3 -m unittest discover -s tests -v after behavior changes.
- Update README, docs and CHANGELOG for changed behavior; report local tests separately from live MT5 tests.
- Source migration reference and remaining work are in docs/legacy-baseline.md and docs/roadmap.md.

- Update docs/AGENT-HANDBOOK.md on every release and behavior change; maintain the narrative and regenerate the API index with python3 scripts/update_handbook.py. CI checks the index with --check.
- Pair V2 is a release candidate. Keep v1 compatibility, and never describe fake broker tests as live MT5 verification.

## Mandatory modularity for every task
- Preserve independent responsibilities in every implementation, fix, test and documentation update. Keep orchestration, pure policy, accounting, reporting, storage and broker adapters separate.
- Exchange explicit contracts. Keep CLI routing thin. Never import an orchestration layer from a lower layer. Keep tracking read-only and usable with no trading runtime or credentials.
- Test each changed component independently and exercise affected integrations. Update the dependency map and tests/test_module_boundaries.py whenever the architecture changes.
- Keep strategy signal-only independent of all trade execution, reservation and phase mutations. Manual side selection is display-only.
- Respect per-account dry_run at the transport boundary. Default V2 previews both legs if either is protected. Only explicit chain account routing can dispatch to the unprotected leg. Preserve paper-only fail-closed checks and never promote simulated P&L to broker evidence. Keep saved previews and manual comparisons outside execution and settlement ledgers.
- Start with docs/REMAINING-STAGES.md and refresh it alongside the handbook on every update. Keep offline checks, Ubuntu deployment and connected demo evidence separate.
- Read docs/NEXT-AGENT.md and docs/RC6-OPERATIONS.md. Refresh the handoff on each update. Keep peer decisions in units/pair_supervisor.py outside both account controllers. Preserve native brackets, independent normal exits, durable emergency gates and explicit synchronized compatibility.
- Keep RC7 manual observation opt-in, read-only at the MT5 boundary and isolated from pair decisions and phase settlement. Update docs/RC7-MANUAL.md and tests/test_manual.py for changes.
- Keep timing outside receipt keys, preserve database durability and test old-ledger migration and recovery. Report simulator and connected measurements separately in docs/RC8-LATENCY.md.
