"""Pilot readiness: database backups, self-hosted webcam files, and the production entry points."""
import sqlite3
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR / "tools"))
import backup_db  # noqa: E402


def make_db(path, rows=3):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE t (n INTEGER)")
        db.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(rows)])


def test_backup_copies_the_data(tmp_path):
    make_db(tmp_path / "live.db")
    copy = backup_db.backup(tmp_path / "live.db", tmp_path / "backups", keep=5)
    with sqlite3.connect(copy) as db:
        assert db.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 3


def test_backup_keeps_only_the_newest_copies(tmp_path):
    make_db(tmp_path / "live.db")
    folder = tmp_path / "backups"
    folder.mkdir()
    for day in range(1, 6):
        (folder / f"neurolearn-2026010{day}-000000.db").write_bytes(b"old")
    backup_db.backup(tmp_path / "live.db", folder, keep=3)
    names = sorted(p.name for p in folder.glob("*.db"))
    assert len(names) == 3 and "neurolearn-20260101-000000.db" not in names


def test_backup_with_no_database_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_db.backup(tmp_path / "missing.db", tmp_path / "backups", keep=3)


def test_backup_command_uses_the_settings(tmp_path, monkeypatch, capsys):
    make_db(tmp_path / "live.db")
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "live.db"))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "copies"))
    backup_db.main(["--keep", "2"])
    assert "Backup saved" in capsys.readouterr().out and len(list((tmp_path / "copies").glob("*.db"))) == 1
    with pytest.raises(SystemExit):
        backup_db.main(["--keep", "0"])


def test_webcam_files_come_from_our_own_server(client):
    script = (APP_DIR / "static/js/emotion_detector.js").read_text(encoding="utf-8")
    lesson = (APP_DIR / "templates/learn.html").read_text(encoding="utf-8")
    assert "cdn.jsdelivr.net/npm/@vladmandic" not in script + lesson
    for name in ("face-api.min.js", "model/tiny_face_detector_model.bin", "model/face_expression_model.bin",
                 "model/face_landmark_68_tiny_model-weights_manifest.json"):
        assert client.get(f"/static/vendor/face-api/{name}").status_code == 200


def test_hosting_entry_point_loads_the_app():
    import wsgi
    assert wsgi.application.name == "app"
