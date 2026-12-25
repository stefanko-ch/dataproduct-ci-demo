"""Validate ODPS files against the schema, dereference contracts, enforce policy.

Four checks, in order:

1. Schema – the file is valid ODPS v1.1.0 (official JSON Schema).
2. Dereference – every `contractId` on a port points to a contract that exists
   in `contracts/`. The schema only checks that the field is a string.
3. Version pin – every input port's `version` matches the current `version` of
   the contract it points to. A stale pin means this product was built against
   an older contract than the one that is now live.
4. Policy – `status` must be present (the schema makes it optional), and if the
   output ports changed since the base branch the product `version` must have
   been bumped. CI passes the base-branch copy as a second argument.
"""
import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft201909Validator

ROOT = Path(__file__).parent
SCHEMA = json.loads((ROOT / "schema" / "odps-v1.1.0.json").read_text())
CONTRACTS = ROOT / "contracts"


def load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def contract_ids() -> set[str]:
    """Every id declared by a YAML file under contracts/."""
    return set(contracts_by_id().keys())


def contracts_by_id() -> dict[str, dict]:
    """Map every contract id to its parsed YAML."""
    out = {}
    for p in CONTRACTS.glob("*.yaml"):
        c = load_yaml(p)
        if "id" in c:
            out[str(c["id"])] = c
    return out


def check_schema(product: dict) -> list[str]:
    errors = Draft201909Validator(SCHEMA).iter_errors(product)
    return [
        f"schema: {' / '.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
        for e in errors
    ]


def check_dereference(product: dict) -> list[str]:
    known = contract_ids()
    out = []
    for ports in ("inputPorts", "outputPorts"):
        for i, port in enumerate(product.get(ports) or []):
            cid = port.get("contractId")
            if cid and cid not in known:
                out.append(
                    f"dereference: {ports}[{i}] ({port.get('name', '?')}): "
                    f"contractId {cid} is not in contracts/"
                )
    return out


def check_input_pins(product: dict) -> list[str]:
    """Input ports must pin a version that matches the referenced contract."""
    contracts = contracts_by_id()
    out = []
    for i, port in enumerate(product.get("inputPorts") or []):
        cid = port.get("contractId")
        pinned = port.get("version")
        if not cid or cid not in contracts:
            continue  # dereference already reported this
        current = str(contracts[cid].get("version"))
        if pinned is None:
            out.append(
                f"version-pin: inputPorts[{i}] ({port.get('name', '?')}): "
                f"no version pinned, contract {cid} is at {current}"
            )
        elif str(pinned) != current:
            out.append(
                f"version-pin: inputPorts[{i}] ({port.get('name', '?')}): "
                f"pinned {pinned!r} but contract {cid} is at {current!r}"
            )
    return out


def check_policy(product: dict, base: dict | None) -> list[str]:
    out = []
    if "status" not in product:
        out.append("policy: status is missing (required by this repo, optional in the schema)")
    if base is not None:
        change = describe_port_change(base, product)
        if change and product.get("version") == base.get("version"):
            out.append(
                f"policy: {change} but product version stayed at {product.get('version')!r}. "
                f"Bump it (semver)."
            )
    return out


def describe_port_change(a: dict, b: dict) -> str | None:
    """Return a short human-readable label for what changed in outputPorts, or None."""
    before = {p.get("name"): p for p in (a.get("outputPorts") or [])}
    after = {p.get("name"): p for p in (b.get("outputPorts") or [])}
    removed = sorted(set(before) - set(after))
    added = sorted(set(after) - set(before))
    if removed:
        return f"output port {removed[0]!r} was removed"
    if added:
        return f"output port {added[0]!r} was added"
    for name in sorted(set(before) & set(after)):
        if before[name].get("version") != after[name].get("version"):
            return (
                f"output port {name!r} bumped from version "
                f"{before[name].get('version')!r} to {after[name].get('version')!r}"
            )
        if before[name] != after[name]:
            return f"output port {name!r} changed"
    return None


def validate(path: str, base_path: str | None) -> int:
    product = load_yaml(Path(path))
    base = load_yaml(Path(base_path)) if base_path else None

    errors = (
        check_schema(product)
        + check_dereference(product)
        + check_input_pins(product)
        + check_policy(product, base)
    )
    if not errors:
        print(f"{path}: valid ODPS {product.get('apiVersion')}")
        return 0
    for e in errors:
        print(f"{path}: {e}")
    return 1


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        print("usage: validate.py <product.odps.yaml> [<base.odps.yaml>]")
        sys.exit(2)
    sys.exit(validate(sys.argv[1], sys.argv[2] if len(sys.argv) == 3 else None))
