import unittest

from student_module import create_applicant, create_school


class StudentModuleTests(unittest.TestCase):
    def test_applicant_preserves_date_and_preference_order(self):
        applicant = create_applicant(
            applicant_id="A1",
            name=" Applicant ",
            date_of_birth="2020-06-01",
            entry_class="CLASS_1",
            category="WEAKER_SECTION",
            annual_income=350_000,
            documents={"income_certificate": True},
            home_latitude=12.9,
            home_longitude=77.5,
            preferences=["S2", "S1"],
        )
        self.assertEqual("Applicant", applicant["name"])
        self.assertEqual(["S2", "S1"], applicant["preferences"])

    def test_school_record_rejects_nonpositive_intake(self):
        with self.assertRaises(ValueError):
            create_school("S1", "School", "LKG", 0, 12.9, 77.5, "Ward-1")


if __name__ == "__main__":
    unittest.main()
