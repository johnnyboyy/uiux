"""Verification of the uiux design-sync flow — feature -> staleness -> recommend
-> surgical-sync loop, and the blast-radius hop.

Ported off the deleted `run.run_unit` -> `registry.resolve_workflows` ->
`workflow_run.run_workflow` live drive. Two seams survive the praxis engine cut
and are used here for real, nothing stubbed:

  * routing — re-driven through the surviving `phase_walk` resumable walk (see
    tests/_walk.py), which still evaluates the real fact-predicate edges over
    the real `library_state.evaluate`.
  * the `unit-close` hook — fired directly via a hand-built `HookContext`
    (`uiux_plugin.make(root)._on_close(ctx)`), the same seam
    test_uiux_hooks.py and (the surviving half of) test_design_sync_routing.py
    already use. This is a deliberate, not incidental, substitution: the piece
    that died with `workflow_run` is the AUTOMATIC threading of a walked
    workflow's aggregate receipt into the live `unit-close` fire (core no
    longer assembles that aggregate at all — `conduct.close_unit`'s
    `_fire_unit_close` fires with `{"evidence": {"note": note}}`, not a
    walked-phase aggregate). The *hook's own behavior* given a receipt — stale
    marking, drift bump/reset, the cadence note — has a live, undiminished
    subject and is exercised directly instead.

Dropped: `_unmatched`/`phase.route_unmatched` assertions (see
test_fact_routing_e2e.py's module docstring for why).
"""

from __future__ import annotations

from pathlib import Path

import journal
import run as R
import uiux_plugin
from contributors import HookContext
from situation import Situation

from uiux import library_state, store
from _walk import drive

TH = library_state.DRIFT_THRESHOLD


def _build_root(tmp_path, *, ui=True, ux=True, manifest=None, drift=None) -> Path:
    root = Path(tmp_path)
    store.ensure(root)
    store.write(root, {"has_ui": "yes"})
    if drift is not None:
        from uiux import drift_ledger
        ui_d = int(drift.get("ui_drift", 0))
        ux_d = int(drift.get("ux_drift", 0))
        if ui_d or ux_d:
            drift_ledger.append_baseline(root, ui=ui_d, ux=ux_d)
    if ui:
        p = root / "docs" / "uiux" / "ui-library.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# UI library\n\n## Button\n- token: color.primary\n")
    if ux:
        p = root / "docs" / "uiux" / "ux-library.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# UX library\n\n## Onboarding\n- three steps\n")
    if manifest is not None:
        library_state.write_manifest(root, manifest)
    return root


def _fresh(screen, components=None):
    return {"screen": screen, "file": f"{screen}.png", "status": "fresh",
            "components": components or []}


def _stale(screen, components=None):
    return {"screen": screen, "file": f"{screen}.png", "status": "stale",
            "components": components or []}


def _statuses(root):
    return {e["screen"]: e["status"] for e in library_state.read_manifest(root)}


def _sit(root):
    return Situation(task_kind="change", intent="design-sync-e2e", subject="design",
                     root=str(root))


class _Unit:
    """A minimal unit with a `situation` carrying phase_name/targets — what the
    close hook reads off `ctx.unit.situation` (mirrors run's Unit shape)."""

    def __init__(self, uid, phase_name=None, targets=None):
        self.id = uid
        self.situation = Situation(task_kind="change", intent="close", subject="design",
                                   phase_name=phase_name, targets=targets or [])


def _route(root, wf):
    unit = R.Unit("u1", _sit(root))
    return drive(root, unit, wf)


def _fire_close(root, *, phase_name, receipt, targets=None, uid="close-u"):
    """Fire uiux's `unit-close` hook directly with a receipt-bearing HookContext
    whose payload is nested under `evidence`, exactly as core delivers it."""
    ctx = HookContext(root=root, step="unit-close",
                      unit=_Unit(uid, phase_name=phase_name, targets=targets),
                      receipt={"evidence": receipt})
    uiux_plugin.make(root)._on_close(ctx)


def _verb_line(contribs, needle="Recapture ONLY"):
    """The surgical recapture verb line out of the screenshot-sync contribution."""
    body = "\n".join(c.body for c in contribs)
    return [ln for ln in body.splitlines() if needle in ln][0]


def _contribute_at(root, phase_name, targets=None):
    sit = Situation(task_kind="change", intent="x", subject="design",
                    phase_name=phase_name, targets=targets or [])
    return uiux_plugin.make(root).contribute(sit)


# ════════════════════════════════════════════════════════════════════════════
# Scenario 1 — feature -> staleness -> recommend
# ════════════════════════════════════════════════════════════════════════════

def test_feature_routes_to_plan_and_close_marks_stale_bumps_drift_and_recommends(tmp_path):
    # a couple of FRESH surfaces; drift at 0.
    root = _build_root(tmp_path, manifest=[_fresh("settings"), _fresh("home")],
                       drift={"ui_drift": 0, "ux_drift": 0})

    # routing: feature-design walks library-state -> plan (never a sync piggyback).
    visited, status = _route(root, uiux_plugin.FEATURE_DESIGN)
    assert visited[:2] == ["library-state", "plan"]
    assert "ui-library-sync" not in visited

    # the close hook, given a drift receipt touching ONE surface (what the
    # `implement` phase would emit): marks that surface stale, sibling stays fresh.
    _fire_close(root, phase_name="implement", targets=["Button"],
               receipt={"ui-drift": {"screens": ["settings"], "components": ["Button"]}})

    st = _statuses(root)
    assert st["settings"] == "stale"
    assert st["home"] == "fresh"

    # both drift counters bumped (ui-drift receipt carries no ux signal -> conservative).
    ui_d, ux_d = library_state._drift_counts(root)
    assert (ui_d, ux_d) == (1, 1)

    # a "design-sync due" cadence note was surfaced (per-library, screenshots N stale).
    due = [n for n in journal.notes(root) if n.get("body", "").startswith("design-sync due")]
    assert due, journal.notes(root)
    note = due[-1]
    assert "screenshots (1 stale)" in note["body"]
    assert note["screenshots_stale"] == 1
    assert note["ui_drift"] == 1 and note["ux_drift"] == 1


# ════════════════════════════════════════════════════════════════════════════
# Scenario 2 — design-sync surgical + eager (routing + composed disclosure)
# ════════════════════════════════════════════════════════════════════════════

def test_design_sync_eager_surgical_then_freshens(tmp_path):
    # one stale surface, a fresh sibling; ui/ux drift BELOW threshold.
    root = _build_root(tmp_path, manifest=[_stale("settings"), _fresh("home")],
                       drift={"ui_drift": 1, "ux_drift": 1})

    # EAGER: routes library-state -> screenshot-library-sync (NOT ui/ux — sub-threshold).
    visited, status = _route(root, uiux_plugin.DESIGN_SYNC)
    assert visited[0] == "library-state"
    assert visited[1] == "screenshot-library-sync"
    assert "ui-library-sync" not in visited
    assert "ux-library-sync" not in visited

    # the composed screenshot-sync contribution is SURGICAL: the recapture line names
    # ONLY the stale surface, never the fresh sibling.
    sync_c = _contribute_at(root, "screenshot-library-sync")
    verb = _verb_line(sync_c)
    assert "settings" in verb
    assert "home" not in verb          # surgical — the fresh sibling is NOT recaptured

    # an accepted screenshot-sync close freshens exactly the reshot surface.
    _fire_close(root, phase_name="screenshot-library-sync",
                receipt={"decision": {"accept": True},
                         "screenshots": {"captured": ["settings"]}})
    assert _statuses(root) == {"settings": "fresh", "home": "fresh"}


# ════════════════════════════════════════════════════════════════════════════
# Scenario 3 — threshold routing (ui / ux / all-clean)
# ════════════════════════════════════════════════════════════════════════════

def test_design_sync_ui_threshold_routes_ui(tmp_path):
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": TH, "ux_drift": 0})
    visited, status = _route(root, uiux_plugin.DESIGN_SYNC)
    assert visited[:2] == ["library-state", "ui-library-sync"]


def test_design_sync_ux_threshold_routes_ux(tmp_path):
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": 0, "ux_drift": TH})
    visited, status = _route(root, uiux_plugin.DESIGN_SYNC)
    assert visited[:2] == ["library-state", "ux-library-sync"]


def test_design_sync_all_clean_exits_close(tmp_path):
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": 0, "ux_drift": 0})
    visited, status = _route(root, uiux_plugin.DESIGN_SYNC)
    assert visited == ["library-state", "close"]
    assert status == "complete"


# ════════════════════════════════════════════════════════════════════════════
# Scenario 4 — piggyback gone: feature-design never branches to a sync
# ════════════════════════════════════════════════════════════════════════════

def test_feature_design_over_threshold_still_routes_plan(tmp_path):
    # ui_drift well over threshold — under the OLD piggyback this would sync.
    root = _build_root(tmp_path, manifest=[_fresh("settings")],
                       drift={"ui_drift": TH + 2, "ux_drift": TH + 2})
    visited, status = _route(root, uiux_plugin.FEATURE_DESIGN)
    assert visited[:2] == ["library-state", "plan"]     # NOT ui-library-sync
    assert "ui-library-sync" not in visited
    assert "ux-library-sync" not in visited


# ════════════════════════════════════════════════════════════════════════════
# Scenario 5 — blast radius: a global/tokens flag fans out to EVERY surface
# ════════════════════════════════════════════════════════════════════════════

def test_blast_radius_global_flag_full_recapture(tmp_path):
    # three FRESH surfaces, drift below threshold.
    root = _build_root(tmp_path,
                       manifest=[_fresh("settings"), _fresh("home"), _fresh("profile")],
                       drift={"ui_drift": 0, "ux_drift": 0})

    # a close carrying a `global` flag marks ALL manifest surfaces stale (blast radius).
    _fire_close(root, phase_name="implement", receipt={"ui-drift": {"global": True}})
    assert set(_statuses(root).values()) == {"stale"}          # every surface stale

    # design-sync then routes EAGER and the recapture set covers the WHOLE surface set
    # (full-recapture path — all surfaces named in the surgical verb line).
    visited, status = _route(root, uiux_plugin.DESIGN_SYNC)
    assert visited[:2] == ["library-state", "screenshot-library-sync"]
    verb = _verb_line(_contribute_at(root, "screenshot-library-sync"))
    for screen in ("settings", "home", "profile"):
        assert screen in verb, verb

    # a `tokens` flag is the same blast-radius trigger.
    root2 = _build_root(tmp_path / "r2",
                        manifest=[_fresh("a"), _fresh("b")], drift={"ui_drift": 0, "ux_drift": 0})
    _fire_close(root2, phase_name="implement", receipt={"ui-drift": {"tokens": True}})
    assert set(_statuses(root2).values()) == {"stale"}
