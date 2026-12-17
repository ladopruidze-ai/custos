import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .sanitize import sanitize


def default_db_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "Custos" / "custos.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class CustosDB:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = Path(db_path) if db_path else default_db_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.execute("PRAGMA synchronous=NORMAL;")
        self.conn.execute("PRAGMA foreign_keys=ON;")
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shell TEXT NOT NULL,
                cwd TEXT NOT NULL,
                started_at_utc TEXT NOT NULL,
                ended_at_utc TEXT,
                exit_code INTEGER
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                timestamp_utc TEXT NOT NULL,
                direction TEXT NOT NULL CHECK(direction IN ('in', 'out')),
                raw_data TEXT NOT NULL,
                clean_data TEXT NOT NULL,
                FOREIGN KEY(session_id) REFERENCES sessions(id) ON DELETE CASCADE
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS events_fts USING fts5(
                clean_data,
                content='events',
                content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS events_ai AFTER INSERT ON events BEGIN
                INSERT INTO events_fts(rowid, clean_data) VALUES (new.id, new.clean_data);
            END;

            CREATE TRIGGER IF NOT EXISTS events_ad AFTER DELETE ON events BEGIN
                INSERT INTO events_fts(events_fts, rowid, clean_data)
                VALUES('delete', old.id, old.clean_data);
            END;
            """
        )
        self.conn.commit()

    def start_session(self, shell: str, cwd: str, started_at: Optional[str] = None) -> int:
        ts = started_at or utc_now_iso()
        cur = self.conn.execute(
            "INSERT INTO sessions(shell, cwd, started_at_utc) VALUES (?, ?, ?)",
            (shell, cwd, ts),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def end_session(self, session_id: int, exit_code: Optional[int] = None, ended_at: Optional[str] = None) -> None:
        ts = ended_at or utc_now_iso()
        self.conn.execute(
            "UPDATE sessions SET ended_at_utc = ?, exit_code = ? WHERE id = ?",
            (ts, exit_code, session_id),
        )
        self.conn.commit()

    def add_event(
        self,
        session_id: int,
        direction: str,
        raw_data: str,
        timestamp_utc: Optional[str] = None,
    ) -> int:
        ts = timestamp_utc or utc_now_iso()
        clean = sanitize(raw_data)
        cur = self.conn.execute(
            """
            INSERT INTO events(session_id, timestamp_utc, direction, raw_data, clean_data)
            VALUES (?, ?, ?, ?, ?)
            """,
            (session_id, ts, direction, raw_data, clean),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def list_sessions(self, limit: int = 20):
        return self.conn.execute(
            """
            SELECT s.*, COUNT(e.id) AS event_count
            FROM sessions s
            LEFT JOIN events e ON e.session_id = s.id
            GROUP BY s.id
            ORDER BY s.id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    def get_last_session_id(self) -> Optional[int]:
        row = self.conn.execute("SELECT id FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
        return int(row["id"]) if row else None

    def get_session(self, session_id: int):
        return self.conn.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()

    def get_session_events(self, session_id: int, grep: Optional[str] = None):
        if grep:
            return self.conn.execute(
                """
                SELECT * FROM events
                WHERE session_id = ? AND lower(clean_data) LIKE ?
                ORDER BY id ASC
                """,
                (session_id, f"%{grep.lower()}%"),
            ).fetchall()
        return self.conn.execute(
            "SELECT * FROM events WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()

    def get_sessions_by_date(self, date_yyyy_mm_dd: str):
        return self.conn.execute(
            "SELECT * FROM sessions WHERE started_at_utc LIKE ? ORDER BY id ASC",
            (f"{date_yyyy_mm_dd}%",),
        ).fetchall()

    def search(self, query: str, date_filter: Optional[str] = None, limit: int = 50):
        sql = """
            SELECT e.id, e.session_id, e.timestamp_utc, e.direction, e.clean_data, s.shell, s.cwd
            FROM events_fts f
            JOIN events e ON e.id = f.rowid
            JOIN sessions s ON s.id = e.session_id
            WHERE events_fts MATCH ?
        """
        params = [query]
        if date_filter:
            sql += " AND e.timestamp_utc LIKE ?"
            params.append(f"{date_filter}%")
        sql += " ORDER BY e.id DESC LIMIT ?"
        params.append(limit)
        return self.conn.execute(sql, params).fetchall()

    def close(self) -> None:
        self.conn.close()
