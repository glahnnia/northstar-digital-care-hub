"""Final read-only connection and database-integrity acceptance checks."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from contextlib import closing

import dashboard_data


class ConnectionLifecycleTests(unittest.TestCase):
    def test_dashboard_readers_close_connections(self):
        original = dashboard_data.connect
        instances = []
        class Tracked:
            def __init__(self, con):
                self._con = con
                self.closed = False
            def close(self):
                self.closed = True
                return self._con.close()
            def __getattr__(self, name):
                return getattr(self._con, name)
        def track(*args, **kwargs):
            item = Tracked(original(*args, **kwargs))
            instances.append(item)
            return item
        with patch.object(dashboard_data, "connect", side_effect=track):
            dashboard_data.overview()
            dashboard_data.location_names()
            dashboard_data.referral_detail(1)
            dashboard_data.breakdowns()
        self.assertGreaterEqual(len(instances), 4)
        self.assertTrue(all(c.closed for c in instances))

    def test_bundled_sqlite_integrity_and_read_only_access(self):
        path = dashboard_data.DEFAULT_DB
        with closing(sqlite3.connect(f"file:{path.resolve().as_posix()}?mode=ro", uri=True)) as con:
            self.assertEqual(con.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(con.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(con.execute("SELECT COUNT(*) FROM referrals").fetchone()[0], 3000)
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("UPDATE referrals SET current_status='Closed' WHERE referral_id=1")

if __name__ == "__main__":
    unittest.main()
