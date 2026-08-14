"""Integration-contract tests for the docs/uiux consolidation + drift ledger.

Authored at the BARRIER (see .praxis/planner/barrier.md), before implementation:
these pin the seams the units straddle — path retargeting (B1–B3), the ledger
fold and union-merge semantics (B4–B5), the derived facts (B6), the adapter's
event writes (B7), the lease (B8), and shape hygiene (B9). Per-unit tests may
overlap; these are the cross-unit floor.
"""

import fnmatch
import json
from pathlib import Path
from types import SimpleNamespace

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- B1/B2: store

def test_config_is_flat_json_at_docs_uiux(tmp_path):
    from uiux import store
    store.write(tmp_path, {"has_ui": "yes"})
    cfg = tmp_path / "docs" / "uiux" / "config.json"
    assert cfg.is_file()
    data = json.loads(cfg.read_text())
    assert data["has_ui"] == "yes"          # flat — no {"uiux": {...}} nesting
    assert "uiux" not in data
    assert store.read(tmp_path)["has_ui"] == "yes"


def test_store_write_merges_and_preserves_other_keys(tmp_path):
    from uiux import store
    store.write(tmp_path, {"has_ui": "yes", "ui_library": "docs/uiux/ui-library.md"})
    store.write(tmp_path, {"ux_library": "docs/uiux/ux-library.md"})
    got = store.read(tmp_path)
    assert got["has_ui"] == "yes"
    assert got["ui_library"] == "docs/uiux/ui-library.md"
    assert got["ux_library"] == "docs/uiux/ux-library.md"


def test_nothing_written_under_dot_praxis(tmp_path):
    from uiux import drift_ledger, library_state, store
    store.ensure(tmp_path)
    store.write(tmp_path, {"has_ui": "yes"})
    library_state.mark_stale(tmp_path, screens=["home"])
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_sync(tmp_path, "ui")
    library_state.evaluate(tmp_path)
    assert not (tmp_path / ".praxis").exists()


# ------------------------------------------------------------------- B3: paths

def test_default_library_paths_under_docs_uiux():
    from uiux import library_state
    assert library_state.DEFAULT_UI_LIBRARY == "docs/uiux/ui-library.md"
    assert library_state.DEFAULT_UX_LIBRARY == "docs/uiux/ux-library.md"


def test_screenshot_state_under_docs_uiux(tmp_path):
    from uiux import library_state
    assert library_state.manifest_path(tmp_path) == \
        tmp_path / "docs" / "uiux" / "screenshots" / "manifest.md"
    assert library_state.screenshots_dir(tmp_path) == \
        tmp_path / "docs" / "uiux" / "screenshots"
    library_state.mark_stale(tmp_path, screens=["home"])
    assert (tmp_path / "docs" / "uiux" / "screenshots" / "manifest.md").is_file()
    entries = library_state.read_manifest(tmp_path)
    assert entries and entries[0]["screen"] == "home" and entries[0]["status"] == "stale"


def test_deferred_queue_under_docs_uiux(tmp_path):
    from uiux import deferred_queue
    p = Path(deferred_queue.queue_path(str(tmp_path)))
    assert p == tmp_path / "docs" / "uiux" / "deferred-decisions.md"


# ----------------------------------------------------------- B4: ledger fold

def test_ledger_lives_at_docs_uiux_drift_log(tmp_path):
    from uiux import drift_ledger
    drift_ledger.append_drift(tmp_path, unit="u1")
    assert (tmp_path / "docs" / "uiux" / "drift.log").is_file()
    assert drift_ledger.ledger_path(tmp_path) == tmp_path / "docs" / "uiux" / "drift.log"


def test_counts_fold_drift_sync_baseline(tmp_path):
    from uiux import drift_ledger
    assert drift_ledger.counts(tmp_path) == (0, 0)          # absent ledger
    drift_ledger.append_baseline(tmp_path, ui=2, ux=1)
    assert drift_ledger.counts(tmp_path) == (2, 1)
    drift_ledger.append_drift(tmp_path, unit="u1")           # bumps both channels
    assert drift_ledger.counts(tmp_path) == (3, 2)
    drift_ledger.append_sync(tmp_path, "ui")                 # resets ui only
    assert drift_ledger.counts(tmp_path) == (0, 2)
    drift_ledger.append_drift(tmp_path, unit="u2")
    assert drift_ledger.counts(tmp_path) == (1, 3)
    drift_ledger.append_sync(tmp_path, "ux")
    assert drift_ledger.counts(tmp_path) == (1, 0)


def test_ledger_is_append_only_lines(tmp_path):
    from uiux import drift_ledger
    drift_ledger.append_drift(tmp_path, unit="u1")
    before = drift_ledger.ledger_path(tmp_path).read_text()
    drift_ledger.append_sync(tmp_path, "ui")
    after = drift_ledger.ledger_path(tmp_path).read_text()
    assert after.startswith(before)                          # never rewrites history
    assert after.endswith("\n")


def test_drifted_since_aggregates_meta_after_last_sync(tmp_path):
    from uiux import drift_ledger
    drift_ledger.append_drift(tmp_path, unit="u0", screens=["old"], components=["stale-comp"])
    drift_ledger.append_sync(tmp_path, "ui")
    drift_ledger.append_drift(tmp_path, unit="u1", screens=["home"], components=["badge"])
    drift_ledger.append_drift(tmp_path, unit="u2", screens=["results", "home"])
    got = drift_ledger.drifted_since(tmp_path, "ui")
    assert set(got["screens"]) == {"home", "results"}        # pre-sync meta excluded
    assert set(got["components"]) == {"badge"}


def test_unknown_lines_are_ignored_not_fatal(tmp_path):
    from uiux import drift_ledger
    p = tmp_path / "docs" / "uiux" / "drift.log"
    p.parent.mkdir(parents=True)
    p.write_text("# comment\n\ngarbage line without shape\n2026-08-13 drift unit=u1\n")
    assert drift_ledger.counts(tmp_path) == (1, 1)


# ------------------------------------------------- B5: union-merge semantics

def test_union_interleave_sums_and_sync_absorbs_prior_lines(tmp_path):
    """Two branches append concurrently; merge=union concatenates. A drift line
    positioned before a concurrent sync marker is absorbed by that sync."""
    from uiux import drift_ledger
    p = tmp_path / "docs" / "uiux" / "drift.log"
    p.parent.mkdir(parents=True)
    common = "2026-08-10 drift unit=shared\n"
    branch_a = "2026-08-12 drift unit=a1\n2026-08-13 drift unit=a2\n"
    branch_b = "2026-08-11 drift unit=b1\n2026-08-14 sync ui unit=b-sync\n"
    p.write_text(common + branch_a + branch_b)               # one possible union order
    ui, ux = drift_ledger.counts(tmp_path)
    assert ui == 0                                           # b's sync absorbed a's drift
    assert ux == 4                                           # ux never synced: all four drifts
    p.write_text(common + branch_b + branch_a)               # the other union order
    ui, ux = drift_ledger.counts(tmp_path)
    assert ui == 2                                           # a's drifts landed after the sync
    assert ux == 4


# -------------------------------------------------------- B6: derived facts

def test_evaluate_derives_drift_from_ledger(tmp_path):
    from uiux import drift_ledger, library_state, store
    store.write(tmp_path, {"has_ui": "yes"})
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_drift(tmp_path, unit="u2")
    drift_ledger.append_sync(tmp_path, "ux")
    facts = library_state.evaluate(tmp_path)["facts"]["library_state"]
    assert facts["ui_drift"] == 2
    assert facts["ux_drift"] == 0
    assert facts["drift"] == 2


def test_no_library_drift_key_in_config(tmp_path):
    from uiux import drift_ledger, store
    store.write(tmp_path, {"has_ui": "yes"})
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_sync(tmp_path, "ui")
    assert "library_drift" not in store.read(tmp_path)


# ------------------------------------------------- B7: adapter writes events

def _close_ctx(root, phase_name, evidence, targets=()):
    situation = SimpleNamespace(phase_name=phase_name, targets=list(targets))
    return SimpleNamespace(root=root, receipt={"evidence": evidence},
                           unit=SimpleNamespace(situation=situation),
                           add_note=lambda *a, **k: None)


def test_drifting_close_appends_one_drift_event(tmp_path):
    import uiux_plugin
    from uiux import drift_ledger, store
    store.write(tmp_path, {"has_ui": "yes"})
    plugin = uiux_plugin.make(tmp_path)
    ev = {"ui-drift": {"screens": ["home"], "components": ["badge"]}}
    plugin._on_close(_close_ctx(tmp_path, "implement", ev, targets=["home"]))
    assert drift_ledger.counts(tmp_path) == (1, 1)
    text = drift_ledger.ledger_path(tmp_path).read_text()
    assert sum(1 for l in text.splitlines() if " drift" in l) == 1
    assert "home" in text and "badge" in text                # meta carried for scoping


def test_accepted_ui_sync_appends_sync_marker_resetting_ui_only(tmp_path):
    import uiux_plugin
    from uiux import drift_ledger, store
    store.write(tmp_path, {"has_ui": "yes"})
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_drift(tmp_path, unit="u2")
    plugin = uiux_plugin.make(tmp_path)
    plugin._on_close(_close_ctx(tmp_path, "ui-library-sync", {"decision": {"accept": True}}))
    assert drift_ledger.counts(tmp_path) == (0, 2)
    plugin._on_close(_close_ctx(tmp_path, "ux-library-sync", {"decision": {"accept": True}}))
    assert drift_ledger.counts(tmp_path) == (0, 0)


# --------------------------------------------------------------- B8: lease

def test_lease_has_no_praxis_glob_and_covers_docs_uiux():
    import uiux_plugin
    globs = uiux_plugin.DESIGN_LEASE
    assert ".praxis/**" not in globs
    for path in ("docs/uiux/ui-library.md", "docs/uiux/screenshots/manifest.md",
                 "docs/uiux/drift.log", "docs/uiux/config.json"):
        assert any(fnmatch.fnmatch(path, g) for g in globs), path


# ------------------------------------------------------- B9: shape hygiene

def test_no_dot_praxis_reference_in_package_adapter_or_skills():
    offenders = []
    for path in [REPO_ROOT / "uiux_plugin.py",
                 *sorted((REPO_ROOT / "uiux").glob("*.py")),
                 *sorted((REPO_ROOT / "skills").glob("*/SKILL.md"))]:
        if ".praxis" in path.read_text():
            offenders.append(str(path.relative_to(REPO_ROOT)))
    assert not offenders, f".praxis references remain in: {offenders}"
