"""Shared drive helper for the tests re-ported off the deleted `workflow_run`
sync loop, onto the surviving `phase_walk` resumable walk (see
tests/test_workflow.py::WalkFactRoutingTest and tests/test_gate_blocks_walk.py
in the praxis repo for the pattern this mirrors).

`phase_walk.record_phase`/`next_phase` drive one phase at a time off journaled
events; nothing calls a deterministic phase's `run` callable automatically
(that auto-dispatch died with `workflow_run`). `drive()` plays that role for a
uiux workflow specifically: for the `library-state` phase it calls
`library_state.evaluate(root)` for real (the same deterministic fact source the
live plugin wires as that phase's `run`); for every other phase it fabricates a
minimal `{"produces": name}` receipt, the same stand-in
test_gate_blocks_walk.py's `_walk` uses, optionally overridden per phase via
`emit`.
"""

from __future__ import annotations

import phase_walk

from uiux import library_state


def drive(root, unit, workflow, emit=None, verifiers=None, max_steps=12):
    """Walk `workflow` to completion or a halt. Returns `(visited, status)` where
    `visited` is the list of phase names walked (the surviving equivalent of the
    old `run_workflow(...)["phases"]`) and `status` is one of "complete",
    "halted", or "loop" (max_steps exhausted without reaching either)."""
    emit = emit or {}
    verifiers = verifiers if verifiers is not None else {}
    visited = []
    for _ in range(max_steps):
        step = phase_walk.next_phase(root, unit, workflow=workflow)
        if step["status"] != "phase":
            return visited, step["status"]
        name = step["phase"]
        evidence = dict(library_state.evaluate(root)) if name == "library-state" \
            else {"produces": name}
        evidence.update(emit.get(name, {}))
        rec = phase_walk.record_phase(root, unit, name, evidence,
                                      verifiers=verifiers, workflow=workflow)
        visited.append(name)
        if not rec["advance"]:
            return visited, "halted"
    return visited, "loop"
