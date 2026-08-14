# Barrier — uiux de-praxis-shaping (append-only during implementation)

The contract is observable behavior; how modules are organized internally is the
implementer's call. Acceptance = `python3 -m pytest -q` green from the repo root
(sibling praxis checkout at `../praxis` per tests/conftest.py), including
`tests/test_barrier_contract.py` (the integration-contract tests authored here).

## B1 — one owned directory
All state the plugin owns lives under `<root>/docs/uiux/`:
`config.json`, `ui-library.md`, `ux-library.md`, `deferred-decisions.md`,
`screenshots/manifest.md`, `screenshots/*.png`, `drift.log`.
Nothing the package reads or writes lives under `<root>/.praxis/`.

## B2 — standalone flat config
`uiux.store.read/write/ensure(root)` operate on `docs/uiux/config.json` as flat
JSON (no `"uiux"` scope key). `write` merges keys and preserves ones it wasn't
given. Config holds declarations only: `has_ui`, `ui_library`, `ux_library` —
never drift state.

## B3 — retargeted defaults
`library_state.DEFAULT_UI_LIBRARY == "docs/uiux/ui-library.md"`,
`DEFAULT_UX_LIBRARY == "docs/uiux/ux-library.md"`; manifest at
`docs/uiux/screenshots/manifest.md`; screenshots dir `docs/uiux/screenshots`;
`deferred_queue.queue_path(root)` → `docs/uiux/deferred-decisions.md`.
Existing behavior (eligibility table, manifest read/write/stale/fresh, queue
lint/list/resolve) unchanged apart from location.

## B4 — drift ledger replaces counters
`uiux/drift_ledger.py` (praxis-free) owns `docs/uiux/drift.log`, append-only,
one event per line:
```
YYYY-MM-DD drift [unit=… phase=… screens=a,b components=c,d]
YYYY-MM-DD sync ui [unit=…]
YYYY-MM-DD sync ux [unit=…]
YYYY-MM-DD baseline ui=N ux=M
```
API: `ledger_path(root)`, `append_drift(root, **meta)`,
`append_sync(root, which)` (`which ∈ {"ui","ux"}`),
`append_baseline(root, ui, ux)`, `counts(root) -> (ui, ux)`,
`drifted_since(root, which) -> {"screens": [...], "components": [...]}`.
Counts are a fold in line order: `baseline` sets, `drift` increments both
channels, `sync <ch>` resets that channel to 0. Unknown/blank/comment lines are
ignored, never fatal.

## B5 — union-merge semantics
The ledger is line-position ordered, not date ordered: a `drift` line appearing
before a concurrent `sync` marker (as a `merge=union` interleave can produce) is
absorbed by that sync. Encoded as a contract test, not special-cased code.

## B6 — derived facts
`library_state.evaluate` exposes `ui_drift`/`ux_drift`/`drift` derived from the
ledger; `DRIFT_THRESHOLD` semantics unchanged. No `library_drift` key is read
from or written to config anywhere.

## B7 — adapter writes events, not integers
`uiux_plugin`'s `unit-close` hook: a drifting close appends exactly one `drift`
line (carrying unit/phase/screens/components meta); an accepted
`ui-library-sync` close appends `sync ui`; accepted `ux-library-sync` appends
`sync ux`; accepted `screenshot-library-sync` still marks captured screens
fresh. The close-note cadence report reflects ledger-derived counts.

## B8 — lease
`DESIGN_LEASE` contains no `.praxis/**` entry; `docs/uiux/**` paths are covered
by the lease's globs.

## B9 — shape hygiene
The string `.praxis` appears nowhere in `uiux/*.py`, `uiux_plugin.py`, or
`skills/*/SKILL.md` (code or prose). README's working-state story matches the
new shape.

## B10 — migration + merge driver, documented and scripted
A one-shot migrate path exists (bootstrap-skill step and/or CLI subcommand):
old `.praxis/config.json` `uiux` scope → `docs/uiux/config.json`;
`.praxis/uiux/{screenshots,deferred-decisions.md}` → `docs/uiux/`;
`docs/design/*.md` → `docs/uiux/`; integer counters → one `baseline` line.
No permanent legacy-fallback reads in the package. Bootstrap seeds/verifies
`docs/uiux/drift.log merge=union` in the target root's `.gitattributes`.

## Additions (append-only; proposed by implementers, approved by orchestrator)
- (none yet)
