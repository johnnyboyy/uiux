"""Unit tests for uiux.drift_ledger — the append-only drift event ledger (B4/B5).

The cross-unit floor lives in tests/test_barrier_contract.py; these cover the
module's own edges: line formats, meta round-tripping, channel validation, and
the never-fatal parse of degenerate ledgers.
"""

import re

from uiux import drift_ledger


# -------------------------------------------------------------- line formats

def test_append_drift_writes_dated_line_with_meta(tmp_path):
    drift_ledger.append_drift(tmp_path, unit="u1", phase="implement",
                              screens=["home", "results"], components=["badge"])
    line = drift_ledger.ledger_path(tmp_path).read_text().splitlines()[0]
    assert re.match(r"^\d{4}-\d{2}-\d{2} drift ", line)
    assert "unit=u1" in line and "phase=implement" in line
    assert "screens=home,results" in line and "components=badge" in line


def test_append_drift_without_meta_has_no_trailing_space(tmp_path):
    drift_ledger.append_drift(tmp_path)
    line = drift_ledger.ledger_path(tmp_path).read_text().splitlines()[0]
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} drift", line)


def test_append_sync_and_baseline_line_shapes(tmp_path):
    drift_ledger.append_sync(tmp_path, "ui", unit="s1")
    drift_ledger.append_baseline(tmp_path, ui=3, ux=1)
    lines = drift_ledger.ledger_path(tmp_path).read_text().splitlines()
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} sync ui unit=s1", lines[0])
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2} baseline ui=3 ux=1", lines[1])


def test_append_sync_rejects_unknown_channel(tmp_path):
    try:
        drift_ledger.append_sync(tmp_path, "both")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for unknown channel")
    assert not drift_ledger.ledger_path(tmp_path).exists()


# -------------------------------------------------------------------- counts

def test_counts_on_missing_and_empty_ledger(tmp_path):
    assert drift_ledger.counts(tmp_path) == (0, 0)
    p = drift_ledger.ledger_path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text("")
    assert drift_ledger.counts(tmp_path) == (0, 0)


def test_sync_of_one_channel_leaves_other_untouched(tmp_path):
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_sync(tmp_path, "ux")
    assert drift_ledger.counts(tmp_path) == (1, 0)


def test_later_baseline_overrides_prior_fold_state(tmp_path):
    drift_ledger.append_drift(tmp_path, unit="u1")
    drift_ledger.append_baseline(tmp_path, ui=5, ux=0)
    assert drift_ledger.counts(tmp_path) == (5, 0)


def test_malformed_baseline_and_sync_lines_are_ignored(tmp_path):
    p = drift_ledger.ledger_path(tmp_path)
    p.parent.mkdir(parents=True)
    p.write_text("2026-08-13 baseline ui=lots ux=1\n"
                 "2026-08-13 sync\n"
                 "2026-08-13 sync everything\n"
                 "2026-08-13 drift unit=u1\n")
    assert drift_ledger.counts(tmp_path) == (1, 1)


# ------------------------------------------------------------- drifted_since

def test_drifted_since_empty_when_no_ledger(tmp_path):
    assert drift_ledger.drifted_since(tmp_path, "ui") == {"screens": [], "components": []}


def test_drifted_since_dedupes_and_keeps_first_seen_order(tmp_path):
    drift_ledger.append_drift(tmp_path, unit="u1", screens=["home", "results"])
    drift_ledger.append_drift(tmp_path, unit="u2", screens=["results", "settings"])
    got = drift_ledger.drifted_since(tmp_path, "ui")
    assert got["screens"] == ["home", "results", "settings"]
    assert got["components"] == []


def test_drifted_since_is_per_channel(tmp_path):
    drift_ledger.append_drift(tmp_path, unit="u1", screens=["old"])
    drift_ledger.append_sync(tmp_path, "ui")
    drift_ledger.append_drift(tmp_path, unit="u2", screens=["new"])
    assert drift_ledger.drifted_since(tmp_path, "ui")["screens"] == ["new"]
    assert drift_ledger.drifted_since(tmp_path, "ux")["screens"] == ["old", "new"]


def test_drifted_since_rejects_unknown_channel(tmp_path):
    try:
        drift_ledger.drifted_since(tmp_path, "all")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for unknown channel")
