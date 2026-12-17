# data-contracts-lite

**Data contracts for data mesh products, small enough to read in one sitting:
policy checks, data validation on DuckDB, breaking-change detection and a
static catalog.**

In a data mesh every domain owns and publishes its own data products. That
only works if a few rules are shared and enforced automatically, not in a
meeting: who owns the product, which fields hold personal data, what a
consumer can rely on, and when a change breaks someone else's pipeline. A data
contract is the written form of that promise. `dclite` checks it.

![Catalog](docs/catalog.png)

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .

dclite lint examples/contracts
dclite validate examples/contracts/motor-claims.yaml examples/data/motor-claims.csv
dclite diff examples/evolution/motor-claims-v1.2.0.yaml examples/evolution/motor-claims-v1.3.0.yaml
dclite catalog examples/contracts -o site
```

## A contract

```yaml
id: motor.claims
version: 1.2.0
kind: product
domain: motor
description: One row per motor claim, without names or contact data.
owner: {team: Motor Claims Analytics, contact: motor-analytics@example.org}
implements: [claim-features@1]          # interface shared with other domains
purpose: [claims-statistics, fraud-model-training]
quality:
  row_count_min: 5
fields:
  - {name: claim_key, type: string, required: true, unique: true, pii: pseudonymized}
  - {name: amount_eur, type: number, required: true, min: 0, max: 200000}
  - {name: channel, type: string, required: true, allowed: [online, agent]}
```

Two kinds of contracts:

* **product**: one data product of one domain.
* **interface**: fields several products must provide in exactly the same
  way. This is what makes products from different domains combinable, for
  example as inputs to one federated model.

## 1. Policies (`dclite lint`)

The rules a mesh agrees on centrally, applied to every contract:

```
ERROR   DC001  household.claims: version '2.0' is not semantic (MAJOR.MINOR.PATCH)
ERROR   DC002  household.claims: owner.team and owner.contact are required
WARNING DC004  household.claims: description is empty
ERROR   DC005  household.claims: needs a required, unique key field
WARNING DC008  household.claims: field claim_key has no description
ERROR   DC006  household.claims: field policyholder_name holds direct personal data; pseudonymize or drop it before publishing
WARNING DC008  household.claims: field policyholder_name has no description
WARNING DC008  household.claims: field amount_eur has no description
WARNING DC008  household.claims: field channel has no description
ERROR   DC011  household.claims: claim-features@1: amount_eur is integer, interface says number
ERROR   DC011  household.claims: claim-features@1: amount_eur needs min >= 0
ERROR   DC011  household.claims: claim-features@1: channel must be required
ERROR   DC011  household.claims: claim-features@1: channel allows values outside ['online', 'agent', 'phone']
13 findings, 8 blocking
```

| Rule | Checks |
|---|---|
| DC001 | semantic version |
| DC002 / DC003 | owner team and contact, domain |
| DC005 | a required, unique key |
| DC006 | no direct personal data in a published product |
| DC007 | personal or pseudonymised data needs a declared purpose |
| DC010 / DC011 | declared interfaces exist and are implemented with the same types and no weaker constraints |
| DC004 / DC008 | descriptions (warnings) |

## 2. Data validation (`dclite validate`)

Checks a CSV, Parquet file or DuckDB table against the contract: columns,
types, nulls, uniqueness, ranges, allowed values, row count and null shares.

```
motor.claims@1: 6 rows, 16/17 checks passed
  FAILED channel: allowed values: 1 other values
```

The example data contains a claim reported by phone, which the contract does
not allow yet.

## 3. Contract evolution (`dclite diff`)

Allowing `phone` fixes the data, but it is a breaking change for consumers
that rely on the old list of values:

```
BREAKING channel: new allowed values ['phone']
minor    field towing added
breaking changes need a new major version (> 1.x.x), got 1.3.0
```

Run `dclite diff` in CI on every pull request that touches a contract.

## 4. Catalog (`dclite catalog`)

A single static `index.html` with all interfaces and products, their owners,
personal data classes, policy findings and the latest validation results
(`--results`, written by `dclite validate --json`). It can be published with
GitHub Pages.

## Relation to other tools

The format is deliberately minimal. For a full specification look at the
[Open Data Contract Standard](https://github.com/bitol-io/open-data-contract-standard)
and tools such as the Data Contract CLI. `dclite` shows the mechanics with a
few hundred lines of Python.

Used in [federated-mesh](https://github.com/AiPunk/federated-mesh), where
three legally separate insurers publish data products and train one model
without sharing data.

## Development

```bash
pip install -e ".[dev]"
ruff check .
pytest -q
```

## License

MIT
