# Frontier — uiux de-praxis-shaping (docs/uiux consolidation + drift ledger)

- [x] Where does uiux state live going forward? → all under `<root>/docs/uiux/` (committed docs, not `.praxis/`): `config.json`, `ui-library.md`, `ux-library.md`, `deferred-decisions.md`, `screenshots/` (manifest + pngs).
- [x] Config shape? → standalone flat JSON at `docs/uiux/config.json` — no `"uiux"` scope nesting; holds declarations only (`has_ui`, `ui_library`, `ux_library`).
- [x] Drift counters? → replaced by an append-only event ledger `docs/uiux/drift.log` (`drift` / `sync ui` / `sync ux` / `baseline` lines); counts derived by position relative to last sync marker; `library_drift` leaves config entirely.
- [x] Multi-dev merge semantics? → `merge=union` via committed `.gitattributes` line; out-of-order interleaving tolerated: drift landing before a concurrent sync marker is absorbed by that sync (correct by design; encode in a test).
- [x] Migration for existing roots? → one-shot migrate step in the bootstrap skill / CLI: move files, convert integer counters to a single `baseline ui=N ux=M` ledger line. NO permanent legacy-fallback reads in the package.
- [x] Design lease? → drop `.praxis/**` from `DESIGN_LEASE`; design phases touch only docs (covered by `docs/**`).
- [x] Keep drift in version control? → yes, operator confirmed (single dev; churn acceptable, now isolated to the union-merging ledger).
