"""Integration contracts for Kashish (Student Module) and Jon (School Module).

Leon's Lottery Module depends only on `SchoolModuleProtocol` and `StudentModuleProtocol`
(and the shared dataclasses in `models.py`). Reference CSV/in-memory adapters are
included here so Leon's module can run and be verified standalone prior to final
team integration.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Protocol, Sequence

from student_module import (
    calculate_seat_matrix,
    check_eligibility,
    create_applicant,
    create_school,
)
from student_module.distance import calculate_distance

from .models import (
    ApplicantRecord,
    ApplicantStatus,
    EntryClass,
    SchoolRecord,
    SeatBucket,
    SeatMatrix,
)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute straight-line great-circle distance in kilometers."""
    return calculate_distance(lat1, lon1, lat2, lon2)


class SchoolModuleProtocol(Protocol):
    """Contract expected from Jon's School Module."""

    def get_schools(self) -> dict[str, SchoolRecord]:
        ...

    def build_seat_matrices(self) -> dict[str, SeatMatrix]:
        ...


class StudentModuleProtocol(Protocol):
    """Contract expected from Kashish's Student Module."""

    def get_applicants(
        self, schools: dict[str, SchoolRecord]
    ) -> dict[str, ApplicantRecord]:
        ...


class ReferenceSchoolAdapter:
    """Reference adapter implementing Jon's School Module contract for standalone runs."""

    def __init__(self, schools: Sequence[SchoolRecord]) -> None:
        self._schools: dict[str, SchoolRecord] = {}
        for school in schools:
            if not school.school_id.strip():
                raise ValueError("School ID cannot be empty")
            if school.school_id in self._schools:
                raise ValueError(f"Duplicate school ID {school.school_id!r}")
            self._schools[school.school_id] = school

    @classmethod
    def from_csv(cls, path: str | Path) -> "ReferenceSchoolAdapter":
        schools: list[SchoolRecord] = []
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                details = create_school(
                    school_id=row["school_id"].strip(),
                    name=row["name"].strip(),
                    entry_class=EntryClass.parse(row["entry_class"]).value,
                    total_intake=int(row["total_intake"]),
                    latitude=float(row.get("latitude") or 0.0),
                    longitude=float(row.get("longitude") or 0.0),
                    neighbourhood_ward=row["ward"].strip(),
                )
                schools.append(
                    SchoolRecord(
                        school_id=details["school_id"],
                        name=details["name"],
                        entry_class=EntryClass.parse(details["entry_class"]),
                        total_intake=details["total_intake"],
                        ward=details["neighbourhood_ward"],
                        latitude=details["latitude"],
                        longitude=details["longitude"],
                    )
                )
        return cls(schools)

    def get_schools(self) -> dict[str, SchoolRecord]:
        return dict(self._schools)

    def build_seat_matrices(self) -> dict[str, SeatMatrix]:
        return {
            sid: compute_seat_matrix(school)
            for sid, school in sorted(self._schools.items())
        }


def compute_seat_matrix(school: SchoolRecord) -> SeatMatrix:
    """Compute BR-01 25% reserved seat matrix for a school."""
    calculated = calculate_seat_matrix(
        {
            "school_id": school.school_id,
            "entry_class": school.entry_class.value,
            "total_intake": school.total_intake,
        }
    )
    intake = calculated["total_intake"]
    initial = {
        SeatBucket.SC: calculated["sc_quota"],
        SeatBucket.ST: calculated["st_quota"],
        SeatBucket.GENERAL_RTE: calculated["other_rte_quota"],
    }
    return SeatMatrix(
        school_id=school.school_id,
        entry_class=school.entry_class,
        total_intake=intake,
        total_reserved=calculated["reserved_seats"],
        initial_quota=dict(initial),
        available=dict(initial),
        filled={SeatBucket.SC: 0, SeatBucket.ST: 0, SeatBucket.GENERAL_RTE: 0},
    )


class ReferenceStudentAdapter:
    """Reference adapter implementing Kashish's Student Module contract for standalone runs."""

    def __init__(
        self,
        applicants: Sequence[ApplicantRecord],
    ) -> None:
        self._applicants: dict[str, ApplicantRecord] = {}
        for applicant in applicants:
            if applicant.applicant_id in self._applicants:
                raise ValueError(f"Duplicate applicant ID {applicant.applicant_id!r}")
            self._applicants[applicant.applicant_id] = applicant

    @classmethod
    def from_csv(
        cls,
        path: str | Path,
        academic_year: int = 2026,
        schools: dict[str, SchoolRecord] | None = None,
    ) -> "ReferenceStudentAdapter":
        raw_rows: list[dict[str, str]] = []
        with open(path, newline="", encoding="utf-8") as handle:
            raw_rows = list(csv.DictReader(handle))

        # Sort by application timestamp (then row order) so BR-12 keeps earliest Aadhaar
        indexed_rows = list(enumerate(raw_rows))
        indexed_rows.sort(
            key=lambda item: (
                not bool((item[1].get("applied_at") or "").strip()),
                (item[1].get("applied_at") or "").strip(),
                item[0],
            )
        )

        seen_aadhaar: set[str] = set()
        seen_applicant_ids: set[str] = set()
        applicants: list[ApplicantRecord] = []

        for _, row in indexed_rows:
            app_id = row["applicant_id"].strip()
            aadhaar = row["aadhaar_hash"].strip()
            if not app_id or not aadhaar:
                raise ValueError("Applicant ID and Aadhaar hash must not be empty")
            if app_id in seen_applicant_ids:
                raise ValueError(f"Duplicate applicant ID {app_id!r}")
            seen_applicant_ids.add(app_id)
            entry_class = EntryClass.parse(row["entry_class"])
            category = row["category"].strip().upper()
            income = int(row["annual_income"])
            if income < 0:
                raise ValueError(f"Applicant {app_id} has negative annual income")
            is_cwsn = _parse_bool(row.get("is_cwsn", "false"))
            is_orphan = _parse_bool(row.get("is_orphan", "false"))
            is_hiv = _parse_bool(row.get("is_hiv_affected", "false"))
            is_girl = _parse_bool(row.get("is_girl", "false"))
            prev_cancelled = _parse_bool(
                row.get("had_previous_year_cancellation", "false")
            )
            sibling_schools = {
                s.strip()
                for s in (row.get("enrolled_rte_sibling_schools") or "").split("|")
                if s.strip()
            }
            prefs = [
                p.strip()
                for p in (row.get("preferences") or "").split("|")
                if p.strip()
            ]
            if len(prefs) > 5:
                raise ValueError(f"Applicant {app_id} has more than five preferences")

            lat = float(row.get("latitude") or 0.0)
            lon = float(row.get("longitude") or 0.0)

            distances: dict[str, float] = {}
            if row.get("school_distances_km"):
                for item in row["school_distances_km"].split("|"):
                    if ":" in item:
                        sid, dist = item.split(":", 1)
                        distances[sid.strip()] = float(dist.strip())
            elif schools:
                for sid in prefs:
                    if sid in schools:
                        sch = schools[sid]
                        distances[sid] = haversine_km(lat, lon, sch.latitude, sch.longitude)

            eligible = True
            status = ApplicantStatus.ELIGIBLE
            reason = ""

            if aadhaar in seen_aadhaar:
                eligible = False
                status = ApplicantStatus.REJECTED_DUPLICATE
                reason = "Duplicate Aadhaar hash (BR-12)"
            else:
                seen_aadhaar.add(aadhaar)

            if eligible and prev_cancelled:
                eligible = False
                status = ApplicantStatus.REJECTED_PREV_CANCELLED
                reason = "Previous year cancelled admission (BR-10)"

            if eligible:
                name = row["name"].strip()
                applicant_data = create_applicant(
                    applicant_id=app_id,
                    name=name,
                    date_of_birth=(row.get("dob") or "").strip(),
                    entry_class=entry_class.value,
                    category=category,
                    annual_income=income,
                    documents={
                        "income_certificate": True,
                        "category_certificate": True,
                    },
                    home_latitude=lat,
                    home_longitude=lon,
                    preferences=prefs,
                )
                applicant_data.update(
                    {
                        "is_cwsn": is_cwsn,
                        "is_orphan": is_orphan,
                        "is_hiv_affected": is_hiv,
                    }
                )
                eligibility = check_eligibility(applicant_data, academic_year)
                eligible = eligibility["status"] == "ELIGIBLE"
                if not eligible:
                    status = ApplicantStatus.INELIGIBLE
                    reason = "; ".join(eligibility["reasons"])

            if not eligible and status == ApplicantStatus.ELIGIBLE:
                status = ApplicantStatus.INELIGIBLE

            if not eligible and not reason:
                reason = "Applicant is ineligible"

            applicants.append(
                ApplicantRecord(
                    applicant_id=app_id,
                    aadhaar_hash=aadhaar,
                    name=row["name"].strip(),
                    entry_class=entry_class,
                    category=category,
                    annual_income=income,
                    is_eligible=eligible,
                    ineligibility_reason=reason,
                    is_cwsn=is_cwsn,
                    is_orphan=is_orphan,
                    is_hiv_affected=is_hiv,
                    is_girl=is_girl,
                    enrolled_rte_sibling_schools=sibling_schools,
                    had_previous_year_cancellation=prev_cancelled,
                    preferences=prefs,
                    school_distances_km=distances,
                    latitude=lat,
                    longitude=lon,
                    status=status,
                )
            )

        return cls(applicants)

    def get_applicants(
        self, schools: dict[str, SchoolRecord]
    ) -> dict[str, ApplicantRecord]:
        return dict(self._applicants)


def _parse_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "y"}
