"""Validate synthetic demo, overview and viewer destinations before writing."""
from itertools import combinations
from pathlib import Path
import unicodedata

from .contracts import ROOT, require


def _portable(path):
    # Compare missing destinations too. Mac volumes may fold case and normalize Unicode.
    return Path(unicodedata.normalize("NFD", str(path).casefold()))


def check_demo_paths(ledger, *outputs):
    """Require distinct destinations before creating a synthetic transaction."""
    check_output_paths(*outputs, ledger=ledger)


def check_output_paths(*outputs, ledger=None):
    """Check all destinations together before creating a report or demo history."""
    paths = [path.resolve() for path in outputs]
    if ledger is not None:
        paths.append(ledger.resolve())
    for left, right in combinations(paths, 2):
        a, b = _portable(left), _portable(right)
        require(not a.is_relative_to(b) and not b.is_relative_to(a),
                "Demo history, index and report must be separate")
        require(not (left.exists() and right.exists() and left.samefile(right)),
                "Demo destinations identify the same file")
    for path in outputs:
        require(not path.is_symlink() and (not path.exists() or
                (path.is_file() and path.stat().st_nlink == 1)), "Demo output must be a regular file without aliases")
    if (ROOT / ".axiom-package-manifest.json").exists():
        for path in paths:
            require(not any(p.exists() and p.samefile(ROOT) for p in (path, *path.parents)),
                    "Write synthetic history and output outside the signed installation")


def check_projection_paths(root, *destinations):
    """Allow each retained projection only at its own default or a separate export path."""
    check_output_paths(*(path for path, _ in destinations))
    protected = ("governance", "model", "scripts", "schemas", "status", "generated/viewer/app",
                 "generated/viewer/status-viewer.html", "generated/viewer/governance-lifecycle-viewer.html",
                 "generated/reports/governance-lifecycle-overview.md")
    for path, default in destinations:
        resolved = path.resolve()
        if resolved == root.resolve() / default:
            continue
        target = _portable(resolved)
        require(not any(target.is_relative_to(_portable((root / name).resolve())) for name in protected),
                "Synthetic export cannot overwrite retained inputs or other projections")
