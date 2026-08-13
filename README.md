# uiux

uiux is the **design practice**: library state, screenshot staleness, the
non-blocking deferred-decisions queue, and the design workflows that drive them.
It is a peer of praxis and corpora, not a piece of either — design *judgment*
(what good UI/UX looks like) lives elsewhere, in the peer `domains` bucket's
`uiux` collection, consumed through corpora.

## Two halves

- **`uiux/` — the package, praxis-free.** `library_state.py` (the deterministic
  eligibility fact for a root's design libraries — has a UI, which library
  documents exist, which init/sync phase is eligible, in what order, and the
  per-library drift/staleness counters) and `deferred_queue.py` (the
  `deferred-decisions.md` working queue: narrow, reversible, non-blocking design
  questions a coder can proceed past without settling). Both read/write their
  own state through `store.py`, a plain `json` reader/writer over the `"uiux"`
  scope of `<root>/.praxis/config.json` — no praxis import anywhere in this
  half. `grep -rn "import config\|from contributors\|from workflow" uiux/`
  returns nothing.

- **`uiux_plugin.py` — the praxis adapter, at the repo root.** The one place in
  this repo that imports praxis (`contributors`, `workflow`). It builds the
  design `phases()`/`workflows()` (`design-bootstrap`, `feature-design`,
  `design-sync`), gates them on a deterministic `library-state` phase whose
  `run` is `library_state.evaluate`, and wires the runtime behaviors that read
  that fact: `contribute` (graduated disclosure keyed on `situation.phase_name`),
  `hooks` (the `unit-close` recorder — drift bump/reset, screenshot staleness,
  decision filing, the design-sync recommendation note), and `surface` (the
  docs-only edit lease for design phases).

## Registration

A praxis root registers this plugin the same way it registered the pre-cut
in-tree version — `uiux_plugin:make` — either via a `plugins_search_paths`
entry pointing at this repo, or through global plugin discovery. Design
judgment is NOT bundled here: register the peer `domains` bucket's `uiux`
collection with corpora (`{"owner": "uiux", "dir": ".../domains/uiux"}` in
corpora's `sources`) to get it composed alongside this plugin's process.

## Working state

Everything this package tracks lives under `<root>/.praxis/uiux/` (the
screenshot manifest) and the `"uiux"` scope of `<root>/.praxis/config.json`
(`has_ui`, library paths, `library_drift`) — read and written entirely by
`store.py`, never by hand.

## Skills

- `uiux:sync` — operator-invoked staleness/drift pass: reads the working state,
  reports what's stale, recommends/queues a design-sync. Deposits and decisions
  stay operator-gated; this skill never files one on its own.
- `uiux:bootstrap` — initializes the design library state for a root: checks
  for a UI, seeds `docs/design/` library files if absent, and points the store
  at the library paths.

## Tests

`python3 -m pytest -q` from this repo's root. Tests that exercise the praxis
adapter need a sibling praxis checkout (`../praxis`, or `PRAXIS_HOME`) on
`sys.path` — `tests/conftest.py` wires this the same way corpora's own test
suite does.
