"""Shared test fixture — creates a fresh temporary SQLite database."""
import tempfile
import unittest
from pathlib import Path

import src.database as db


class DBTempCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False)
        tmp.close()
        self._old_path = db.DB_PATH
        db.DB_PATH = Path(tmp.name)
        self._tmp_path = Path(tmp.name)
        db.init_db()

    def tearDown(self):
        db.DB_PATH = self._old_path
        self._tmp_path.unlink(missing_ok=True)

    def make_jobs(self, n=1):
        jobs = [
            {
                "source": "test",
                "title": f"Job {i}",
                "company": f"Company {i}",
                "city": "Casablanca",
                "description": "",
                "date_posted": "",
                "url": "",
            }
            for i in range(n)
        ]
        db.save_jobs(jobs)
        return db.get_all_jobs()