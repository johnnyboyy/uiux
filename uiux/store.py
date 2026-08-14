"""uiux's standalone config at `<root>/docs/uiux/config.json` — flat JSON, no scoping.

The package owns one directory, `docs/uiux/`, and this module owns its
`config.json`: a flat key/value dict of declarations (`has_ui`, `ui_library`,
`ux_library`). `write` merges keys and preserves the ones it wasn't given;
drift state never lives here — that's the drift ledger's job.
"""

from __future__ import annotations

import json
from pathlib import Path


def _path(root) -> Path:
    return Path(root) / "docs" / "uiux" / "config.json"


def read(root) -> dict:
    """Return the config dict — `{}` when absent or malformed."""
    try:
        data = json.loads(_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write(root, values: dict) -> None:
    """Merge `values` into the config, preserving keys not given."""
    merged = read(root)
    merged.update({str(k): v for k, v in values.items()})
    p = _path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def ensure(root) -> bool:
    """Create an empty `config.json` if it doesn't already exist. Returns True if created."""
    p = _path(root)
    if p.exists():
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}\n", encoding="utf-8")
    return True
