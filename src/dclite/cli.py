"""Command line interface: ``dclite lint|validate|diff|catalog``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .catalog import load_results, render
from .contract import Contract, ContractError, load_dir
from .diff import bump_ok, diff
from .lint import lint_all
from .validate import validate


def _contracts(paths: list[Path]) -> list[Contract]:
    out: list[Contract] = []
    for p in paths:
        out += load_dir(p) if p.is_dir() else [Contract.from_yaml(p)]
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="dclite", description="Data contracts: lint, validate, diff, catalog.")
    sub = p.add_subparsers(dest="cmd", required=True)

    li = sub.add_parser("lint", help="check contracts against the mesh policies")
    li.add_argument("paths", nargs="+", type=Path)
    li.add_argument("--strict", action="store_true", help="fail on warnings too")

    va = sub.add_parser("validate", help="check data against a contract")
    va.add_argument("contract", type=Path)
    va.add_argument("data", nargs="?", help="CSV or Parquet file")
    va.add_argument("--duckdb", help="DuckDB database file")
    va.add_argument("--table", help="table or view in the DuckDB database")
    va.add_argument("--json", type=Path, help="append the report to this JSON file")

    di = sub.add_parser("diff", help="compare two versions of a contract")
    di.add_argument("old", type=Path)
    di.add_argument("new", type=Path)

    ca = sub.add_parser("catalog", help="write a static HTML catalog")
    ca.add_argument("paths", nargs="+", type=Path)
    ca.add_argument("-o", "--out", type=Path, default=Path("site"))
    ca.add_argument("--results", type=Path, help="JSON with validation reports")
    ca.add_argument("--title", default="Data product catalog")

    a = p.parse_args(argv)
    try:
        if a.cmd == "lint":
            findings = lint_all(_contracts(a.paths))
            for f in findings:
                print(f)
            errors = [f for f in findings if f.level == "error" or a.strict]
            print(f"{len(findings)} findings, {len(errors)} blocking")
            return 1 if errors else 0
        if a.cmd == "validate":
            import duckdb

            c = Contract.from_yaml(a.contract)
            if a.table:
                rep = validate(c, "", con=duckdb.connect(a.duckdb or ":memory:", read_only=bool(a.duckdb)),
                               table=a.table)
            elif a.data:
                rep = validate(c, a.data)
            else:
                p.error("give a data file or --table")
            print(rep.summary())
            if a.json:
                existing = json.loads(a.json.read_text()) if a.json.exists() else []
                existing = [r for r in existing if r["contract"] != rep.contract] + [rep.to_dict()]
                a.json.write_text(json.dumps(existing, indent=2))
            return 0 if rep.passed else 1
        if a.cmd == "diff":
            old, new = Contract.from_yaml(a.old), Contract.from_yaml(a.new)
            changes = diff(old, new)
            for ch in changes:
                print(ch)
            ok, msg = bump_ok(old, new, changes)
            print(msg)
            return 0 if ok else 1
        if a.cmd == "catalog":
            path = render(_contracts(a.paths), a.out, load_results(a.results), title=a.title)
            print(f"wrote {path}")
            return 0
    except (ContractError, FileNotFoundError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
