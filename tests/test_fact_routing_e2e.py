"""Proof that the fact-predicate routing fix holds, re-driven through the
surviving `phase_walk` resumable walk (tests/_walk.py) after the praxis engine
cut retired `run.run_unit` / `workflow_run.run_workflow`.

Two scenarios (the regime error + the bootstrap ordering) still have a subject
and are re-driven here:

  1. THE REGRESSION (must be GREEN): the original regime error was a feature unit
     with UI/UX libraries present but NO screenshot manifest misrouting into
     `screenshot-capture`. With the fact-predicate edges + facts-only
     `library_state.evaluate`, `feature-design` must route library-state -> plan.

  2. BOOTSTRAP ORDERING via fact predicates: bare `has_ui:yes` root walks
     ui-library-init -> (ui present) screenshot-capture -> (manifest present)
     ux-library-init -> (all present) the explicit `pass -> close` exit.

Dropped entirely: the original scenario 3 ("failures still announced") drove a
throwaway workflow whose dead-end fact edge had no matching predicate and no
default, asserting `phase.route_unmatched` was journaled (and, with
`stall-on-unmatched-route`, that the walk stalled via `phase.stalled`). That
whole no-match/stall observability layer lived only in `workflow_run`; grepping
the current praxis tree for `route_unmatched`, `stall-on-unmatched-route`,
`phase.stalled`, and `no-match` turns up zero hits outside the pre-cut plugin
tree, i.e. the subject itself — not just the plumbing — is gone. `phase_walk`'s
own equivalent (an edge with no match) is exercised by `_walk.drive` returning
"halted" with no exception, which the surviving `test_gate_blocks_walk.py` in
praxis already covers for the general (non-uiux) case; nothing uiux-specific
survives to re-drive.
"""

from __future__ import annotations

import run as R
import uiux_plugin
from situation import Situation

from uiux import library_state, store
from _walk import drive


def _build_root(tmp_path, *, ui=False, ux=False, screenshots=False, drift=None) -> "Path":
    from pathlib import Path
    root = Path(tmp_path)
    store.ensure(root)
    uiux_cfg = {"has_ui": "yes"}
    if drift is not None:
        uiux_cfg["library_drift"] = {"since_last_sync": drift}
    store.write(root, uiux_cfg)
    if ui:
        _write_ui(root)
    if ux:
        _write_ux(root)
    if screenshots:
        library_state.write_manifest(root, [
            {"screen": "settings", "file": "settings.png", "status": "fresh",
             "components": ["Button"]}])
    return root


def _write_ui(root):
    from pathlib import Path
    p = Path(root) / "docs" / "design" / "ui-library.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# UI library\n\n## Button\n- token: color.primary\n")


def _write_ux(root):
    from pathlib import Path
    p = Path(root) / "docs" / "design" / "ux-library.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# UX library\n\n## Onboarding\n- three steps\n")


def _write_manifest(root):
    library_state.write_manifest(root, [
        {"screen": "settings", "file": "settings.png", "status": "fresh",
         "components": ["Button"]}])


def _sit(root):
    return Situation(task_kind="change", intent="fact-routing-e2e", subject="design",
                     root=str(root))


_counter = iter(range(1, 10_000))


def _drive(root, wf):
    # a fresh unit id per call: phase_walk's cursor is journal-derived per unit
    # id, so reusing one id across drives on the same root would resume the
    # prior walk instead of starting a new one at library-state.
    unit = R.Unit(f"u{next(_counter)}", _sit(root))
    return drive(root, unit, wf)


# ════════════════════════════════════════════════════════════════════════════
# Scenario 1 — THE REGRESSION: libraries present, NO manifest, low drift.
# The original regime error was this unit misrouting into screenshot-capture.
# ════════════════════════════════════════════════════════════════════════════

def test_regression_feature_libs_present_no_manifest_routes_to_plan(tmp_path):
    root = _build_root(tmp_path, ui=True, ux=True, screenshots=False, drift=0)

    visited, status = _drive(root, uiux_plugin.FEATURE_DESIGN)

    # library-state -> plan, NOT screenshot-capture (the fixed regime error).
    assert visited[0] == "library-state"
    assert visited[1] == "plan"
    assert "screenshot-capture" not in visited


# ════════════════════════════════════════════════════════════════════════════
# Scenario 2 — BOOTSTRAP ORDERING via fact predicates, driven iteratively.
# Each drive is an independent walk on a fresh unit; the library files are
# created between drives (nothing authors them automatically).
# ════════════════════════════════════════════════════════════════════════════

def test_bootstrap_ordering_via_predicates(tmp_path):
    # step 1: bare root -> ui-library-init FIRST (library absence predicate).
    root = _build_root(tmp_path)
    visited, status = _drive(root, uiux_plugin.DESIGN_BOOTSTRAP)
    assert visited[0] == "library-state"
    assert visited[1] == "ui-library-init"

    # step 2: ui exists, no manifest -> screenshot-capture next (declaration order).
    _write_ui(root)
    visited, status = _drive(root, uiux_plugin.DESIGN_BOOTSTRAP)
    assert visited[1] == "screenshot-capture"

    # step 3: ui + manifest exist, no ux -> ux-library-init next.
    _write_manifest(root)
    visited, status = _drive(root, uiux_plugin.DESIGN_BOOTSTRAP)
    assert visited[1] == "ux-library-init"

    # step 4: all present -> the explicit `pass -> close` exit.
    _write_ux(root)
    visited, status = _drive(root, uiux_plugin.DESIGN_BOOTSTRAP)
    assert visited == ["library-state", "close"]
    assert status == "complete"
