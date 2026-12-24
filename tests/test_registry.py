import json
import shutil

import pytest
import yaml

from operator_agent import catalogue
from operator_agent.registry import DEFAULT_ROOT, RegistryError, load_registry


@pytest.fixture
def root(tmp_path):
    return shutil.copytree(DEFAULT_ROOT, tmp_path / "registry")


def change(path, edit):
    entry = yaml.safe_load(path.read_text(encoding="utf-8"))
    edit(entry)
    path.write_text(yaml.safe_dump(entry, sort_keys=False), encoding="utf-8")


def only_problem(registry, file):
    assert [r.file for r in registry.rejected] == [file]
    return " ".join(registry.rejected[0].problems)


def test_the_real_registry_loads():
    registry = load_registry()
    assert registry.rejected == []
    assert registry.uncovered_work() == []
    assert set(registry.agents) == {"lead", "research", "outreach", "conversation", "pilot"}
    assert set(registry.products) == {"delivery-harness", "spec-and-mold-review"}


def test_a_broken_product_is_refused_and_the_rest_still_load(root):
    change(root / "products/delivery-harness.yaml", lambda e: e.pop("who_for"))
    registry = load_registry(root)
    assert "who_for" in only_problem(registry, "products/delivery-harness.yaml")
    assert set(registry.products) == {"spec-and-mold-review"}
    assert len(registry.agents) == 5


def test_a_product_without_a_price_cannot_be_active(root):
    change(root / "products/delivery-harness.yaml", lambda e: e.update(status="active"))
    problem = only_problem(load_registry(root), "products/delivery-harness.yaml")
    assert "needs a price" in problem and "needs a pilot" in problem


def test_only_active_products_are_sellable(root):
    def activate(entry):
        entry.update(
            status="active",
            price={"amount": 1, "currency": "USD", "unit": "test"},
            pilot={"amount": 1, "currency": "USD", "covers": "test"},
        )
    change(root / "products/delivery-harness.yaml", activate)
    assert set(load_registry(root).sellable_products()) == {"delivery-harness"}


def test_a_new_product_needs_only_a_file(root):
    text = (root / "products/spec-and-mold-review.yaml").read_text(encoding="utf-8")
    new = root / "products/third-product.yaml"
    new.write_text(text.replace("id: spec-and-mold-review", "id: third-product"), encoding="utf-8")
    assert "third-product" in load_registry(root).products


@pytest.mark.parametrize("tool", ["quote_price", "offer_discount"])
def test_an_agent_cannot_loosen_a_price_tool(root, tool):
    change(root / "agents/conversation.yaml", lambda e: e["tools"].update({tool: "act"}))
    assert tool in only_problem(load_registry(root), "agents/conversation.yaml")


def test_opting_out_cannot_be_delayed(root):
    change(root / "agents/conversation.yaml", lambda e: e["tools"].update(record_opt_out="wait"))
    assert "delayed" in only_problem(load_registry(root), "agents/conversation.yaml")


def test_an_internal_agent_cannot_read_or_write_to_prospects(root):
    def edit(entry):
        entry["context"].append({"part": "prospect_thread", "max_tokens": 100})
        entry["tools"]["send_message"] = "wait"
    change(root / "agents/research.yaml", edit)
    problem = only_problem(load_registry(root), "agents/research.yaml")
    assert "prospect_thread" in problem and "send_message" in problem


def test_an_agent_cannot_override_its_base(root):
    change(root / "agents/lead.yaml", lambda e: e.update(reads_prospect_text=True))
    assert "reads_prospect_text" in only_problem(load_registry(root), "agents/lead.yaml")


def test_an_unknown_tool_is_refused(root):
    change(root / "agents/lead.yaml", lambda e: e["tools"].update(send_money="act"))
    assert "send_money" in only_problem(load_registry(root), "agents/lead.yaml")


def test_a_version_change_must_be_explained(root):
    change(root / "agents/lead.yaml", lambda e: e.update(version="9.9.9"))
    assert "lineage" in only_problem(load_registry(root), "agents/lead.yaml")


def test_a_key_written_twice_is_refused(root):
    path = root / "agents/lead.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "\nbase: internal\n", encoding="utf-8")
    assert "appears twice" in only_problem(load_registry(root), "agents/lead.yaml")


def test_a_broken_base_also_refuses_its_agents(root):
    change(root / "bases/internal.yaml", lambda e: e.pop("rules"))
    registry = load_registry(root)
    assert {r.file for r in registry.rejected} == {
        "bases/internal.yaml", "agents/lead.yaml", "agents/research.yaml"
    }


@pytest.mark.parametrize("file, field", [("owner.yaml", "goal"), ("rules.yaml", "rules")])
def test_a_broken_owner_or_rules_entry_stops_everything(root, file, field):
    change(root / file, lambda e: e.pop(field))
    with pytest.raises(RegistryError):
        load_registry(root)


@pytest.mark.parametrize("agent", ["lead", "research", "outreach", "conversation", "pilot"])
def test_a_deleted_agent_is_noticed(root, agent):
    (root / f"agents/{agent}.yaml").unlink()
    registry = load_registry(root)
    assert registry.rejected == []
    assert registry.uncovered_work() != []


def test_the_schema_and_the_code_list_the_same_wake_events():
    schema = json.loads((DEFAULT_ROOT / "schemas/agent.v2.json").read_text(encoding="utf-8"))
    assert set(schema["properties"]["wakes_on"]["items"]["enum"]) == catalogue.WAKE_EVENTS
