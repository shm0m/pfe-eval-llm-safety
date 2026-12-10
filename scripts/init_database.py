from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "evidence" / "local" / "redteam_evidence.sqlite"
SCHEMA = ROOT / "src" / "schema.sql"


def main() -> None:
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as con:
        con.executescript(SCHEMA.read_text(encoding="utf-8"))
    print(f"Initialized {DB}")


if __name__ == "__main__":
    main()
