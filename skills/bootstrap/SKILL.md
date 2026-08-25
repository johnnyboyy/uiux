---
description: Initialize a root's design library state under docs/uiux/ — has-ui check, flat config.json, seed empty library files, union-merge gitattributes for the drift ledger, and a one-shot migrate of any legacy praxis-scoped layout. Operator confirms has-ui; this skill never guesses it.
disable-model-invocation: true
---

The root to bootstrap is: $ARGUMENTS — if not given, resolve it with
`ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`.

1. **Migrate any legacy layout first.** Run the one-shot migrate subcommand
   before anything else:
   ```
   cd "${CLAUDE_PLUGIN_ROOT:-.}" && python3 -m uiux.library_state migrate --root "$ROOT"
   ```
   Anything it skipped because a destination already existed is reported —
   resolve those by hand.

2. **Has-ui check.** Ask the operator (or use already-known project context) —
   does this root have a UI surface at all? If no, write `has_ui: "no"` and
   stop.
   ```
   python3 -c "
   import sys; sys.path.insert(0, '${CLAUDE_PLUGIN_ROOT:-.}')
   from uiux import store
   store.ensure('$ROOT')
   store.write('$ROOT', {'has_ui': 'yes'})
   "
   ```
   **Cross-check corpora's shape.** If the root is corpora-managed, read
   corpora's declared shape (best-effort — skip silently if corpora isn't
   present):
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
   and ask which is right. Correct the stale side (corpora's via its own
   `scripts/bootstrap.py --write --set has_ui=...`); never paper over the
   disagreement by picking one silently.

3. **Library paths.** `ui_library`/`ux_library` come from the same config,
   defaulting to `docs/uiux/ui-library.md` / `docs/uiux/ux-library.md` if
   unset. If this project wants different paths, write them explicitly the same
   way (`store.write(root, {"ui_library": "...", "ux_library": "..."})`);
   otherwise the defaults already apply — nothing to do.

4. **Seed if absent.** Check the resolved paths. If a UI was confirmed in step
   2 and a library file doesn't exist yet, create an empty one with just a
   title heading (`# UI library`, `# UX library`) — do NOT author content here;
   that's the `ui-library-init`/`ux-library-init` phase's job.

5. **Union merge for the drift ledger.** Seed/verify the attribute in the
   target root's `.gitattributes`:
   ```
   grep -qxF 'docs/uiux/drift.log merge=union' "$ROOT/.gitattributes" 2>/dev/null \
     || echo 'docs/uiux/drift.log merge=union' >> "$ROOT/.gitattributes"
   ```

6. **Report.** Run `library_state`'s own state report:
   ```
   cd "${CLAUDE_PLUGIN_ROOT:-.}" && python3 -m uiux.library_state state --root "$ROOT"
   ```
   Summarize `next_bootstrap_step` for the operator.
