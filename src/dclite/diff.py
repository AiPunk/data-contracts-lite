"""Compare two versions of a contract and check the version bump.

From the consumer's point of view a change is breaking if code that worked
with the old contract can fail with the new one.
"""

from __future__ import annotations

from dataclasses import dataclass

from .contract import Contract


@dataclass
class Change:
    breaking: bool
    message: str

    def __str__(self) -> str:
        return ("BREAKING " if self.breaking else "minor    ") + self.message


def diff(old: Contract, new: Contract) -> list[Change]:
    changes: list[Change] = []
    for o in old.fields:
        n = new.field(o.name)
        if n is None:
            changes.append(Change(True, f"field {o.name} removed"))
            continue
        if n.type != o.type:
            changes.append(Change(True, f"{o.name}: type {o.type} -> {n.type}"))
        if o.required and not n.required:
            changes.append(Change(True, f"{o.name}: no longer required (may be null)"))
        if o.unique and not n.unique:
            changes.append(Change(True, f"{o.name}: no longer unique"))
        if o.allowed and (not n.allowed or not set(n.allowed) <= set(o.allowed)):
            added = sorted(set(n.allowed or []) - set(o.allowed)) or ["any value"]
            changes.append(Change(True, f"{o.name}: new allowed values {added}"))
        if o.min is not None and (n.min is None or n.min < o.min):
            changes.append(Change(True, f"{o.name}: lower bound relaxed"))
        if o.max is not None and (n.max is None or n.max > o.max):
            changes.append(Change(True, f"{o.name}: upper bound relaxed"))
        if o.pii != n.pii:
            changes.append(Change(False, f"{o.name}: pii {o.pii} -> {n.pii}"))
    for n in new.fields:
        if old.field(n.name) is None:
            changes.append(Change(False, f"field {n.name} added"))
    return changes


def required_bump(changes: list[Change]) -> str:
    if any(c.breaking for c in changes):
        return "major"
    return "minor" if changes else "none"


def bump_ok(old: Contract, new: Contract, changes: list[Change]) -> tuple[bool, str]:
    o = [int(x) for x in old.version.split(".")]
    n = [int(x) for x in new.version.split(".")]
    need = required_bump(changes)
    if need == "major" and n[0] <= o[0]:
        return False, f"breaking changes need a new major version (> {o[0]}.x.x), got {new.version}"
    if need == "minor" and n <= o:
        return False, f"changes need a higher version than {old.version}, got {new.version}"
    return True, f"version {old.version} -> {new.version} fits ({need} change)"
