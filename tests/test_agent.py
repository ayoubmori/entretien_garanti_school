import unittest

import src.database as db
from src.agent import apply_to_job, can_apply
from tests.base import DBTempCase


class TestAgent(DBTempCase):
    def _one_user(self, plan="free"):
        uid = db.create_user("Alice", "alice@test.com", "secret123")
        if plan != "free":
            db.update_user_plan(uid, plan)
        return uid

    def test_interview_stops_agent(self):
        uid = self._one_user()
        jobs = self.make_jobs(3)
        apply_to_job(uid, jobs[0], 0.8, "letter", status="envoyee")
        apps = db.get_applications(uid)
        db.update_application_status(uid, apps[0]["id"], "entretien")

        ok, _ = can_apply(uid)
        self.assertFalse(ok)
        with self.assertRaises(ValueError):
            apply_to_job(uid, jobs[1], 0.7, "letter 2")

    def test_stopping_rule_persists_after_status_change(self):
        """Changing the interview status away must NOT re-enable the agent."""
        uid = self._one_user()
        jobs = self.make_jobs(2)
        apply_to_job(uid, jobs[0], 0.8, "l")
        app_id = db.get_applications(uid)[0]["id"]
        db.update_application_status(uid, app_id, "entretien")
        # Change back to 'refus'
        db.update_application_status(uid, app_id, "refus")
        # Still blocked, because the flag is persistent
        self.assertFalse(can_apply(uid)[0])
        with self.assertRaises(ValueError):
            apply_to_job(uid, jobs[1], 0.7, "l2")

    def test_reset_agent_re_enables(self):
        uid = self._one_user()
        jobs = self.make_jobs(2)
        apply_to_job(uid, jobs[0], 0.8, "l")
        db.update_application_status(
            uid, db.get_applications(uid)[0]["id"], "entretien"
        )
        db.reset_agent(uid)
        self.assertTrue(can_apply(uid)[0])

    def test_two_users_independent_stop(self):
        uid1 = self._one_user("free")
        uid2 = db.create_user("Bob", "bob@test.com", "secret123")
        jobs = self.make_jobs(2)

        apply_to_job(uid1, jobs[0], 0.8, "l")
        db.update_application_status(
            uid1, db.get_applications(uid1)[0]["id"], "entretien"
        )

        self.assertFalse(can_apply(uid1)[0])
        self.assertTrue(can_apply(uid2)[0])
        # User 2 can still apply
        apply_to_job(uid2, jobs[1], 0.7, "l2")

    def test_plan_limit_free(self):
        uid = self._one_user("free")  # max 5
        jobs = self.make_jobs(6)
        for i in range(5):
            apply_to_job(uid, jobs[i], 0.5, f"l{i}")
        self.assertEqual(db.count_applications(uid), 5)
        with self.assertRaises(ValueError):
            apply_to_job(uid, jobs[5], 0.5, "overflow")

    def test_plan_limit_pro(self):
        uid = self._one_user("pro")  # max 20
        jobs = self.make_jobs(3)
        apply_to_job(uid, jobs[0], 0.5, "l")
        self.assertEqual(db.count_applications(uid), 1)

    def test_duplicate_application_rejected(self):
        uid = self._one_user()
        jobs = self.make_jobs(1)
        apply_to_job(uid, jobs[0], 0.5, "l")
        with self.assertRaises(ValueError):
            apply_to_job(uid, jobs[0], 0.5, "l")

    def test_invalid_status_rejected(self):
        uid = self._one_user()
        jobs = self.make_jobs(1)
        apply_to_job(uid, jobs[0], 0.5, "l")
        app_id = db.get_applications(uid)[0]["id"]
        with self.assertRaises(ValueError):
            db.update_application_status(uid, app_id, "made_up_status")


if __name__ == "__main__":
    unittest.main()