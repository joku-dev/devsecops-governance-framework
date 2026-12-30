"""Append-only requirement/artifact relationships and explicit current successors.

A successor is declared governance evidence, not independent owner approval.
Only effective equivalent derivations on the same artifact can retire a record.
Old records keep their exact decision, requirement revision and artifact digest.
"""
from __future__ import annotations


def superseded_entries(entries, errors):
    """Return retired IDs only when the entire successor graph is unambiguous."""
    initial = len(errors)
    indexed = {}
    for row in entries:
        identity = row['id']
        if identity in indexed:
            errors.append(f'duplicate artifact register ID: {identity}')
        indexed[identity] = row
    successor = {}
    for row in entries:
        if 'supersedes' not in row:
            continue
        refs = row['supersedes']
        if (type(refs) is not list or not refs or any(type(r) is not str for r in refs)
                or len(refs) != len(set(refs))):
            errors.append(f"{row['id']} invalid supersession references")
            continue
        decision = row['decision']
        if (decision['kind'] != 'derivation' or decision['status'] != 'effective'
                or decision['equivalence'] != 'equivalent'):
            errors.append(f"{row['id']} supersession requires an effective equivalent derivation")
        for ref in refs:
            previous = indexed.get(ref)
            if previous is None or ref == row['id']:
                errors.append(f"{row['id']} supersession references unknown or self entry {ref}")
                continue
            if ref in successor and successor[ref] != row['id']:
                errors.append(f'{ref} supersession forks to multiple successors')
            successor[ref] = row['id']
            if (previous['artifact']['path'] != row['artifact']['path']
                    or previous['artifact']['type'] != row['artifact']['type']):
                errors.append(f"{row['id']} supersession must retain the artifact path and type")
            if (previous['decision']['status'] != 'effective'
                    or previous['decision']['equivalence'] != 'equivalent'):
                errors.append(f"{row['id']} supersession predecessor was not effective and equivalent")
    done = set()
    for start in successor:
        seen = set()
        current = start
        while current in successor and current not in done:
            if current in seen:
                errors.append(f'{start} supersession contains a cycle')
                break
            seen.add(current)
            current = successor[current]
        done.update(seen)
    return set(successor) if len(errors) == initial else set()


def terminal_artifact_entries(entries):
    """Keep only the ends of valid chains, including unresolved decisions for review."""
    errors = []
    try:
        retired = superseded_entries(entries, errors)
    except (KeyError, TypeError) as exc:
        raise ValueError("Malformed artifact mapping history") from exc
    if errors:
        raise ValueError("; ".join(errors))
    return [entry for entry in entries if entry["id"] not in retired]


def effective_artifact_entries(entries):
    """A retained historical decision can still have status effective."""
    return [entry for entry in terminal_artifact_entries(entries)
            if entry["decision"]["status"] == "effective"]
