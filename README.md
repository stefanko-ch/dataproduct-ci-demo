# dataproduct-ci-demo

A minimal example of two [Open Data Product Standard](https://bitol-io.github.io/open-data-product-standard/) (ODPS v1.1.0) files wrapped around
four [ODCS](https://bitol-io.github.io/open-data-contract-standard/) contracts for a small web-shop, validated on every pull request by
`validate.py` against the official JSON Schema plus three policy checks.

`sales-orders` is the silver product, `revenue-analytics` is a gold product built on top of it – its input port pins the `orders` contract at the exact version it was built against. Written for two articles:

- [Open Data Product Standard: when a contract isn't enough](https://stefanko.ch/p/open-data-product-standard-hands-on/) – the `sales-orders` product and the first three checks
- [Two products, one mesh: when ODPS and ODCS work together](https://stefanko.ch/p/odps-odcs-together/) – `revenue-analytics` on top, and the version-pin check that catches upstream drift

The open pull requests are the failure modes from the posts: each one turns CI red.

## What's in it

| File | What it is |
|---|---|
| `products/sales-orders.odps.yaml` | Silver product – two output ports (`orders_clean`, `orders_items`) |
| `products/revenue-analytics.odps.yaml` | Gold product – one input port pinned to `orders` v1.0.0, two output ports (`daily_revenue`, `monthly_revenue`) |
| `contracts/orders.odcs.yaml` | ODCS contract for the `orders_clean` port – `orders` schema with primary key, enum status, SLAs |
| `contracts/order-items.odcs.yaml` | ODCS contract for the `orders_items` port – `order_items` schema with a foreign-key relationship to `orders` |
| `contracts/daily-revenue.odcs.yaml` | ODCS contract for the `daily_revenue` port – one row per day |
| `contracts/monthly-revenue.odcs.yaml` | ODCS contract for the `monthly_revenue` port – rolled up from daily |
| `schema/odps-v1.1.0.json` | The official ODPS v1.1.0 JSON Schema, from [bitol-io/open-data-product-standard](https://github.com/bitol-io/open-data-product-standard) |
| `validate.py` | Four checks – schema (JSON Schema), dereference (every `contractId` must exist), version-pin (input ports pin the contract's current version), policy (`status` must be set; output ports must bump the product version) |
| `.github/workflows/data-product.yml` | Runs `validate.py` on every ODPS file in `products/`, with the base-branch copy for the version-bump check |
| `pyproject.toml`, `uv.lock` | Pinned dependencies, installed with uv |

## Setup

You need [git](https://git-scm.com) and [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
git clone https://github.com/stefanko-ch/dataproduct-ci-demo
cd dataproduct-ci-demo
uv sync
```

## Run it

Validate the product file:

```bash
uv run python validate.py products/sales-orders.odps.yaml
```

```text
products/sales-orders.odps.yaml: valid ODPS v1.1.0
```

Validate it **as a pull request would** (base-branch copy for the version-bump check):

```bash
uv run python validate.py products/sales-orders.odps.yaml base.odps.yaml
```

## The four failure modes

Every pull request in this repo demonstrates one of the four checks the validator can fail on:

| PR | Change | Which check fails |
|---|---|---|
| [#1](../../pull/1) | Removes the `orders_items` output port | **policy** – ports changed but product `version` stayed `v1.0.0` |
| [#2](../../pull/2) | `contractId` on the `orders_clean` port points at a UUID no contract carries | **dereference** – contractId not in `contracts/` |
| [#3](../../pull/3) | Removes `status: active` from the product | **policy** – `status` is missing (required by this repo, optional in the schema) |
| [#4](../../pull/4) | Bumps the `orders_clean` port's version from `1.0.0` to `2.0.0` without bumping the product version | **policy** – outputPorts changed but product version stayed |

Open each PR to see the red run.

## Why this exists

The ODPS JSON Schema answers "is this a valid product file?" but not "does what it says still match reality?" The four PRs above show the gap: each one is accepted by the schema (or would be, without the stricter policy) but describes a product that would break for a consumer. Each check is a single function in `validate.py`, 20-ish lines, easy to extend.

See the [post](https://stefanko.ch/p/open-data-product-standard-hands-on/) for the background, design decisions and tool survey.
