"""Policy checks on contracts, independent of any data.

These are the rules a mesh agrees on centrally and every domain applies
automatically ("federated computational governance").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .contract import Contract


@dataclass(frozen=True)
class Finding:
    rule: str
    level: str  # error | warning
    contract: str
    message: str

    def __str__(self) -> str:
        return f"{self.level.upper():<8}{self.rule}  {self.contract}: {self.message}"


SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def lint(c: Contract, interfaces: dict[str, Contract] | None = None) -> list[Finding]:
    out: list[Finding] = []

    def add(rule, level, msg):
        out.append(Finding(rule, level, c.id, msg))

    if not SEMVER.match(c.version):
        add("DC001", "error", f"version {c.version!r} is not semantic (MAJOR.MINOR.PATCH)")
    if c.kind == "product":
        if not c.owner.get("team") or not c.owner.get("contact"):
            add("DC002", "error", "owner.team and owner.contact are required")
        if not c.domain:
            add("DC003", "error", "domain is required")
        if not c.description:
            add("DC004", "warning", "description is empty")
        if not any(f.unique and f.required for f in c.fields):
            add("DC005", "error", "needs a required, unique key field")
        for f in c.fields:
            if f.pii == "direct":
                add("DC006", "error", f"field {f.name} holds direct personal data; "
                                      "pseudonymize or drop it before publishing")
            if f.pii in ("indirect", "pseudonymized") and not c.purpose:
                add("DC007", "error", f"field {f.name} is personal data: declare a purpose")
            if not f.description:
                add("DC008", "warning", f"field {f.name} has no description")
    for ref in c.implements:
        iface = (interfaces or {}).get(ref)
        if iface is None:
            add("DC010", "error", f"implements unknown interface {ref}")
            continue
        out += [Finding("DC011", "error", c.id, m) for m in conformance(c, iface)]
    return out


def conformance(product: Contract, iface: Contract) -> list[str]:
    """Each interface field must exist with the same type and no weaker constraints."""
    problems = []
    for want in iface.fields:
        have = product.field(want.name)
        if have is None:
            problems.append(f"{iface.ref}: field {want.name} is missing")
            continue
        if have.type != want.type:
            problems.append(f"{iface.ref}: {want.name} is {have.type}, interface says {want.type}")
        if want.required and not have.required:
            problems.append(f"{iface.ref}: {want.name} must be required")
        if want.allowed and (not have.allowed or not set(have.allowed) <= set(want.allowed)):
            problems.append(f"{iface.ref}: {want.name} allows values outside {list(want.allowed)}")
        if want.min is not None and (have.min is None or have.min < want.min):
            problems.append(f"{iface.ref}: {want.name} needs min >= {want.min}")
        if want.max is not None and (have.max is None or have.max > want.max):
            problems.append(f"{iface.ref}: {want.name} needs max <= {want.max}")
    return problems


def lint_all(contracts: list[Contract]) -> list[Finding]:
    interfaces = {c.ref: c for c in contracts if c.kind == "interface"}
    findings = []
    for c in contracts:
        findings += lint(c, interfaces)
    return findings
