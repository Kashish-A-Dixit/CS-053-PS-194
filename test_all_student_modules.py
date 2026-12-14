import unittest
from pathlib import Path

from rte_engine.interfaces import ReferenceSchoolAdapter, ReferenceStudentAdapter
from rte_engine.models import ApplicantStatus
from student_module import (
    calculate_seat_matrix,
    check_eligibility,
    create_applicant,
)


class StudentAndSchoolModuleTests(unittest.TestCase):
    def test_exact_age_and_income_boundary_are_eligible(self):
        applicant = create_applicant(
            applicant_id="A1",
            name="Applicant",
            date_of_birth="2020-06-01",
            entry_class="CLASS_1",
            category="WEAKER_SECTION",
            annual_income=350_000,
            documents={"income_certificate": True, "category_certificate": True},
            home_latitude=12.9,
            home_longitude=77.5,
            preferences=["SCHOOL"],
        )
        result = check_eligibility(applicant, 2026)
        self.assertEqual("ELIGIBLE", result["status"])
        self.assertEqual(6, result["age"])

    def test_disadvantaged_applicant_has_no_income_ceiling(self):
        applicant = create_applicant(
            applicant_id="A2",
            name="Applicant",
            date_of_birth="2020-01-01",
            entry_class="CLASS_1",
            category="SC",
            annual_income=900_000,
            documents={"category_certificate": True},
            home_latitude=12.9,
            home_longitude=77.5,
            preferences=["SCHOOL"],
        )
        self.assertEqual("ELIGIBLE", check_eligibility(applicant, 2026)["status"])

    def test_intake_30_rounds_quota_up_and_categories_down(self):
        matrix = calculate_seat_matrix(
            {"school_id": "SCHOOL", "entry_class": "CLASS_1", "total_intake": 30}
        )
        self.assertEqual((8, 2, 0, 6), (
            matrix["reserved_seats"],
            matrix["sc_quota"],
            matrix["st_quota"],
            matrix["other_rte_quota"],
        ))

    def test_csv_adapter_keeps_earliest_duplicate_aadhaar(self):
        root = Path(__file__).parent
        schools = ReferenceSchoolAdapter.from_csv(root / "schools.csv")
        applicants = ReferenceStudentAdapter.from_csv(
            root / "applicants.csv",
            academic_year=2026,
            schools=schools.get_schools(),
        ).get_applicants(schools.get_schools())
        self.assertTrue(applicants["APP-001"].is_eligible)
        self.assertEqual(
            ApplicantStatus.REJECTED_DUPLICATE,
            applicants["APP-011"].status,
        )


if __name__ == "__main__":
    unittest.main()
