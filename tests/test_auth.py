import unittest

import src.database as db
from tests.base import DBTempCase


class TestAuth(DBTempCase):
    def test_register_and_verify(self):
        uid = db.create_user("Alice", "alice@test.com", "secret123")
        self.assertGreater(uid, 0)
        user = db.verify_user("alice@test.com", "secret123")
        self.assertIsNotNone(user)
        self.assertEqual(user["id"], uid)
        self.assertEqual(user["plan"], "free")

    def test_wrong_password(self):
        db.create_user("Alice", "alice@test.com", "secret123")
        self.assertIsNone(db.verify_user("alice@test.com", "wrong"))

    def test_duplicate_email(self):
        db.create_user("Alice", "alice@test.com", "secret123")
        with self.assertRaises(ValueError):
            db.create_user("Bob", "alice@test.com", "otherpass")

    def test_invalid_email(self):
        with self.assertRaises(ValueError):
            db.create_user("Alice", "not-an-email", "secret123")

    def test_short_password(self):
        with self.assertRaises(ValueError):
            db.create_user("Alice", "alice@test.com", "123")

    def test_password_not_stored_plain(self):
        db.create_user("Alice", "alice@test.com", "secret123")
        with db.connect() as conn:
            row = conn.execute(
                "SELECT password_hash, password_salt FROM users "
                "WHERE email = 'alice@test.com'"
            ).fetchone()
        self.assertNotEqual(row["password_hash"], "secret123")
        self.assertGreaterEqual(len(row["password_salt"]), 16)


if __name__ == "__main__":
    unittest.main()