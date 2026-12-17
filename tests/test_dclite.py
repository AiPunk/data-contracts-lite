from pathlib import Path

import duckdb
import pytest

from dclite.catalog import render
from dclite.cli import main
from dclite.contract import Contract, ContractError, load_dir
from dclite.diff import bump_ok, diff
from dclite.lint import lint_all
from dclite.validate import validate

EX = Path(__file__).parent.parent / "examples"


def rules(findings, contract):
    return {f.rule for f in findings if f.contract == contract and f.level == "error"}


def test_good_contract_passes_and_bad_one_is_caught():
    findings = lint_all(load_dir(EX / "contracts"))
    assert rules(findings, "motor.claims") == set()
    assert {"DC001", "DC002", "DC005", "DC006", "DC011"} <= rules(findings, "household.claims")


def test_unknown_interface_is_an_error():
    c = Contract.from_dict({"id": "x", "version": "1.0.0", "domain": "d", "implements": ["nope@1"],
                            "owner": {"team": "t", "contact": "c"},
                            "fields": [{"name": "k", "type": "string", "required": True, "unique": True}]})
    assert "DC010" in rules(lint_all([c]), "x")


def test_invalid_contract_raises():
    with pytest.raises(ContractError):
        Contract.from_dict({"id": "x", "version": "1.0.0", "fields": [{"name": "a", "type": "text"}]})


def test_validate_csv_finds_unexpected_channel():
    rep = validate(Contract.from_yaml(EX / "contracts" / "motor-claims.yaml"), EX / "data" / "motor-claims.csv")
    failed = [c.name for c in rep.checks if not c.passed]
    assert rep.rows == 6
    assert failed == ["channel: allowed values"]


def test_validate_duckdb_table():
    con = duckdb.connect()
    con.execute("CREATE TABLE t AS SELECT 'a' AS claim_key, DATE '2026-01-01' AS reported_on, "
                "-5.0 AS amount_eur, 'online' AS channel, NULL AS repair_shop")
    rep = validate(Contract.from_yaml(EX / "contracts" / "motor-claims.yaml"), "", con=con, table="t")
    failed = {c.name for c in rep.checks if not c.passed}
    assert "amount_eur: >= 0" in failed
    assert "rows >= 5" in failed


def test_diff_requires_major_bump_for_breaking_change():
    old = Contract.from_yaml(EX / "evolution" / "motor-claims-v1.2.0.yaml")
    new = Contract.from_yaml(EX / "evolution" / "motor-claims-v1.3.0.yaml")
    changes = diff(old, new)
    assert any(c.breaking and "channel" in c.message for c in changes)
    assert any(not c.breaking and "towing" in c.message for c in changes)
    assert not bump_ok(old, new, changes)[0]


def test_catalog_and_cli(tmp_path):
    path = render(load_dir(EX / "contracts"), tmp_path)
    html = path.read_text(encoding="utf-8")
    assert "motor.claims" in html and "claim-features" in html
    assert main(["lint", str(EX / "contracts" / "motor-claims.yaml"),
                 str(EX / "contracts" / "claim-features.interface.yaml")]) == 0
    assert main(["lint", str(EX / "contracts")]) == 1
