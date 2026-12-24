import tempfile
import unittest
from pathlib import Path

from src.cv_parser import parse_cv


class TestCvParser(unittest.TestCase):
    """Tests for line-level parsing (existing behavior)."""

    def test_parse_simple_txt(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(
                "Ayoub Benali\n"
                "ayoub@test.com\n"
                "+212 6 12 34 56 78\n"
                "Casablanca\n"
                "Compétences : Python, SQL, Power BI\n"
                "Langues : Français, Anglais, Arabe\n"
            )
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(p["full_name"], "Ayoub Benali")
            self.assertEqual(p["email"], "ayoub@test.com")
            self.assertEqual(p["city"], "Casablanca")
            self.assertIn("python", p["skills"])
            self.assertIn("sql", p["skills"])
            self.assertIn("power bi", p["skills"])
            self.assertIn("Français", p["languages"])
            self.assertIn("Arabe", p["languages"])
            self.assertEqual(p["experiences"], [])
            self.assertEqual(p["education"], [])
        finally:
            path.unlink(missing_ok=True)

    def test_parse_experience_section(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(
                "Sara Idrissi\n"
                "sara@test.com\n"
                "Expérience professionnelle\n"
                "Stage Data Analyst - ABC Corp - 2023\n"
                "Formation\n"
                "Master Data Science - Université X\n"
            )
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(len(p["experiences"]), 1)
            self.assertIn("ABC Corp", p["experiences"][0]["raw"])
            self.assertEqual(len(p["education"]), 1)
            self.assertIn("Master", p["education"][0]["raw"])
        finally:
            path.unlink(missing_ok=True)

    def test_empty_cv_no_crash(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("")
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(p["skills"], [])
            self.assertEqual(p["languages"], [])
            self.assertEqual(p["experiences"], [])
            self.assertEqual(p["education"], [])
        finally:
            path.unlink(missing_ok=True)


class TestCvParserGrouping(unittest.TestCase):
    """Tests for record grouping — anonymized fixture."""

    FIXTURE = (
        "Jane Doe\n"
        "jane@example.com\n"
        "+212 6 00 00 00 00\n"
        "Experience\n"
        "AcmeCorp, Data Analyst\n"
        "\u2022Collected and cleaned customer survey data using Python.\n"
        "01/2024 \u2013 06/2024\n"
        "\u2022Built dashboards in Power BI to monitor weekly KPIs.\n"
        "\u2022Wrote SQL queries to extract data from the data warehouse and\n"
        "validate results with business stakeholders.\n"
        "BetaInc, Software Intern\n"
        "\u2022Developed a REST API for device control.\n"
        "07/2023 \u2013 12/2023\n"
        "\u2022Implemented automated tests for backend services.\n"
        "GammaCo, Data Engineer Intern\n"
        "\u2022Built ETL pipelines with Python and Airflow.\n"
        "01/2023 \u2013 06/2023\n"
        "\u2022Optimized SQL queries for reporting.\n"
        "DeltaGroup, Event Volunteer\n"
        "\u2022Coordinated registration desk during a tech conference.\n"
        "03/2022 \u2013 06/2022\n"
        "\u2022Assisted speakers and attendees during sessions.\n"
        "Projects\n"
        "TestProject\n"
        "\u2022A project that should not appear in experiences.\n"
        "Education\n"
        "Master's Degree in Data Science,\n"
        "Example University\n"
        "2023 \u2013 Present\n"
        "Licence in Computer Science,\n"
        "Example University\n"
        "2020 \u2013 2023\n"
        "DUT in Statistics and Business Intelligence,\n"
        "Example School\n"
        "2018 \u2013 2020\n"
        "Technical Skills\n"
        "Python, SQL, Power BI\n"
    )

    def _parse(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(self.FIXTURE)
            path = Path(f.name)
        try:
            return parse_cv(path)
        finally:
            path.unlink(missing_ok=True)

    def test_four_experiences(self):
        p = self._parse()
        self.assertEqual(len(p["experiences"]), 4)

    def test_companies_detected(self):
        p = self._parse()
        names = {e["company"] for e in p["experiences"]}
        self.assertIn("AcmeCorp", names)
        self.assertIn("BetaInc", names)
        self.assertIn("GammaCo", names)
        self.assertIn("DeltaGroup", names)

    def test_dates_attached_to_correct_records(self):
        p = self._parse()
        by_company = {e["company"]: e for e in p["experiences"]}
        self.assertIn("2024", by_company["AcmeCorp"]["dates"])
        self.assertIn("2023", by_company["BetaInc"]["dates"])
        self.assertIn("2023", by_company["GammaCo"]["dates"])
        self.assertIn("2022", by_company["DeltaGroup"]["dates"])

    def test_wrapped_bullet_joined(self):
        p = self._parse()
        acme = next(e for e in p["experiences"] if e["company"] == "AcmeCorp")
        joined = " ".join(acme["description"])
        self.assertIn("validate results with business stakeholders", joined)
        # Ensure it is part of the "Wrote SQL queries" bullet, not a new one
        for b in acme["description"]:
            if "Wrote SQL queries" in b:
                self.assertIn("validate results", b)

    def test_projects_not_in_experiences(self):
        p = self._parse()
        for e in p["experiences"]:
            self.assertNotIn("TestProject", e["raw"])
        self.assertEqual(len(p["experiences"]), 4)

    def test_three_education_records(self):
        p = self._parse()
        self.assertEqual(len(p["education"]), 3)

    def test_education_degrees_present(self):
        p = self._parse()
        degrees = " ".join(e["degree"] for e in p["education"]).lower()
        self.assertIn("master", degrees)
        self.assertIn("licence", degrees)
        self.assertIn("dut", degrees)

    def test_education_institutions_separated(self):
        p = self._parse()
        master = next(
            e for e in p["education"] if "master" in e["degree"].lower()
        )
        self.assertIn("Example University", master["institution"])
        self.assertNotIn("Example University", master["degree"])

    def test_empty_sections_no_crash(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("Jane Doe\nExperience\n\nEducation\n\n")
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(p["experiences"], [])
            self.assertEqual(p["education"], [])
        finally:
            path.unlink(missing_ok=True)

    def test_no_heading_no_crash(self):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("Some random text without headings.\nPython SQL.\n")
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(p["experiences"], [])
            self.assertEqual(p["education"], [])
            self.assertIn("python", p["skills"])
            self.assertIn("sql", p["skills"])
        finally:
            path.unlink(missing_ok=True)


    def test_inline_date_in_education(self):
        """A degree line that carries its date inline (common in dense CVs)."""
        text = (
            "Jane Doe\n"
            "Education\n"
            "DUT in Statistics, Example School 2018 \u2013 2020\n"
            "Master in Data Science,\n"
            "Example University\n"
            "2022 \u2013 Present\n"
        )
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write(text)
            path = Path(f.name)
        try:
            p = parse_cv(path)
            self.assertEqual(len(p["education"]), 2)
            dut = p["education"][0]
            self.assertIn("DUT", dut["degree"])
            self.assertIn("2018", dut["dates"])
            self.assertIn("2020", dut["dates"])
            master = p["education"][1]
            self.assertIn("Master", master["degree"])
            self.assertIn("2022", master["dates"])
        finally:
            path.unlink(missing_ok=True)    


if __name__ == "__main__":
    unittest.main()