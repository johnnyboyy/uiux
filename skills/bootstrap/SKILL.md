---
description: Initialize a root's design library state — has-ui check, library paths written into the uiux store scope, and (if a UI is confirmed and no library file exists yet) seed empty docs/design/ library files. Operator confirms has-ui; this skill never guesses it.
disable-model-invocation: true
---

The root to bootstrap is: $ARGUMENTS — if not given, resolve it with
`ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`.

`library_state.py` computes eligibility (`build_state`/`evaluate`) purely from
what's already on disk plus one declared fact, `has_ui`, read out of the
`"uiux"` scope of `.praxis/config.json` (`store.read(root)`) — it never sniffs
for a UI itself (see library_state.py's module docstring: the DECLARED-shape
discipline the peer corpora plugin uses for its own `project_shape`). This
skill is what writes that declaration the first time.

1. **Has-ui check.** Ask the operator (or use already-known project context) —
   does this root have a UI surface at all? If no, write `has_ui: "no"` and
   stop; there is no design library to bootstrap.
   ```
   python3 -c "
   import sys; sys.path.insert(0, '${CLAUDE_PLUGIN_ROOT:-.}')
   from uiux import store
   store.ensure('$ROOT')
   store.write('$ROOT', {'has_ui': 'yes'})
   "
   ```

2. **Library paths.** `library_state._lib_paths` reads `ui_library`/`ux_library`
   out of the same scope, defaulting to `docs/design/ui-library.md` /
   `docs/design/ux-library.md` (`library_state.DEFAULT_UI_LIBRARY`/
   `DEFAULT_UX_LIBRARY`) if unset. If this project wants different paths, write
   them explicitly the same way (`store.write(root, {"ui_library": "...",
   "ux_library": "..."})`); otherwise the defaults already apply — nothing to
   do.

3. **Seed if absent.** Check the resolved paths. If a UI was confirmed in step
   1 and a library file doesn't exist yet, create an empty one with just a
   title heading (`# UI library`, `# UX library`) so it exists as a target for
   the real init phase — do NOT author content here; that's the
   `ui-library-init`/`ux-library-init` phase's job (a divergent/convergent
   design pass, not a bootstrap default).

4. **Report.** Run `library_state`'s own state report to confirm the fact now
   reflects reality and to show what's eligible next:
   ```
   python3 -m uiux.library_state state --root "$ROOT"
   ```
   Summarize `next_bootstrap_step` for the operator — that names the phase a
   `design-bootstrap` unit should start with.
