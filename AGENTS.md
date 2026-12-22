# Linux MT5

- Communicate in Persian. Technical symbols and source code remain English.
- Read README.md, docs/architecture.md and docs/contracts.md before changes.
- This checkout is simulator-only. Do not silently add MT5, Wine, VPS or broker I/O.
- Preserve the eight CLI units, versioned JSON contracts, account identity and unique assignment.
- Every entry must go through Risk, including direct CLI. Closing is a separate path.
- Preserve persistent request receipts. Unknown execution must never trigger automatic resend.
- Pair execution is non-atomic. Keep review/reservation state when either leg is uncertain.
- Keep runtime dependencies standard-library-only for the simulator. No credentials in files, logs or arguments.
- Run PYTHONPATH=src python3 -m unittest discover -s tests -v after behavior changes.
- Update README, docs and CHANGELOG for changed behavior; report local tests separately from live MT5 tests.
- Source migration reference and remaining work are in docs/legacy-baseline.md and docs/roadmap.md.
