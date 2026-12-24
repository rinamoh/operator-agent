"""Loads the registry files and refuses any entry that fails a check."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from . import catalogue

SCHEMA_VERSION = {"owner": 1, "product": 1, "base": 1, "agent": 2, "rules": 1}

DEFAULT_ROOT = Path(__file__).resolve().parent.parent / "registry"


class RegistryError(Exception):
    """The registry cannot be used at all, for example because the owner or rules entry is broken."""


@dataclass
class Rejection:
    file: str
    problems: list[str]


@dataclass
class Registry:
    owner: dict
    rules: dict
    products: dict[str, dict] = field(default_factory=dict)
    agents: dict[str, dict] = field(default_factory=dict)
    bases: dict[str, dict] = field(default_factory=dict)
    rejected: list[Rejection] = field(default_factory=list)

    def sellable_products(self) -> dict[str, dict]:
        return {key: p for key, p in self.products.items() if p["status"] == "active"}

    def uncovered_work(self) -> list[str]:
        """Work no loaded agent can do, for example because an agent's file was deleted."""
        tools = {tool for agent in self.agents.values() for tool in agent["tools"]}
        events = {event for agent in self.agents.values() for event in agent["wakes_on"]}
        missing_tools = sorted(catalogue.TOOL_MINIMUM_LEVEL.keys() - tools)
        missing_events = sorted(catalogue.WAKE_EVENTS - events)
        return [f"nobody can use the tool '{tool}'" for tool in missing_tools] + [
            f"nobody wakes up for '{event}'" for event in missing_events
        ]


class _StrictLoader(yaml.SafeLoader):
    """Plain YAML silently keeps the last of two equal keys. We refuse them instead."""


def _mapping_without_duplicates(loader, node):
    seen = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=True)
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"the key '{key}' appears twice", key_node.start_mark
            )
        seen.add(key)
    return yaml.SafeLoader.construct_mapping(loader, node, deep=True)


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping_without_duplicates
)


def _product_problems(product: dict) -> list[str]:
    problems = []
    evidence_ids = [item["id"] for item in product["evidence"]]
    if len(evidence_ids) != len(set(evidence_ids)):
        problems.append("two evidence items share an id")
    for item in product["objections"]:
        for evidence_id in item["evidence"]:
            if evidence_id not in evidence_ids:
                problems.append(f"an objection points to missing evidence '{evidence_id}'")
    if product["status"] == "active":
        for name in ("price", "pilot"):
            if product[name] is None:
                problems.append(f"an active product needs a {name}")
    return problems


def _agent_problems(agent: dict, bases: dict[str, dict]) -> list[str]:
    base = bases.get(agent["base"])
    if base is None:
        return [f"the base '{agent['base']}' does not exist or was refused"]
    problems = []
    for part in (entry["part"] for entry in agent["context"]):
        if part not in catalogue.CONTEXT_PARTS:
            problems.append(f"unknown context part '{part}'")
        elif part in catalogue.PROSPECT_TEXT_PARTS and not base["reads_prospect_text"]:
            problems.append(f"an internal agent may not read '{part}'")
    for tool, level in agent["tools"].items():
        minimum = catalogue.TOOL_MINIMUM_LEVEL.get(tool)
        if minimum is None:
            problems.append(f"unknown tool '{tool}'")
            continue
        if catalogue.is_looser(level, minimum):
            problems.append(f"'{tool}' is set to '{level}' but must be at least '{minimum}'")
        if tool in catalogue.MUST_BE_IMMEDIATE and level != "act":
            problems.append(f"'{tool}' must be 'act', because it may not be delayed")
        if tool in catalogue.PROSPECT_TOOLS and not base["reads_prospect_text"]:
            problems.append(f"an internal agent may not use '{tool}'")
    return problems


def load_registry(root: Path = DEFAULT_ROOT) -> Registry:
    root = Path(root)
    rejected: list[Rejection] = []

    def read(path: Path, kind: str, extra_check=None) -> dict | None:
        name = path.relative_to(root).as_posix()
        try:
            entry = yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictLoader)
        except (yaml.YAMLError, UnicodeDecodeError, OSError, TypeError) as error:
            rejected.append(Rejection(name, [f"cannot be read: {error}"]))
            return None
        schema = json.loads((root / "schemas" / f"{kind}.v{SCHEMA_VERSION[kind]}.json").read_text(encoding="utf-8"))
        problems = [
            f"{'.'.join(str(p) for p in e.absolute_path) or 'entry'}: {e.message}"
            for e in Draft202012Validator(schema).iter_errors(entry)
        ]
        if not problems:
            if entry["id"] != path.stem:
                problems.append(f"the id '{entry['id']}' does not match the file name")
            if entry["lineage"][-1]["version"] != entry["version"]:
                problems.append("the last lineage line does not explain the current version")
            if extra_check:
                problems.extend(extra_check(entry))
        if problems:
            rejected.append(Rejection(name, problems))
            return None
        return entry

    def read_folder(folder: str, kind: str, extra_check=None) -> dict[str, dict]:
        entries = (read(p, kind, extra_check) for p in sorted((root / folder).glob("*.yaml")))
        return {entry["id"]: entry for entry in entries if entry is not None}

    def must_read(kind: str) -> dict:
        entry = read(root / f"{kind}.yaml", kind)
        if entry is None:
            raise RegistryError(f"{kind}.yaml was refused: {'; '.join(rejected[-1].problems)}")
        return entry

    owner, rules = must_read("owner"), must_read("rules")
    bases = read_folder("bases", "base")
    return Registry(
        owner=owner,
        rules=rules,
        products=read_folder("products", "product", _product_problems),
        agents=read_folder("agents", "agent", lambda agent: _agent_problems(agent, bases)),
        bases=bases,
        rejected=rejected,
    )
