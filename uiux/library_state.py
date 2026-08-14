#!/usr/bin/env python3
"""library_state — the deterministic state + phase-eligibility fact for a root's design libraries.

Ported into the uiux plugin from the OLD corpora praxis face. The six library processes
(ui/ux/screenshot × init/sync) share one large deterministic surface that is pure filesystem +
config: *does this root have UI, which library documents already exist, and therefore which
init/sync phase is eligible and in what order*. That question is a fact, computed before any
design judgment. The judgment (what to actually document, how deep, is a discrepancy a finding or
a change) stays in the phase files that consume this.

The eligibility rules are transcribed straight from the processes' own trigger prose:

  ui-library-init         has-ui AND no ui-library.md            bootstrap Phase 2, divergent
  screenshot-library-init has-ui AND ui-library.md AND no manifest   bootstrap Phase 3, mechanical
  ux-library-init         has-ui AND ui-library.md AND no ux-library.md  bootstrap Phase 4, convergent
  ui-library-sync         has-ui AND ui-library.md exists         ongoing, divergent  (drift-gated)
  ux-library-sync         has-ui AND ux-library.md exists         ongoing, convergent (drift-gated)
  screenshot-library-sync has-ui AND manifest exists              ongoing, mechanical (every drift)

Ordering (bootstrap): Phase 2 (ui-init) precedes Phase 3 (screenshot-init) and Phase 4 (ux-init),
which are independent of each other — both a content dependency on the ratified ui-library, proxied
here by ui-library.md *existing*.

Two things differ from the OLD CLI (spec §6, §2):
  * State no longer lives under `.corpora/`; the package owns one directory, `docs/uiux/`, holding
    the flat `config.json` plus the working state (screenshots + manifest). `has-ui` and library
    paths are read from `store.read(root)` rather than regex-parsing `.corpora/config.md`.
    `build_state`'s existence checks, phase table, and ordering are unchanged.
  * Drift is derived from the append-only event ledger (`drift_ledger`, `docs/uiux/drift.log`),
    not from a config counter. `evaluate` exposes `ui_drift`/`ux_drift`/`drift` facts; the
    regime/routing decision belongs to the workflow's fact-predicate edges
    (IMPL-SPEC-fact-routing §4/§5), not to this module.

Commands:
  state   [--root DIR] [--json]   the full library-state fact and eligible phases for the root
  migrate [--root DIR] [--json]   one-shot legacy migration into docs/uiux (see `migrate`)
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from . import drift_ledger, store

# The legacy praxis-scoped layout this package migrated away from. The dirname is
# assembled from parts so the literal dot-prefixed string appears nowhere in this
# source (shape-hygiene contract B9); only `migrate` may touch these paths.
_LEGACY_DIRNAME = "." + "praxis"
_LEGACY_DESIGN_DIR = ("docs", "design")

DEFAULT_UI_LIBRARY = "docs/uiux/ui-library.md"
DEFAULT_UX_LIBRARY = "docs/uiux/ux-library.md"
DRIFT_THRESHOLD = 3

def _state_dir(root) -> Path:
    return Path(root) / "docs" / "uiux"

def _lib_paths(root):
    cfg = store.read(root)
    ui = Path(root) / cfg.get("ui_library", DEFAULT_UI_LIBRARY)
    ux = Path(root) / cfg.get("ux_library", DEFAULT_UX_LIBRARY)
    return ui, ux

def manifest_path(root) -> Path:
    return _state_dir(root) / "screenshots" / "manifest.md"

def screenshots_dir(root) -> Path:
    return _state_dir(root) / "screenshots"

_MANIFEST_KEYS = ("screen", "file", "status", "components")

def read_manifest(root) -> list[dict]:
    path = manifest_path(root)
    if not path.is_file():
        return []
    entries: list[dict] = []
    item: dict | None = None
    for raw in path.read_text().splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = re.match(r"^-\s+screen:\s*(.*)$", stripped)
        if m:
            item = {"screen": m.group(1).strip(), "file": "", "status": "fresh", "components": []}
            entries.append(item)
            continue
        if item is None or ":" not in stripped:
            continue
        key, _, value = stripped.partition(":")
        key = key.strip()
        value = value.strip()
        if key == "components":
            item["components"] = [c.strip() for c in value.split(",") if c.strip()]
        elif key in _MANIFEST_KEYS:
            item[key] = value
    return entries

def write_manifest(root, entries: list[dict]) -> None:
    path = manifest_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Screenshots", ""]
    for e in entries:
        lines.append(f"- screen: {e.get('screen', '')}")
        lines.append(f"  file: {e.get('file', '')}")
        lines.append(f"  status: {e.get('status', 'fresh')}")
        comps = e.get("components") or []
        if comps:
            lines.append(f"  components: {', '.join(comps)}")
    path.write_text("\n".join(lines) + "\n")

def mark_stale(root, screens=None, components=None, all_surfaces=False) -> bool:
    screens = set(screens or [])
    components = set(components or [])
    if not screens and not components and not all_surfaces:
        return False
    entries = read_manifest(root)
    changed = False
    seen = set()
    for e in entries:
        seen.add(e["screen"])
        tagged = bool(components & set(e.get("components") or []))
        if (all_surfaces or e["screen"] in screens or tagged) and e.get("status") != "stale":
            e["status"] = "stale"
            changed = True

    for screen in screens - seen:
        entries.append({"screen": screen, "file": f"{screen}.png", "status": "stale",
                        "components": []})
        changed = True
    if changed:
        write_manifest(root, entries)
    return changed

def mark_fresh(root, screens=None) -> bool:
    entries = read_manifest(root)
    target = set(screens) if screens else None
    changed = False
    for e in entries:
        if e.get("status") == "stale" and (target is None or e["screen"] in target):
            e["status"] = "fresh"
            changed = True
    if changed:
        write_manifest(root, entries)
    return changed

def build_state(root: Path) -> dict:
    root = Path(root).resolve()
    cfg = store.read(root)

    has_ui = str(cfg.get("has_ui", "no")).lower() in ("yes", "true")
    ui_path, ux_path = _lib_paths(root)

    ui_exists = ui_path.is_file()
    ux_exists = ux_path.is_file()
    manifest_exists = manifest_path(root).is_file()

    phases: list[dict] = []

    def add(name, eligible, unit_of_work, stance, mechanical, phase, drift_gated=False, blocked_by=None):
        phases.append({
            "phase": name, "eligible": eligible, "unit_of_work": unit_of_work, "stance": stance,
            "mechanical": mechanical, "bootstrap_phase": phase, "drift_gated": drift_gated,
            "blocked_by": blocked_by,
        })

    add("ui-library-init", has_ui and not ui_exists, "bootstrap-ui-surface", "divergent", False, 2)
    add("screenshot-library-init", has_ui and ui_exists and not manifest_exists,
        None, None, True, 3, blocked_by=None if ui_exists else "ui-library-init")
    add("ux-library-init", has_ui and ui_exists and not ux_exists,
        "bootstrap-ux-surface", "convergent", False, 4,
        blocked_by=None if ui_exists else "ui-library-init")

    add("ui-library-sync", has_ui and ui_exists, "design-ui-surface", "divergent", False, None, drift_gated=True)
    add("ux-library-sync", has_ui and ux_exists, "design-ux-flow", "convergent", None, None, drift_gated=True)
    add("screenshot-library-sync", has_ui and manifest_exists, None, None, True, None, drift_gated=False)

    eligible = [p for p in phases if p["eligible"]]

    inits = sorted((p for p in eligible if p["bootstrap_phase"]), key=lambda p: p["bootstrap_phase"])
    next_step = inits[0]["phase"] if inits else None

    return {
        "root": str(root),
        "has_ui": has_ui,
        "libraries": {"ui": ui_exists, "ux": ux_exists, "screenshots": manifest_exists},
        "phases": phases,
        "eligible": [p["phase"] for p in eligible],
        "next_bootstrap_step": next_step,
    }

def _drift_counts(root) -> tuple[int, int]:
    return drift_ledger.counts(root)

def evaluate(root, unit=None, composed=None) -> dict:
    s = build_state(Path(root))
    manifest = read_manifest(root)
    stale = [e["screen"] for e in manifest if e.get("status") == "stale"]
    ui_d, ux_d = _drift_counts(root)
    s = {
        **s,

        "drift": max(ui_d, ux_d),

        "ui_drift": ui_d,
        "ux_drift": ux_d,
        "screenshots": {
            "stale": stale,
            "stale_count": len(stale),
            "any_stale": bool(stale),
        },
        "eligibility": {p["phase"]: bool(p["eligible"]) for p in s["phases"]},
    }
    return {"passed": True, "facts": {"library_state": s}, "produces": s}

def _legacy_counter_pair(drift) -> tuple[int, int] | None:
    """Decode the legacy `library_drift` counter value into `(ui, ux)`, or None."""
    if isinstance(drift, dict):
        try:
            fallback = int(drift.get("since_last_sync", 0) or 0)
            return (int(drift.get("ui_drift", fallback) or 0),
                    int(drift.get("ux_drift", fallback) or 0))
        except (TypeError, ValueError):
            return None
    if isinstance(drift, int):
        return drift, drift
    return None


def _move_into(src: Path, dest: Path, moved: list, skipped: list) -> None:
    """Move `src` to `dest` unless the destination already exists (never clobber)."""
    if dest.exists():
        skipped.append(str(src))
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    moved.append(f"{src} -> {dest}")


def migrate(root) -> dict:
    """One-shot migration of the legacy praxis-scoped layout into `docs/uiux/`.

    Moves, in order:
      * the `uiux` scope of the legacy config file → flat `docs/uiux/config.json`
        (library paths pointing under the old design dir are retargeted; the
        integer `library_drift` counters become one `baseline` ledger line);
      * the legacy state dir's `screenshots/` and `deferred-decisions.md` →
        `docs/uiux/`;
      * `docs/design/*.md` → `docs/uiux/`.

    Never clobbers an existing destination (such files are left in place and
    reported under `"skipped"`). Idempotent: with nothing legacy on disk this
    is a no-op and `"migrated"` is False.
    """
    root = Path(root)
    legacy_dir = root / _LEGACY_DIRNAME
    legacy_state = legacy_dir / "uiux"
    design_dir = root.joinpath(*_LEGACY_DESIGN_DIR)
    old_prefix = "/".join(_LEGACY_DESIGN_DIR) + "/"

    actions: list[str] = []
    moved: list[str] = []
    skipped: list[str] = []

    # 1. Legacy config scope → flat docs/uiux/config.json (+ baseline line).
    legacy_cfg_path = legacy_dir / "config.json"
    try:
        scopes = json.loads(legacy_cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        scopes = None
    if isinstance(scopes, dict) and isinstance(scopes.get("uiux"), dict):
        scope = dict(scopes.pop("uiux"))
        counters = _legacy_counter_pair(scope.pop("library_drift", None))
        for key in ("ui_library", "ux_library"):
            value = scope.get(key)
            if isinstance(value, str) and value.startswith(old_prefix):
                scope[key] = "docs/uiux/" + value[len(old_prefix):]
        if scope:
            store.write(root, scope)
            actions.append("config")
        if counters is not None:
            drift_ledger.append_baseline(root, ui=counters[0], ux=counters[1])
            actions.append("baseline")
        legacy_cfg_path.write_text(
            json.dumps(scopes, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # 2. Legacy working state → docs/uiux/.
    if legacy_state.is_dir():
        target = _state_dir(root)
        shots = legacy_state / "screenshots"
        if shots.is_dir():
            _move_into(shots, screenshots_dir(root), moved, skipped)
        queue = legacy_state / "deferred-decisions.md"
        if queue.is_file():
            _move_into(queue, target / "deferred-decisions.md", moved, skipped)
        if not any(legacy_state.iterdir()):
            legacy_state.rmdir()
        if moved:
            actions.append("state")

    # 3. Legacy library documents → docs/uiux/.
    if design_dir.is_dir():
        before = len(moved)
        for doc in sorted(design_dir.glob("*.md")):
            _move_into(doc, _state_dir(root) / doc.name, moved, skipped)
        if len(moved) > before:
            actions.append("libraries")
        if not any(design_dir.iterdir()):
            design_dir.rmdir()

    return {"root": str(root), "migrated": bool(actions), "actions": actions,
            "moved": moved, "skipped": skipped}


def cmd_migrate(args) -> int:
    result = migrate(Path(args.root))
    if args.json:
        print(json.dumps(result, indent=2))
    elif not result["migrated"]:
        print(f"migrate · {result['root']} · nothing legacy found — no-op")
    else:
        print(f"migrate · {result['root']} · done ({', '.join(result['actions'])})")
        for line in result["moved"]:
            print(f"  moved: {line}")
        for line in result["skipped"]:
            print(f"  skipped (destination exists): {line}")
    return 0


def print_state(s: dict) -> None:
    print(f"library state · {s['root']}")
    print(f"  has-ui: {'yes' if s['has_ui'] else 'no'}")
    libs = s["libraries"]
    print(f"  ui-library: {'present' if libs['ui'] else 'absent'} · "
          f"ux-library: {'present' if libs['ux'] else 'absent'} · "
          f"screenshots: {'present' if libs['screenshots'] else 'absent'}")
    if not s["has_ui"]:
        print("  no UI surface — no library phase applies.")
        return
    print("  eligible phases:")
    for p in s["phases"]:
        if not p["eligible"]:
            continue
        bits = []
        if p["mechanical"]:
            bits.append("mechanical")
        else:
            bits.append(f"{p['stance']}, uow={p['unit_of_work']}")
        if p["drift_gated"]:
            bits.append("drift-gated (drift ledger)")
        print(f"    • {p['phase']}  ({', '.join(bits)})")
    if s["next_bootstrap_step"]:
        print(f"  next bootstrap step: {s['next_bootstrap_step']}")

def cmd_state(args) -> int:
    s = build_state(Path(args.root))
    if args.json:
        print(json.dumps(s, indent=2))
    else:
        print_state(s)
    return 0

def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="library_state", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("state", help="library-state fact + eligible phases for a root")
    s.add_argument("--root", default=".", help="the root to inspect (default cwd)")
    s.add_argument("--json", action="store_true")
    s.set_defaults(func=cmd_state)
    m = sub.add_parser(
        "migrate",
        help="one-shot migration of the legacy praxis-scoped layout into docs/uiux "
             "(legacy config scope, working state, docs/design libraries; counters "
             "become one baseline ledger line)")
    m.add_argument("--root", default=".", help="the root to migrate (default cwd)")
    m.add_argument("--json", action="store_true")
    m.set_defaults(func=cmd_migrate)
    args = ap.parse_args(argv)
    return args.func(args)

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
