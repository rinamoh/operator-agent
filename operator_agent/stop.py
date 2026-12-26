"""The owner's stop button. Run with: python -m operator_agent.stop --folder data/sales-week

It works from another window while the agents are running. Nothing new is written or sent after it. A send that is
already halfway is finished, so nobody has to guess whether it arrived. Only --resume lets the agents go on.
"""

import argparse
import sys
import time
from pathlib import Path

from .defaults import value
from .store import Store


def database(folder: Path) -> Path | None:
    """The newest run in the folder. A sales week has one database, and Sim Hours has one for each run."""
    found = [p for p in folder.glob("*.sqlite") if p.name != "market.sqlite"]
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def stop(store: Store, wait: float | None = None) -> bool:
    """Returns False if a send is still halfway after the wait."""
    store.set_kill_switch(True)
    until = time.monotonic() + (value("stop_wait_seconds") if wait is None else wait)
    while store.db.execute("SELECT 1 FROM outbox WHERE status = 'sending'").fetchone():
        if time.monotonic() > until:
            return False
        time.sleep(0.05)
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--folder", type=Path, default=Path("data/runs"), help="where the run keeps its database")
    parser.add_argument("--resume", action="store_true", help="let the agents go on")
    args = parser.parse_args()
    path = database(args.folder)
    if path is None:
        print(f"There is no run in {args.folder}.")
        return 1
    store = Store(path)
    if args.resume:
        store.set_kill_switch(False)
        print(f"The agents in {path.name} may go on. Start the program again with the same command as before.")
    elif stop(store):
        print(f"Stopped {path.name}. Nothing more goes out. To go on: python -m operator_agent.stop --folder {args.folder} --resume")
    else:
        print(f"Stopped {path.name}. One send was halfway and has no answer yet. It is checked after you resume.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
