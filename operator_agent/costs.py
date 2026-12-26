"""What one run's models cost, per simulated day and per agent, counted from its trace.

Run with: python -m operator_agent.costs data/runs/RUN.sqlite
"""

import json
import sqlite3
import sys
from pathlib import Path

from .defaults import DAY


def costs(path: Path) -> dict:
    db = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        rows = db.execute(
            """SELECT agent_id, at, json_extract(details, '$.model'), json_extract(details, '$.tokens_in'), json_extract(details, '$.tokens_out'),
                      json_extract(details, '$.actual_usd'), json_extract(details, '$.list_price_usd')
               FROM trace WHERE kind = 'model' ORDER BY id""").fetchall()
        companies = db.execute("SELECT count(*) FROM company").fetchone()[0]
    finally:
        db.close()

    first = min((r[1] for r in rows), default=0)  # day 1 is the first day a model worked

    def total(some: list) -> dict:
        return {"calls": len(some), "tokens_in": sum(r[3] for r in some), "tokens_out": sum(r[4] for r in some),
                "paid_usd": round(sum(r[5] for r in some), 6), "list_price_usd": round(sum(r[6] for r in some), 6)}

    def by(key) -> dict:
        return {str(name): total([r for r in rows if key(r) == name]) for name in sorted({key(r) for r in rows})}
    everything = total(rows)
    return {**everything, "companies": companies, "list_price_usd_per_company": round(everything["list_price_usd"] / max(1, companies), 6),
            "models": sorted({r[2] for r in rows}), "per_agent": by(lambda r: r[0]), "per_day": by(lambda r: (r[1] - first) // DAY + 1)}


if __name__ == "__main__":
    print(json.dumps(costs(Path(sys.argv[1])), indent=1))
