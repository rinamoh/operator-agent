from operator_agent.memory import Memory
from operator_agent.registry import load_registry
from operator_agent.store import Store

PRODUCT = "delivery-harness"
TEST_PRICE = {"amount": 111, "currency": "USD", "unit": "test price"}
TEST_PILOT = {"amount": 222, "currency": "USD", "covers": "test pilot"}


def active_registry():
    """The real registry with one product for sale. Its version and prices are for tests only."""
    registry = load_registry()
    registry.products[PRODUCT].update(version="0.1.0", price=TEST_PRICE, pilot=TEST_PILOT)
    registry.products["spec-and-mold-review"]["status"] = "draft"
    return registry


def small_market(path):
    store = Store(path)
    store.add_company("kestrel", "Kestrel Ledger")
    store.add_person("tomas", "kestrel", "Tomás", "tomas@kestrel.example", "engineering manager")
    store.add_person("amara", "kestrel", "Amara", "amara@kestrel.example", "CTO")
    store.add_person("ines", "kestrel", "Inès", "ines@kestrel.example", "procurement officer")
    return store, Memory(store)


def email(text="Hello, may I ask one question?", person_id="tomas", unasked=False, **more):
    return {"person_id": person_id, "product_id": PRODUCT, "product_version": "0.1.0", "text": text,
            "claims": [], "template": None, "unasked": unasked, **more}
