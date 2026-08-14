---
description: Initialize a root's design library state under docs/uiux/ — has-ui check, flat config.json, seed empty library files, union-merge gitattributes for the drift ledger, and a one-shot migrate of any legacy praxis-scoped layout. Operator confirms has-ui; this skill never guesses it.
disable-model-invocation: true
---

The root to bootstrap is: $ARGUMENTS — if not given, resolve it with
`ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`.

Everything this plugin owns lives in one directory, `<root>/docs/uiux/`: the
flat `config.json` (declarations only — `has_ui`, `ui_library`, `ux_library`),
the library documents, the screenshot manifest, the deferred-decisions queue,
and the append-only drift ledger `drift.log`. `library_state.py` computes
eligibility (`build_state`/`evaluate`) purely from what's on disk plus the one
declared fact `has_ui` read from `docs/uiux/config.json` (`store.read(root)`) —
it never sniffs for a UI itself. This skill is what writes that declaration the
first time.

1. **Migrate any legacy layout first.** Earlier versions kept this state in a
   praxis-scoped config file and state dir, with the library documents under
   `docs/design/`. Run the one-shot migrate subcommand before anything else —
   it is idempotent and a no-op on a fresh or already-migrated root:
   ```
   cd "${CLAUDE_PLUGIN_ROOT:-.}" && python3 -m uiux.library_state migrate --root "$ROOT"
   ```
   It moves the legacy config scope into `docs/uiux/config.json`, the legacy
   screenshots/deferred-decisions state and `docs/design/*.md` into
   `docs/uiux/`, and converts the old integer drift counters into one
   `baseline` line in `docs/uiux/drift.log`. It never clobbers: anything it
   skipped because a destination already existed is reported — resolve those
   by hand.

2. **Has-ui check.** Ask the operator (or use already-known project context) —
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
   **Cross-check corpora's shape.** The same real-world fact is declared twice
   on purpose — corpora's `project_shape.has_ui` gates whether design JUDGMENT
   (the `domains/uiux` collection's `applies-when`) composes into overlays,
   while this config's `has_ui` gates the library PROCESS phases. The packages
   stay independent, so this skill is the seam where the two declarations get
   compared. If the root is corpora-managed, read corpora's declared shape
   (best-effort — skip silently if corpora isn't present):
   ```
   python3 -c "
   import sys; sys.path.insert(0, '${CLAUDE_PLUGIN_ROOT:-.}/../corpora')
   try:
       from corpora import store
       print(store.read('$ROOT').get('project_shape', {}).get('has_ui', '(unset)'))
   except ImportError:
       print('(no corpora)')
   "
   ```
   If it disagrees with what the operator just declared here, flag the mismatch
   and ask which is right — one of the two bootstraps recorded a stale answer.
   Correct the stale side (corpora's via its own `scripts/bootstrap.py --write
   --set has_ui=...`); never paper over the disagreement by picking one
   silently.

3. **Library paths.** `library_state._lib_paths` reads `ui_library`/`ux_library`
   from the same config, defaulting to `docs/uiux/ui-library.md` /
   `docs/uiux/ux-library.md` (`library_state.DEFAULT_UI_LIBRARY`/
   `DEFAULT_UX_LIBRARY`) if unset. If this project wants different paths, write
   them explicitly the same way (`store.write(root, {"ui_library": "...",
   "ux_library": "..."})`); otherwise the defaults already apply — nothing to
   do.

4. **Seed if absent.** Check the resolved paths. If a UI was confirmed in step
   2 and a library file doesn't exist yet, create an empty one with just a
   title heading (`# UI library`, `# UX library`) so it exists as a target for
   the real init phase — do NOT author content here; that's the
   `ui-library-init`/`ux-library-init` phase's job (a divergent/convergent
   design pass, not a bootstrap default).

5. **Union merge for the drift ledger.** The ledger is append-only so
   concurrent branches merge by concatenation. Seed/verify the attribute in the
   target root's `.gitattributes`:
   ```
   grep -qxF 'docs/uiux/drift.log merge=union' "$ROOT/.gitattributes" 2>/dev/null \
     || echo 'docs/uiux/drift.log merge=union' >> "$ROOT/.gitattributes"
   ```

6. **Report.** Run `library_state`'s own state report to confirm the fact now
   reflects reality and to show what's eligible next:
   ```
   cd "${CLAUDE_PLUGIN_ROOT:-.}" && python3 -m uiux.library_state state --root "$ROOT"
   ```
   Summarize `next_bootstrap_step` for the operator — that names the phase a
   `design-bootstrap` unit should start with.
