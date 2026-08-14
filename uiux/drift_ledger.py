"""drift_ledger — the append-only drift event log at `docs/uiux/drift.log`.

Replaces the old integer drift counters in config with an event ledger: one
line per event, appended and never rewritten, so concurrent branches can merge
with `merge=union` and the result stays parseable. Counts are not stored —
they are a fold over the lines in file order:

    YYYY-MM-DD drift [unit=… phase=… screens=a,b components=c,d]
    YYYY-MM-DD sync ui [unit=…]
    YYYY-MM-DD sync ux [unit=…]
    YYYY-MM-DD baseline ui=N ux=M

`baseline` sets both channels, `drift` increments both, `sync <ch>` resets
that channel to 0. The fold runs in line-position order, not date order: a
`drift` line that a union merge interleaves before a concurrent `sync` marker
is absorbed by that sync. Unknown, blank, or comment lines are ignored, never
fatal — a mangled merge can cost an event, not break the ledger.
"""

from __future__ import annotations

import datetime
from pathlib import Path

_CHANNELS = ("ui", "ux")


def ledger_path(root) -> Path:
    return Path(root) / "docs" / "uiux" / "drift.log"


def _append(root, line: str) -> None:
    p = ledger_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def _today() -> str:
    return datetime.date.today().isoformat()


def _format_meta(meta: dict) -> str:
    """`key=value` tokens; list/tuple values join with commas (screens=a,b)."""
    parts = []
    for key, value in meta.items():
        if isinstance(value, (list, tuple)):
            value = ",".join(str(v) for v in value)
        parts.append(f"{key}={value}")
    return " ".join(parts)


def append_drift(root, **meta) -> None:
    """Record one drifting close; meta (unit/phase/screens/components) rides along."""
    tail = _format_meta(meta)
    _append(root, f"{_today()} drift {tail}".rstrip())


def append_sync(root, which: str, **meta) -> None:
    """Record an accepted library sync for one channel (`which` in {"ui","ux"})."""
    if which not in _CHANNELS:
        raise ValueError(f"which must be one of {_CHANNELS}, got {which!r}")
    tail = _format_meta(meta)
    _append(root, f"{_today()} sync {which} {tail}".rstrip())


def append_baseline(root, ui: int, ux: int) -> None:
    """Record migrated counter state — the fold's starting point."""
    _append(root, f"{_today()} baseline ui={int(ui)} ux={int(ux)}")


def _parse_meta(tokens) -> dict:
    meta = {}
    for token in tokens:
        if "=" in token:
            key, _, value = token.partition("=")
            meta[key] = value
    return meta


def _events(root):
    """Yield (event, tokens-after-event) per recognizable line, skipping the rest."""
    try:
        text = ledger_path(root).read_text(encoding="utf-8")
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if len(tokens) < 2:
            continue
        yield tokens[1], tokens[2:]


def counts(root) -> tuple[int, int]:
    """Fold the ledger into `(ui, ux)` pending-drift counts."""
    ui = ux = 0
    for event, rest in _events(root):
        if event == "drift":
            ui += 1
            ux += 1
        elif event == "sync" and rest and rest[0] in _CHANNELS:
            if rest[0] == "ui":
                ui = 0
            else:
                ux = 0
        elif event == "baseline":
            meta = _parse_meta(rest)
            try:
                ui, ux = int(meta["ui"]), int(meta["ux"])
            except (KeyError, ValueError):
                continue
    return ui, ux


def drifted_since(root, which: str) -> dict:
    """Union of drift meta since the channel's last sync — what a sync must scope to.

    Returns `{"screens": [...], "components": [...]}`, deduplicated, in first-seen
    order over the lines after the last `sync <which>` marker.
    """
    if which not in _CHANNELS:
        raise ValueError(f"which must be one of {_CHANNELS}, got {which!r}")
    screens: list[str] = []
    components: list[str] = []
    for event, rest in _events(root):
        if event == "sync" and rest and rest[0] == which:
            screens, components = [], []
        elif event == "drift":
            meta = _parse_meta(rest)
            for key, acc in (("screens", screens), ("components", components)):
                for item in meta.get(key, "").split(","):
                    if item and item not in acc:
                        acc.append(item)
    return {"screens": screens, "components": components}
