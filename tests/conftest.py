"""Shared test setup for the uiux suite.

Puts three directories on sys.path:

  1. this repo's root — so `from uiux import ...` and `import uiux_plugin` (the
     praxis-facing adapter, living at repo root) both resolve.
  2. the sibling praxis checkout's repo root — so the adapter-facing tests can
     import praxis's authoritative `contributors`, `workflow`, `phase_walk`,
     `config`, `journal`, `registry`, `run`, `plan`, `conduct`, `situation`.
  3. that checkout's `scripts/` dir — so `import gate` (praxis's lease-gate
     module, which lives under `scripts/`, not the repo root) resolves too.

praxis is a sibling checkout of this repo (…/skills/praxis next to …/skills/uiux) —
the same sibling-checkout resolution corpora/tests/conftest.py uses for items 1-2;
item 3 (scripts/) mirrors what praxis's own plugin suites did for the same
adapter-under-test shape (see the pre-cut plugins/uiux/tests/conftest.py). An
explicit PRAXIS_HOME env var, if set, overrides the sibling guess.
"""

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

_praxis_env = os.environ.get("PRAXIS_HOME")
PRAXIS_PATH = Path(_praxis_env) if _praxis_env else REPO_ROOT.parent / "praxis"
PRAXIS_SCRIPTS = PRAXIS_PATH / "scripts"

for p in (str(REPO_ROOT), str(PRAXIS_PATH), str(PRAXIS_SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)
