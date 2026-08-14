"""§5 — the two workflows' fact-predicate routing out of `library-state`.

Ported off the deleted `workflow_run.run_workflow`/stub-executor drive onto the
surviving `phase_walk` resumable walk (see tests/_walk.py), so the real
`_choose_edge` predicate tier still evaluates the genuine `library_state.evaluate`
facts. Asserts the first hop out of `library-state` for each library/drift
configuration, plus the regression guard for the fixed bug (a missing manifest
must NOT misroute a feature).

Dropped: `_unmatched`/`phase.route_unmatched` assertions — see
test_design_sync_routing.py's module docstring for why that mechanism has no
surviving subject.
"""

import registry
import run as R
import uiux_plugin
from situation import Situation

from uiux import store
from _walk import drive


def _sit(root):
    return Situation(task_kind="change", intent="route", subject="design", root=str(root))


def _setup(root, **uiux_cfg):
    store.ensure(root)
    store.write(root, uiux_cfg)


def _write_ui(root):
    p = root / "docs" / "uiux" / "ui-library.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# UI library\n")


def _write_ux(root):
    p = root / "docs" / "uiux" / "ux-library.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("# UX library\n")


def _write_manifest(root):
    from uiux import library_state
    m = library_state.manifest_path(root)
    m.parent.mkdir(parents=True, exist_ok=True)
    m.write_text("# screenshots\n")


def _bootstrap():
    return uiux_plugin.DESIGN_BOOTSTRAP


def _feature():
    return uiux_plugin.FEATURE_DESIGN


def _run(root, wf):
    unit = R.Unit("u1", _sit(root))
    return drive(root, unit, wf)


# ── design-bootstrap: route on library-absence ─────────────────────────────────

def test_bootstrap_bare_root_routes_to_ui_init(tmp_path):
    _setup(tmp_path, has_ui="yes")
    visited, status = _run(tmp_path, _bootstrap())
    assert visited[0] == "library-state"
    assert visited[1] == "ui-library-init"


def test_bootstrap_ui_present_no_manifest_routes_to_screenshot(tmp_path):
    _setup(tmp_path, has_ui="yes")
    _write_ui(tmp_path)
    visited, status = _run(tmp_path, _bootstrap())
    # ui present, no manifest, no ux -> screenshot BEFORE ux (declaration order).
    assert visited[1] == "screenshot-capture"


def test_bootstrap_ui_and_screenshots_present_routes_to_ux(tmp_path):
    _setup(tmp_path, has_ui="yes")
    _write_ui(tmp_path)
    _write_manifest(tmp_path)
    visited, status = _run(tmp_path, _bootstrap())
    assert visited[1] == "ux-library-init"


def test_bootstrap_all_present_exits_to_close(tmp_path):
    _setup(tmp_path, has_ui="yes")
    _write_ui(tmp_path)
    _write_ux(tmp_path)
    _write_manifest(tmp_path)
    visited, status = _run(tmp_path, _bootstrap())
    assert visited == ["library-state", "close"]   # explicit pass -> close exit
    assert status == "complete"


# ── feature-design: drift-gated sync, screenshots NOT wired ────────────────────

def _append_drifts(root, n):
    from uiux import drift_ledger
    for i in range(n):
        drift_ledger.append_drift(root, unit=f"u{i}")


def test_feature_drift_below_threshold_routes_to_plan(tmp_path):
    _setup(tmp_path, has_ui="yes")
    _append_drifts(tmp_path, 2)
    _write_ui(tmp_path)
    _write_ux(tmp_path)
    _write_manifest(tmp_path)
    visited, status = _run(tmp_path, _feature())
    assert visited[0] == "library-state"
    assert visited[1] == "plan"


def test_feature_drift_at_threshold_no_longer_routes_to_ui_sync(tmp_path):
    """Piggyback removed (spec §4): feature-design no longer branches to a ui-sync at
    threshold — library-state's sole route out is `pass -> plan`. The at-threshold sync
    behavior now lives in test_design_sync_routing.py."""
    _setup(tmp_path, has_ui="yes")
    _append_drifts(tmp_path, 3)
    _write_ui(tmp_path)
    _write_ux(tmp_path)
    _write_manifest(tmp_path)
    visited, status = _run(tmp_path, _feature())
    assert visited[0] == "library-state"
    assert visited[1] == "plan"
    assert "ui-library-sync" not in visited


def test_feature_missing_manifest_low_drift_still_routes_to_plan(tmp_path):
    """Regression guard for the fixed bug: a missing screenshot manifest must NOT
    misroute a feature to screenshot-capture."""
    _setup(tmp_path, has_ui="yes")
    _write_ui(tmp_path)
    _write_ux(tmp_path)
    # no manifest written -> libraries.screenshots == False
    visited, status = _run(tmp_path, _feature())
    assert visited[1] == "plan"
    assert "screenshot-capture" not in visited


# ── both workflows validate against the merged phase table ─────────────────────

def test_both_workflows_validate(tmp_path):
    contributor = uiux_plugin.make(str(tmp_path))
    phases = registry.resolve_phases(str(tmp_path), [contributor])
    for w in contributor.workflows():
        assert registry.validate_workflow(w, phases) == [], w.name
