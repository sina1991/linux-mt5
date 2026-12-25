# Synthetic CLI inputs (no broker)

These inputs are generated from the existing deterministic regression fixtures; they are not broker history or strategy performance claims. Use only in offline management/simulation. Do not copy real account credentials into them.

- `twoside-replay.json`: schema 2.0 EURUSD price replay; model type twoside, PROP volume 0.80, explicit synthetic entry event. Not an automatically generated model signal.
- `spike-preview.json`: fixed historical XAUUSD M1 synthetic snapshot, model type twoside, volume 0.10. Match the historical observation time shown in the CLI guide to reproduce the fixture.
