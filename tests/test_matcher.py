import unittest

from src.matcher import compare_cv_and_job, rank_jobs


class TestMatcher(unittest.TestCase):
    def _profile(self):
        return {
            "skills": ["python", "sql", "power bi"],
            "cv_text": "Data analyst with python sql power bi experience",
            "target_city": "Casablanca",
        }

    def test_relevant_beats_unrelated(self):
        profile = self._profile()
        jobs = [
            {
                "title": "Data Analyst",
                "company": "X",
                "city": "Casablanca",
                "description": "Python SQL Power BI",
            },
            {
                "title": "Java Developer",
                "company": "Y",
                "city": "Tanger",
                "description": "Java Spring React",
            },
        ]
        ranked = rank_jobs(profile, jobs, limit=10)
        self.assertEqual(ranked[0]["title"], "Data Analyst")
        self.assertGreater(ranked[0]["score"], ranked[1]["score"])

    def test_no_skills_in_job_does_not_force_zero(self):
        profile = self._profile()
        job = {
            "title": "Data Analyst",
            "company": "X",
            "city": "Casablanca",
            "description": "Analyse de données clients, reporting, "
                           "tableaux de bord, indicateurs métier.",
        }
        result = compare_cv_and_job(profile, job, [job["description"]])
        # With no recognizable skills, the remaining 0.30 / 0.15 weights
        # are renormalized: 0.30/0.45 ≈ 0.667 and 0.15/0.45 ≈ 0.333.
        self.assertGreater(result["score"], 0.2)
        self.assertEqual(result["city_bonus"], 1.0)
        self.assertEqual(result["skill_score"], 0.0)
        # Regression: verify the exact renormalized formula.
        expected = round(
            (0.30 / 0.45) * result["cosine_score"]
            + (0.15 / 0.45) * result["city_bonus"],
            3,
        )
        self.assertAlmostEqual(result["score"], expected, places=3)

    def test_empty_profile_no_crash(self):
        job = {"title": "T", "company": "C", "city": "", "description": ""}
        result = compare_cv_and_job(
            {"skills": [], "cv_text": "", "target_city": ""}, job, [""]
        )
        self.assertEqual(result["score"], 0.0)


if __name__ == "__main__":
    unittest.main()