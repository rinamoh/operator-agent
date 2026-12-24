import ast
from pathlib import Path

import operator_agent
from operator_agent.defaults import DEFAULTS


def test_every_default_says_who_chose_it_and_why():
    assert all(default.chosen_by and default.why for default in DEFAULTS.values())


def test_no_other_file_holds_a_number_we_chose():
    found = []
    for path in Path(operator_agent.__file__).parent.glob("*.py"):
        if path.name == "defaults.py":
            continue
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                if isinstance(node.value.value, (int, float)):
                    found.append(f"{path.name}: {ast.unparse(node)}")
    assert found == []
