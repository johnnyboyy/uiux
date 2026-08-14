"""Unit tests for the one-shot `library_state.migrate` subcommand (barrier B10).

Legacy layout in a tmp root migrates into the docs/uiux shape with the integer
counters folded into one baseline ledger line; a fresh (or already-migrated)
root is a strict no-op. The literal legacy dirname is assembled from parts here
for the same shape-hygiene reason the source does it (B9 covers uiux/*.py).
"""

import json
from pathlib import Path

from uiux import drift_ledger, library_state, store

LEGACY = "." + "praxis"


def _seed_legacy(root: Path) -> None:
    legacy = root / LEGACY
    legacy.mkdir()
    (legacy / "config.json").write_text(json.dumps({
        "uiux": {
            "has_ui": "yes",
            "ui_library": "docs/design/ui-library.md",
            "library_drift": {"ui_drift": 2, "ux_drift": 1},
        },
        "other-scope": {"keep": "me"},
    }))
    state = legacy / "uiux"
    (state / "screenshots").mkdir(parents=True)
    (state / "screenshots" / "manifest.md").write_text(
        "# Screenshots\n\n- screen: home\n  file: home.png\n  status: stale\n")
    (state / "screenshots" / "home.png").write_bytes(b"png")
    (state / "deferred-decisions.md").write_text("# Deferred\n")
    design = root / "docs" / "design"
    design.mkdir(parents=True)
    (design / "ui-library.md").write_text("# UI library\n")
    (design / "ux-library.md").write_text("# UX library\n")


def test_migrate_moves_legacy_layout_into_docs_uiux(tmp_path):
    _seed_legacy(tmp_path)
    result = library_state.migrate(tmp_path)
    assert result["migrated"]
    assert set(result["actions"]) == {"config", "baseline", "state", "libraries"}
    assert not result["skipped"]

    # Config: flat, retargeted, counters stripped; foreign scopes untouched.
    cfg = store.read(tmp_path)
    assert cfg["has_ui"] == "yes"
    assert cfg["ui_library"] == "docs/uiux/ui-library.md"
    assert "library_drift" not in cfg
    leftover = json.loads((tmp_path / LEGACY / "config.json").read_text())
    assert "uiux" not in leftover
    assert leftover["other-scope"] == {"keep": "me"}

    # Counters became one baseline line the fold picks up.
    ledger = drift_ledger.ledger_path(tmp_path).read_text()
    assert sum(1 for l in ledger.splitlines() if " baseline " in l) == 1
    assert drift_ledger.counts(tmp_path) == (2, 1)

    # State + libraries landed under docs/uiux; legacy locations emptied.
    target = tmp_path / "docs" / "uiux"
    assert (target / "screenshots" / "manifest.md").is_file()
    assert (target / "screenshots" / "home.png").is_file()
    assert (target / "deferred-decisions.md").is_file()
    assert (target / "ui-library.md").is_file()
    assert (target / "ux-library.md").is_file()
    assert not (tmp_path / LEGACY / "uiux").exists()
    assert not (tmp_path / "docs" / "design").exists()

    entries = library_state.read_manifest(tmp_path)
    assert entries and entries[0]["screen"] == "home" and entries[0]["status"] == "stale"


def test_migrate_is_idempotent(tmp_path):
    _seed_legacy(tmp_path)
    library_state.migrate(tmp_path)
    ledger_before = drift_ledger.ledger_path(tmp_path).read_text()
    cfg_before = store.read(tmp_path)

    again = library_state.migrate(tmp_path)
    assert not again["migrated"]
    assert not again["actions"] and not again["moved"] and not again["skipped"]
    assert drift_ledger.ledger_path(tmp_path).read_text() == ledger_before
    assert store.read(tmp_path) == cfg_before


def test_migrate_noop_when_nothing_legacy(tmp_path):
    result = library_state.migrate(tmp_path)
    assert result == {"root": str(tmp_path), "migrated": False, "actions": [],
                      "moved": [], "skipped": []}
    assert not (tmp_path / "docs").exists()
    assert not drift_ledger.ledger_path(tmp_path).exists()


def test_migrate_int_counter_and_since_last_sync_fallback(tmp_path):
    legacy = tmp_path / LEGACY
    legacy.mkdir()
    (legacy / "config.json").write_text(json.dumps(
        {"uiux": {"has_ui": "yes", "library_drift": {"since_last_sync": 3}}}))
    library_state.migrate(tmp_path)
    assert drift_ledger.counts(tmp_path) == (3, 3)


def test_migrate_never_clobbers_existing_destination(tmp_path):
    _seed_legacy(tmp_path)
    target = tmp_path / "docs" / "uiux"
    target.mkdir(parents=True)
    (target / "ui-library.md").write_text("# already ratified\n")
    result = library_state.migrate(tmp_path)
    assert (target / "ui-library.md").read_text() == "# already ratified\n"
    assert str(tmp_path / "docs" / "design" / "ui-library.md") in result["skipped"]
    assert (tmp_path / "docs" / "design" / "ui-library.md").is_file()  # left in place
    assert (target / "ux-library.md").is_file()                        # others moved


def test_migrate_cli_subcommand_runs(tmp_path, capsys):
    _seed_legacy(tmp_path)
    assert library_state.main(["migrate", "--root", str(tmp_path), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["migrated"] and "baseline" in out["actions"]
    assert library_state.main(["migrate", "--root", str(tmp_path)]) == 0
    assert "no-op" in capsys.readouterr().out
