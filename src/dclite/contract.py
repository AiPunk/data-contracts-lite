"""The contract model, read from YAML.

A *product* contract describes one data product a domain publishes. An
*interface* contract describes fields that several products must provide in
the same way, for example so that a federated model can train on all of them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

TYPES = {"string", "integer", "number", "boolean", "date", "timestamp"}
PII = {"none", "direct", "indirect", "pseudonymized", "anonymized"}


class ContractError(ValueError):
    pass


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    required: bool = False
    unique: bool = False
    pii: str = "none"
    description: str = ""
    min: float | None = None
    max: float | None = None
    allowed: tuple | None = None


@dataclass
class Contract:
    id: str
    version: str
    kind: str  # product | interface
    fields: list[Field]
    domain: str = ""
    description: str = ""
    owner: dict = field(default_factory=dict)
    implements: list[str] = field(default_factory=list)
    purpose: list[str] = field(default_factory=list)
    quality: dict = field(default_factory=dict)
    path: Path | None = None

    @property
    def major(self) -> int:
        return int(self.version.split(".")[0])

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.major}"

    def field(self, name: str) -> Field | None:
        return next((f for f in self.fields if f.name == name), None)

    @classmethod
    def from_yaml(cls, path: str | Path) -> Contract:
        path = Path(path)
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        c = cls.from_dict(data)
        c.path = path
        return c

    @classmethod
    def from_dict(cls, d: dict) -> Contract:
        for key in ("id", "version", "fields"):
            if not d.get(key):
                raise ContractError(f"contract {d.get('id', '?')}: missing '{key}'")
        fields = []
        for f in d["fields"]:
            if "name" not in f or "type" not in f:
                raise ContractError(f"contract {d['id']}: every field needs name and type")
            if f["type"] not in TYPES:
                raise ContractError(f"{d['id']}.{f['name']}: unknown type {f['type']!r}")
            pii = f.get("pii", "none")
            if pii not in PII:
                raise ContractError(f"{d['id']}.{f['name']}: unknown pii class {pii!r}")
            allowed = f.get("allowed")
            fields.append(Field(
                name=f["name"], type=f["type"], required=bool(f.get("required", False)),
                unique=bool(f.get("unique", False)), pii=pii, description=f.get("description", ""),
                min=f.get("min"), max=f.get("max"), allowed=tuple(allowed) if allowed else None,
            ))
        names = [f.name for f in fields]
        if len(set(names)) != len(names):
            raise ContractError(f"contract {d['id']}: duplicate field names")
        return cls(
            id=d["id"], version=str(d["version"]), kind=d.get("kind", "product"), fields=fields,
            domain=d.get("domain", ""), description=(d.get("description") or "").strip(),
            owner=d.get("owner") or {}, implements=list(d.get("implements") or []),
            purpose=list(d.get("purpose") or []), quality=d.get("quality") or {},
        )


def load_dir(folder: str | Path) -> list[Contract]:
    return [Contract.from_yaml(p) for p in sorted(Path(folder).rglob("*.yaml"))]
