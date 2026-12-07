"""Make a safe copy of the NeuroLearn database, and keep only the newest copies.

    python tools/backup_db.py            (keeps the newest 14 copies)
    python tools/backup_db.py --keep 30

Safe to run while the app is in use: SQLite's own backup feature copies a consistent snapshot.
Copies go to the "backups" folder next to the database (or BACKUP_DIR from .env). They contain
students' personal data: keep them on the same protected server, or on an encrypted drive.
Run it once a day (PythonAnywhere: Tasks tab; Windows: Task Scheduler; Linux: cron).
"""
import argparse
import os
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent.parent


def backup(db_path, backup_dir, keep):
    db_path, backup_dir = Path(db_path), Path(backup_dir)
    if not db_path.exists():
        raise FileNotFoundError(f"No database found at {db_path}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    target = backup_dir / f"neurolearn-{datetime.now():%Y%m%d-%H%M%S}.db"
    with sqlite3.connect(db_path) as source, sqlite3.connect(target) as copy:
        source.backup(copy)
    with sqlite3.connect(target) as copy:
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError(f"The copy {target.name} failed its check. The original is unchanged.")
    copies = sorted(backup_dir.glob("neurolearn-*.db"))
    for old in copies[:-keep]:
        old.unlink()
    return target


def main(argv=None):
    load_dotenv(APP_DIR / ".env")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--keep", type=int, default=14, help="how many copies to keep (default 14)")
    args = parser.parse_args(argv)
    if args.keep < 1:
        parser.error("--keep must be 1 or more")
    db_path = APP_DIR / os.getenv("DATABASE_PATH", "neurolearn.db")   # a full path in .env is used as it is
    backup_dir = APP_DIR / os.getenv("BACKUP_DIR", db_path.parent / "backups")
    target = backup(db_path, backup_dir, args.keep)
    print(f"Backup saved: {target}")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, RuntimeError, sqlite3.Error) as error:
        print(f"Backup failed: {error}", file=sys.stderr)
        sys.exit(1)
