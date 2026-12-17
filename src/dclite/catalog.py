"""Render a static HTML catalog of all contracts, with validation results."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, PackageLoader, select_autoescape

from .contract import Contract
from .lint import lint_all


def render(contracts: list[Contract], out_dir: Path, results: dict | None = None,
           title: str = "Data product catalog", intro: str = "", links: list[dict] | None = None) -> Path:
    env = Environment(loader=PackageLoader("dclite", "templates"), autoescape=select_autoescape())
    findings = lint_all(contracts)
    by_contract: dict[str, list] = {}
    for f in findings:
        by_contract.setdefault(f.contract, []).append(f)
    products = sorted((c for c in contracts if c.kind == "product"), key=lambda c: (c.domain, c.id))
    interfaces = [c for c in contracts if c.kind == "interface"]
    html = env.get_template("catalog.html.j2").render(
        title=title, intro=intro, links=links or [], products=products, interfaces=interfaces,
        findings=by_contract, results=results or {},
        implementers={i.ref: [p.id for p in products if i.ref in p.implements] for i in interfaces},
        generated=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    return path


def load_results(path: Path | None) -> dict:
    if not path or not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {r["contract"]: r for r in data} if isinstance(data, list) else data
