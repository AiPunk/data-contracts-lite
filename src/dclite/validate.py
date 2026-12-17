"""Check a dataset against its contract, using DuckDB.

Works on CSV and Parquet files and on tables in a DuckDB database.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import duckdb

from .contract import Contract

SQL_TYPES = {
    "string": "VARCHAR", "integer": "BIGINT", "number": "DOUBLE",
    "boolean": "BOOLEAN", "date": "DATE", "timestamp": "TIMESTAMP",
}


@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""


@dataclass
class Report:
    contract: str
    rows: int
    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    def summary(self) -> str:
        failed = [c for c in self.checks if not c.passed]
        head = f"{self.contract}: {self.rows} rows, {len(self.checks) - len(failed)}/{len(self.checks)} checks passed"
        return "\n".join([head] + [f"  FAILED {c.name}: {c.detail}" for c in failed])

    def to_dict(self) -> dict:
        return {"contract": self.contract, "rows": self.rows, "passed": self.passed,
                "checks": [c.__dict__ for c in self.checks]}


def validate(contract: Contract, source: str | Path, con=None, table: str | None = None) -> Report:
    """``source`` is a CSV/Parquet path, or with ``table`` a DuckDB connection is used."""
    con = con or duckdb.connect()
    if table:
        rel = table
    else:
        p = str(source)
        reader = "read_parquet" if p.endswith(".parquet") else "read_csv"
        literal = "'" + p.replace("'", "''") + "'"
        con.execute(f"CREATE OR REPLACE TEMP VIEW _dc_data AS SELECT * FROM {reader}({literal})")
        rel = "_dc_data"

    columns = {r[0] for r in con.execute(f"DESCRIBE {rel}").fetchall()}
    rows = con.execute(f"SELECT COUNT(*) FROM {rel}").fetchone()[0]
    rep = Report(contract.ref, rows)

    missing = [f.name for f in contract.fields if f.name not in columns]
    rep.checks.append(Check("schema: all fields present", not missing, ", ".join(missing)))
    extra = sorted(columns - {f.name for f in contract.fields})
    rep.checks.append(Check("schema: no undeclared columns", not extra, ", ".join(extra)))

    for f in contract.fields:
        if f.name in missing:
            continue
        col = f'"{f.name}"'

        def count(where: str) -> int:
            return con.execute(f"SELECT COUNT(*) FROM {rel} WHERE {where}").fetchone()[0]  # noqa: B023

        bad = count(f"{col} IS NOT NULL AND TRY_CAST({col} AS {SQL_TYPES[f.type]}) IS NULL")
        rep.checks.append(Check(f"{f.name}: type {f.type}", bad == 0, f"{bad} values"))
        typed = f"TRY_CAST({col} AS {SQL_TYPES[f.type]})"
        if f.required:
            n = count(f"{col} IS NULL")
            rep.checks.append(Check(f"{f.name}: not null", n == 0, f"{n} nulls"))
        if f.unique:
            n = con.execute(f"SELECT COUNT(*) - COUNT(DISTINCT {col}) FROM {rel}").fetchone()[0]
            rep.checks.append(Check(f"{f.name}: unique", n == 0, f"{n} duplicates"))
        if f.min is not None:
            n = count(f"{typed} < {f.min}")
            rep.checks.append(Check(f"{f.name}: >= {f.min}", n == 0, f"{n} values below"))
        if f.max is not None:
            n = count(f"{typed} > {f.max}")
            rep.checks.append(Check(f"{f.name}: <= {f.max}", n == 0, f"{n} values above"))
        if f.allowed:
            values = ", ".join("'" + str(v).replace("'", "''") + "'" for v in f.allowed)
            n = count(f"{col} IS NOT NULL AND CAST({col} AS VARCHAR) NOT IN ({values})")
            rep.checks.append(Check(f"{f.name}: allowed values", n == 0, f"{n} other values"))

    q = contract.quality
    if "row_count_min" in q:
        rep.checks.append(Check(f"rows >= {q['row_count_min']}", rows >= q["row_count_min"], f"{rows} rows"))
    for name, share in (q.get("max_null_share") or {}).items():
        if name in columns and rows:
            n = con.execute(f'SELECT COUNT(*) FROM {rel} WHERE "{name}" IS NULL').fetchone()[0]
            rep.checks.append(Check(f"{name}: nulls <= {share:.0%}", n / rows <= share, f"{n / rows:.1%}"))
    return rep
