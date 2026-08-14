---
description: Operator-invoked staleness/drift pass — reads the working design-library state (screenshot staleness, per-library drift derived from the docs/uiux/drift.log ledger) via library_state, reports what's stale, and recommends/queues a design-sync. Never files a decision or appends ledger events on its own; that stays operator-gated.
disable-model-invocation: true
---

The root to check is: $ARGUMENTS — if not given, resolve it with
`ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`.

This is a **read + report** pass, not a sync itself. It surfaces what
`library_state.py` already tracks so the operator can decide whether to queue a
`design-sync` unit — it never marks anything stale/fresh, appends a drift or
sync event to the ledger, or files a design decision. Those are all
`uiux_plugin`'s `unit-close` hook's job, gated behind an actual sync unit
closing, and stay untouched here.

1. **Read the fact.** From this plugin's repo root (so `uiux` is importable —
   `CLAUDE_PLUGIN_ROOT` if set, else the checkout this SKILL.md lives in), run:
   ```
   python3 -c "
   import sys, json
   sys.path.insert(0, '${CLAUDE_PLUGIN_ROOT:-.}')
   from uiux import library_state
   print(json.dumps(library_state.evaluate('$ROOT')['facts']['library_state'], indent=2))
   "
   ```
   This is `library_state.evaluate` — the same deterministic fact the
   `library-state` phase computes for a live workflow. It has:
   - `libraries`: which of ui/ux/screenshots exist at all
   - `ui_drift` / `ux_drift`: pending drift per channel, folded from the
     append-only event ledger at `docs/uiux/drift.log` (drift events increment
     both channels; an accepted sync resets its channel). Threshold:
     `library_state.DRIFT_THRESHOLD`, currently 3.
   - `screenshots.stale` / `screenshots.stale_count` / `screenshots.any_stale`:
     the manifest's per-surface staleness
   - `eligibility`: which init/sync phases are currently eligible

2. **Report.** Summarize for the operator:
   - Screenshot staleness: which named surfaces are stale (from
     `screenshots.stale`), or "none stale."
   - Drift: `ui_drift`/`ux_drift` against the threshold — flag any library at
     or past it. If useful, `drift_ledger.drifted_since(root, "ui"|"ux")` names
     the exact screens/components a sync must scope to.
   - If `has_ui` is false, say so and stop; there's no design surface to sync.

3. **Recommend.** If any surface is stale or a drift channel is at/over
   threshold, recommend queuing a `design-sync` unit (the workflow
   `uiux_plugin.DESIGN_SYNC` routes screenshots EAGER, ui/ux THRESHOLD-gated —
   see `uiux_plugin.py`). Name which phase(s) it will land on
   (`screenshot-library-sync`, `ui-library-sync`, `ux-library-sync`) based on
   what's due. Do not queue or start the unit yourself — that's the operator's
   call.

4. **Optional: deferred decisions.** If useful context, also list open,
   non-blocking design questions (`docs/uiux/deferred-decisions.md`):
   ```
   python3 -m uiux.deferred_queue list --root "$ROOT"
   ```
   These are informational only — resolving one is a `resolve` call the
   operator makes, not something this pass does.
