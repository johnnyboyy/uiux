"""Proof that the per-unit `unit-close` hook delivers a REAL receipt to plugins
through the LIVE praxis close path — `conduct.close_unit` — with no hand-fired
hook standing in for it.

Ported off the deleted `run.run_unit` / `run.run_workflow` dispatch, which used
to fire `unit-close` with the WALKED WORKFLOW'S AGGREGATE receipt (whatever a
unit's phases had emitted, e.g. `evidence["ui-drift"]`) folded in under
`receipt["evidence"]`. That aggregate assembly died with `run_workflow` itself:
`conduct.close_unit`'s `_fire_unit_close` (see conduct.py) now fires with a
fixed, minimal receipt shape — `{"outcome": ..., "status": ..., "surfaced": [],
"evidence": {"note": note}}` — never a walked-phase aggregate. That is the same
substitution test_design_sync_e2e.py's module docstring already documents for
the hook itself; this file is the live-fire-path half of the same story.

Surviving subjects, re-driven through the real `conduct.close_unit` call:
  1. `conduct.close_unit` really fires `unit-close` to uiux — proven by an
     observable side effect a note-only receipt still produces: `_on_close`
     unconditionally computes and journals the "design-sync due"/cadence note
     (see `library_state.py`/`uiux_plugin._on_close`), so its presence proves
     the LIVE fire reached uiux's real hook, not a stand-in.
  2. A second, config-registered contributor rides the SAME event (the general
     per-unit seam) — proven with `_close_recorder`.
  3. `unit-close` fires exactly once per close — no separate assertion needed:
     `conduct.close_unit` has exactly one call site into `_fire_unit_close`
     (see conduct.py), so "exactly once" is structural, not a scenario to walk
     multiple dispatch paths for (the old run_unit/run_workflow double-dispatch
     risk that motivated a dedicated test no longer exists — there is only one
     path left).

Dropped entirely: the workflow-aggregate-carries-emitted-drift scenario (no
executor/emit seam survives to produce one — `run.Executor`, `run.Plan`, and
`run.run` are gone; grepping run.py for top-level class/def names shows only
`Receipt`, `Unit`, `Verdict`, `Verifier` remain) and the run-level BATCH `close` step
(distinct from `unit-close`) that `run.run` used to fire once per batch — there
is no batch-run construct left to drive it through.
"""

from __future__ import annotations

import conduct
import journal
import _close_recorder
from contributors import contributors_for

import config
from uiux import library_state, store


def _build_root(tmp_path, *, manifest=None, drift=None, with_recorder=False):
    root = tmp_path
    config.ensure(root)
    contribs = {"uiux": "uiux_plugin:make"}
    if with_recorder:
        contribs["recorder"] = "_close_recorder:make"
    config.write(root, "contributors", contribs)
    store.write(root, {"has_ui": "yes"})
    if drift is not None:
        from uiux import drift_ledger
        ui_d = int(drift.get("ui_drift", 0))
        ux_d = int(drift.get("ux_drift", 0))
        if ui_d or ux_d:
            drift_ledger.append_baseline(root, ui=ui_d, ux=ux_d)
    for name, body in (("ui-library.md", "# UI library\n\n## Button\n- token: color.primary\n"),
                       ("ux-library.md", "# UX library\n\n## Onboarding\n- three steps\n")):
        p = root / "docs" / "uiux" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    if manifest is not None:
        library_state.write_manifest(root, manifest)
    return root


def _fresh(screen, components=None):
    return {"screen": screen, "file": f"{screen}.png", "status": "fresh",
            "components": components or []}


def _frame_non_workflow_unit(root, unit_id, unit_of_work="close-e2e"):
    """Register a real one-task plan (so `conduct._find_unit` can reconstruct
    the `Unit` object `_fire_unit_close` hands the hook as `ctx.unit`) and frame
    it with no workflow — `_workflow_close_status` then returns None for it, so
    `conduct.close_unit` closes it ungated (mirrors praxis's own
    test_gate_blocks_walk.py::test_non_workflow_unit_close_ungated)."""
    conduct.register_plan(root, [{"id": unit_id, "intent": unit_of_work, "subject": "design"}])
    journal.append(root, "unit.proposed", unit=unit_id, unit_of_work=unit_of_work)
    journal.append(root, "unit.framed", unit=unit_id, unit_of_work=unit_of_work,
                   surface=None, delivery="inline")


# ════════════════════════════════════════════════════════════════════════════
# Scenario 1 — the receipt reaches uiux for real via conduct.close_unit.
# ════════════════════════════════════════════════════════════════════════════

def test_close_unit_delivers_receipt_to_uiux_live(tmp_path):
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": 1, "ux_drift": 1})
    assert {c.source for c in contributors_for(root)} == {"uiux"}

    _frame_non_workflow_unit(root, "u1")
    out = conduct.close_unit(root, unit_id="u1", note="closing")

    assert out == {"status": "closed", "unit": "u1"}

    # observable proof the LIVE fire reached uiux's real _on_close: it
    # unconditionally journals a design-sync cadence note off the current
    # drift/staleness state, which nothing but the hook itself can produce.
    due = [n for n in journal.notes(root) if n.get("body", "").startswith("design-sync")]
    assert due, journal.notes(root)
    note = due[-1]
    assert note["ui_drift"] == 1 and note["ux_drift"] == 1
    assert note["threshold"] == library_state.DRIFT_THRESHOLD


# ════════════════════════════════════════════════════════════════════════════
# Scenario 2 — a SECOND plugin rides the same per-unit event, exactly once.
# ════════════════════════════════════════════════════════════════════════════

def test_second_contributor_rides_unit_close_exactly_once(tmp_path):
    _close_recorder.reset()
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": 0, "ux_drift": 0}, with_recorder=True)
    assert {c.source for c in contributors_for(root)} == {"uiux", "recorder"}

    _frame_non_workflow_unit(root, "u1")
    conduct.close_unit(root, unit_id="u1", note="closing")

    closes = [r for r in _close_recorder.RECEIVED if r["step"] == "unit-close"]
    assert len(closes) == 1, _close_recorder.RECEIVED
    got = closes[0]
    assert got["unit"] == "u1"
    assert got["receipt"]["evidence"] == {"note": "closing"}
