"""End-to-end verification of the seams that don't have a subject anywhere else
in this suite: the docs-only edit lease enforced through the real `gate`, and
corpora composing uiux's OWNED design domains when registered alongside it.

Ported off the deleted `run.run_unit` -> `registry.resolve_workflows` ->
`workflow_run.run_workflow` live drive (see tests/_walk.py's module docstring
for the general substitution: `phase_walk.next_phase`/`record_phase`, driven by
`tests/_walk.py::drive`, is the surviving resumable walk).

Two scenarios from the original file are DROPPED as duplicates once re-driven
through the surviving walker, not because their subject died:
  * bootstrap routing (`library-state` -> `ui-library-init` first; re-evaluating
    to `screenshot-capture` once `ui-library.md` exists) — the routing itself is
    already covered, driven the same way, by
    test_uiux_routing.py::test_bootstrap_bare_root_routes_to_ui_init and
    ::test_bootstrap_ui_present_no_manifest_routes_to_screenshot, and by
    test_fact_routing_e2e.py::test_bootstrap_ordering_via_predicates. The
    original's extra checks were on `run_workflow`'s `out["phases"]` return
    shape (dead) and on a `phase.facts` journal event (renamed away — see
    `phase_walk.record_phase`, which journals the same facts under
    `phase.recorded`'s `facts` field, a plumbing detail praxis's own
    `phase_walk` suite already covers, not a uiux-specific subject).
  * the design-sync divergent-disclosure combo (`design-sync` routes to
    `ui-library-sync`, and that phase's disclosure is a curated pin + anti-mean,
    not the full library) — routing is covered by
    test_design_sync_routing.py/test_design_sync_e2e.py's threshold tests, and
    the disclosure shape by
    test_uiux_contribute.py::test_divergent_sync_is_pin_and_anti_mean_not_full;
    test_design_sync_e2e.py already establishes the combined
    drive-then-`contribute`-at-the-landed-phase pattern for the sibling
    `screenshot-library-sync` case, so re-proving it again here for
    `ui-library-sync` adds no new subject.

Run:  python3 -m pytest tests/test_end_to_end.py -q
"""

from __future__ import annotations

import sys
from pathlib import Path

import gate
import journal
import uiux_plugin
from situation import Situation

from uiux import store
from _walk import drive

UI_LIBRARY = """# UI library

## Button
- token: color.primary must stay #2563eb
- radius: 8px, never square

## Empty state
- always offer a reset action
- copy stays under 12 words
"""


def _build_root(tmp_path, *, ui=False, ux=False) -> Path:
    root = Path(tmp_path)
    store.ensure(root)
    store.write(root, {"has_ui": "yes"})
    if ui:
        p = root / "docs" / "design" / "ui-library.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(UI_LIBRARY)
    if ux:
        p = root / "docs" / "design" / "ux-library.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("# UX library\n\n## Onboarding flow\n- three steps, never more\n")
    return root


def _sit(root, *, workflow=None, targets=None):
    return Situation(task_kind="change", intent="e2e", subject="design",
                     root=str(root), targets=targets or [], workflow=workflow)


def _drive(root, wf, uid="u1"):
    import run as R
    return drive(root, R.Unit(uid, _sit(root)), wf)


# ════════════════════════════════════════════════════════════════════════════
# Scenario 1 — the docs-only edit lease is enforced through the REAL gate.
# ════════════════════════════════════════════════════════════════════════════

def test_design_phase_edit_lease_is_docs_only(tmp_path):
    """`surface()` claims the docs-only lease for a design phase; that lease is
    what `gate.gate_decision` actually enforces once journaled — the same
    journaling `conduct.next_handoff`/`read_handoff` do for a real unit (see
    conduct.py's `unit.framed` write), reproduced by hand here since there is
    no `run_unit` left to do it for a throwaway unit."""
    root = _build_root(tmp_path, ui=True)
    contributor = uiux_plugin.make(root)
    sit = Situation(task_kind="change", intent="e2e", subject="design",
                    phase_name="ui-library-sync", root=str(root))
    lease = contributor.surface(sit)
    assert lease and any(g.startswith("docs") for g in lease)
    assert "*.md" in lease

    journal.append(root, "unit.proposed", unit="lease", unit_of_work="design-ui-surface")
    journal.append(root, "unit.framed", unit="lease", unit_of_work="design-ui-surface",
                   surface=lease, delivery="inline")

    src = str(root / "src" / "app.py")
    doc = str(root / "docs" / "design" / "ui-library.md")
    verdict_src, reason = gate.gate_decision(root, src)
    verdict_doc, _ = gate.gate_decision(root, doc)
    assert verdict_src == "deny"
    assert "lease surface" in (reason or "")
    assert verdict_doc == "allow"


# ════════════════════════════════════════════════════════════════════════════
# Scenario 2 — feature-design: routing + disclosure combined, index-only at plan.
# ════════════════════════════════════════════════════════════════════════════

def test_feature_design_routes_then_discloses_index_only_at_plan(tmp_path):
    """The one combo not already covered elsewhere: drive `feature-design` for
    real (library-state -> plan, no sync piggyback — spec §4) and confirm the
    phase actually landed on is the one uiux's `contribute` disclosed at."""
    root = _build_root(tmp_path, ui=True, ux=True)
    visited, status = _drive(root, uiux_plugin.FEATURE_DESIGN)
    assert visited[:2] == ["library-state", "plan"]
    assert "ui-library-sync" not in visited

    sit = Situation(task_kind="change", intent="e2e", subject="design",
                    phase_name=visited[1], root=str(root), targets=["Button"])
    out = uiux_plugin.make(root).contribute(sit)
    assert len(out) == 1
    assert out[0].meta["disclosure"] == "index"
    assert "## Button" not in out[0].body           # index, not a library body


# ════════════════════════════════════════════════════════════════════════════
# Scenario 3 — corpora, registered alongside uiux, composes uiux's OWNED design
# domains (the judgment face — unrelated to the workflow-engine cut).
# ════════════════════════════════════════════════════════════════════════════

def test_corpora_composes_uiux_owned_design_domains(tmp_path):
    _CORPORA_PKG_PARENT = str(Path(__file__).resolve().parents[2] / "corpora")
    if _CORPORA_PKG_PARENT not in sys.path:
        sys.path.insert(0, _CORPORA_PKG_PARENT)
    import config
    import corpora.plugin as corpora_plugin

    root = _build_root(tmp_path, ui=True, ux=True)
    config.write(root, "corpora", {
        "project_shape": {"has-ui": True},
        "sources": [{"owner": "uiux",
                     "dir": str(Path(__file__).resolve().parents[2] / "domains" / "uiux")}],
    })
    composed = corpora_plugin.make(root).contribute(_sit(root))
    titles = [c.title for c in composed]
    assert any(t.startswith("uiux/") for t in titles), titles
