"""uiux's own slice of `<root>/.praxis/config.json` — no praxis import needed.

praxis's `config.py` namespaces the same file into top-level `{scope: {...}}`
dicts; uiux only ever touches its own `"uiux"` scope, so this module reads
and writes that one key directly with `json`, leaving every other scope alone.
"""

from __future__ import annotations

import json
from pathlib import Path

_SCOPE = "uiux"


def _path(root) -> Path:
    return Path(root) / ".praxis" / "config.json"


def _load(root) -> dict:
    try:
        data = json.loads(_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read(root) -> dict:
    """Return uiux's scope dict — `{}` when absent or malformed."""
    scope = _load(root).get(_SCOPE, {})
    return scope if isinstance(scope, dict) else {}


def write(root, values: dict) -> None:
    """Merge `values` into uiux's scope, never touching other scopes."""
    scopes = _load(root)
    merged = dict(scopes.get(_SCOPE, {}))
    merged.update({str(k): v for k, v in values.items()})
    scopes[_SCOPE] = merged
    p = _path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(scopes, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def ensure(root) -> bool:
    """Create an empty `config.json` if it doesn't already exist. Returns True if created."""
    p = _path(root)
    if p.exists():
        return False
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}\n", encoding="utf-8")
    return True
