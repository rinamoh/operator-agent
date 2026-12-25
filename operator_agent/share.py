"""Packs finished Sim Hours runs so they can be shared. Run with: python -m operator_agent.share runs.zip

Each database is copied, and the run's secrets are taken out of the copy.
"""

import json
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

from .samples import without_secrets


def share(folder: Path, target: Path) -> list[str]:
    names = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work, zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as pack:
        for path in sorted(folder.glob("*.sqlite")):
            clean = Path(work) / path.name
            source, copy = sqlite3.connect(path), sqlite3.connect(clean)
            source.backup(copy)
            source.close()
            for row in copy.execute("SELECT state FROM checkpoint WHERE step_name = 'session'").fetchall():
                copy.execute("UPDATE checkpoint SET state = ? WHERE step_name = 'session'",
                             (json.dumps(without_secrets(json.loads(row[0]))),))
            copy.commit()
            copy.execute("PRAGMA journal_mode = DELETE")
            copy.execute("VACUUM")  # otherwise the old text stays in the file's free space
            copy.close()
            pack.write(clean, path.name)
            names.append(path.name)
        for path in sorted(folder.glob("*.calls.jsonl")):
            pack.write(path, path.name)
            names.append(path.name)
    return names


if __name__ == "__main__":
    for name in share(Path("data/runs"), Path(sys.argv[1])):
        print(name)
