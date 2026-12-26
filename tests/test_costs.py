from operator_agent.costs import costs
from operator_agent.executor import ModelAnswer
from tests.test_operator import Game


def test_the_days_and_the_agents_add_up_to_the_total(tmp_path):
    game = Game(tmp_path)
    game.model.ask = lambda size, messages, tools: ModelAnswer("", [], "test", 100, 10, 0.0, 0.25)
    game.event("tick")
    game.now += 86400
    game.event("tick")
    found = costs(tmp_path / "operator.sqlite")
    assert found["calls"] >= 2 and found["list_price_usd"] == 0.25 * found["calls"] and found["paid_usd"] == 0
    for part in ("per_agent", "per_day"):
        for key in ("calls", "tokens_in", "tokens_out", "list_price_usd"):
            assert sum(x[key] for x in found[part].values()) == found[key]
    assert len(found["per_day"]) == 2
