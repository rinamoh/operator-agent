from operator_agent import catalogue
from operator_agent.docs import ROOT, SOURCES, documents
from operator_agent.registry import load_registry


def test_the_documents_say_what_the_registry_says():
    for name, text in documents(load_registry()).items():
        assert (ROOT / name).read_text(encoding="utf-8") == text, f"run: python -m operator_agent.docs ({name})"


def test_the_generated_tables_cover_every_agent():
    texts = documents(load_registry())
    for agent in load_registry().agents:
        assert f"### {agent}" in texts["CONTEXT.md"] and f"{agent}: `" in texts["AUTONOMY.md"]


def test_every_context_part_names_its_source():
    assert set(SOURCES) == catalogue.CONTEXT_PARTS


def test_architecture_fits_on_two_pages():
    assert len((ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8").split()) <= 1000
