"""Run with: python -m operator_agent.check"""

import sys

from .registry import RegistryError, load_registry


def main() -> int:
    try:
        registry = load_registry()
    except RegistryError as error:
        print(f"STOPPED: {error}")
        return 1
    print(f"Owner: {registry.owner['name']}")
    for product in registry.products.values():
        note = "" if product["status"] == "active" else " (draft: agents may not sell it yet)"
        print(f"Product: {product['name']} {product['version']}{note}")
    for agent in registry.agents.values():
        print(f"Agent: {agent['id']} {agent['version']}, {len(agent['tools'])} tools")
    for rejection in registry.rejected:
        print(f"REFUSED: {rejection.file}")
        for problem in rejection.problems:
            print(f"  - {problem}")
    uncovered = registry.uncovered_work()
    for problem in uncovered:
        print(f"MISSING: {problem}")
    print(f"{len(registry.rejected)} entries refused, {len(uncovered)} jobs without an agent")
    return 1 if registry.rejected or uncovered else 0


if __name__ == "__main__":
    sys.exit(main())
