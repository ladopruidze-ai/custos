import tempfile
import unittest
from pathlib import Path

from custos.db import CustosDB
from custos.sanitize import clean_ansi, redact_secrets, sanitize
from custos.cli import main as cli_main


class TestCustosV01(unittest.TestCase):
    def test_sanitize_ansi_and_secret(self):
        raw = "\x1b[32mOK\x1b[0m API_KEY=sk-test1234567890abcdef1234567890\r\n"
        self.assertEqual(clean_ansi("\x1b[31mERR\x1b[0m\r\n"), "ERR\n")
        cleaned = sanitize(raw)
        self.assertNotIn("\x1b", cleaned)
        self.assertNotIn("sk-test1234567890abcdef1234567890", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_db_wal_fts_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "test.db"
            db = CustosDB(db_path)
            sid = db.start_session("powershell", r"D:\Custos", started_at="2026-12-17T12:00:00.000Z")
            db.add_event(sid, "in", "python run.py", timestamp_utc="2026-12-17T12:00:01.000Z")
            db.add_event(
                sid,
                "out",
                "\x1b[31mERROR:\x1b[0m token sk-test1234567890abcdef1234567890 failed",
                timestamp_utc="2026-12-17T12:00:02.000Z",
            )
            db.end_session(sid, exit_code=1, ended_at="2026-12-17T12:00:05.000Z")

            hits = db.search("ERROR", date_filter="2026-12-17")
            self.assertEqual(len(hits), 1)
            self.assertIn("[REDACTED]", hits[0]["clean_data"])
            self.assertNotIn("\x1b", hits[0]["clean_data"])
            db.close()

            rc = cli_main(["--db", str(db_path), "export", "--last"])
            self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
