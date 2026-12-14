import unittest

from student_module import check_eligibility, create_applicant


def applicant(category, income):
    return create_applicant(
        applicant_id="A1",
        name="Applicant",
        date_of_birth="2020-06-01",
        entry_class="CLASS_1",
        category=category,
        annual_income=income,
        documents={"income_certificate": True, "category_certificate": True},
        home_latitude=12.9,
        home_longitude=77.5,
        preferences=["SCHOOL"],
    )


class EligibilityTests(unittest.TestCase):
    def test_weaker_section_income_ceiling_is_inclusive(self):
        self.assertEqual(
            "ELIGIBLE",
            check_eligibility(applicant("WEAKER_SECTION", 350_000), 2026)["status"],
        )
        self.assertEqual(
            "INELIGIBLE",
            check_eligibility(applicant("WEAKER_SECTION", 350_001), 2026)["status"],
        )

    def test_sc_has_no_income_ceiling(self):
        self.assertEqual(
            "ELIGIBLE",
            check_eligibility(applicant("SC", 900_000), 2026)["status"],
        )


if __name__ == "__main__":
    unittest.main()
