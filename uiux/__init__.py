"""uiux — the design-practice package: library state, the deferred-decisions queue, and
the praxis-free `store` for the `uiux` scope of `<root>/.praxis/config.json`.

Public interface:
    from uiux import library_state, deferred_queue, store
"""

from __future__ import annotations

from . import deferred_queue, library_state, store

__all__ = ["library_state", "deferred_queue", "store"]
