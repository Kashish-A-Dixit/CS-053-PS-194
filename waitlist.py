"""Integration contracts for Kashish (Student Module) and Jon (School Module).

Leon's Lottery Module depends only on `SchoolModuleProtocol` and `StudentModuleProtocol`
(and the shared dataclasses in `models.py`). Reference CSV/in-memory adapters are
included here so Leon's module can run and be verified standalone prior to final
team integration.
"""

from __future__ import annotations

import csv
import math
from datetime import date, datetime
from pathlib import Path
from typing import Protocol, Sequence

from .models import (
    ApplicantRecord,
    ApplicantStatus,
    EntryClass,
    SchoolRecord,
    SeatBucket,
    SeatMatrix,
)

DISADVANTAGED_CATEGORIES = {"SC", "ST", "ORPHAN", "CWSN", "HIV_AFFECTED"}
WEAKER_SECTION_INCOME_LIMIT = 350_000


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute straight-line great-circle distance in kilometers."""
    earth_radius_km = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    return 2.0 * earth_radius_km * math.asin(min(1.0, math.sqrt(a)))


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
        self._schools = {s.school_id: s for s in schools}

    @classmethod
    def from_csv(cls, path: str | Path) -> "ReferenceSchoolAdapter":
        schools: list[SchoolRecord] = []
        with open(path, newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                schools.append(
                    SchoolRecord(
                        school_id=row["school_id"].strip(),
                        name=row["name"].strip(),
                        entry_class=EntryClass.parse(row["entry_class"]),
                        total_intake=int(row["total_intake"]),
                        ward=row["ward"].strip(),
                        latitude=float(row.get("latitude") or 0.0),
                        longitude=float(row.get("longitude") or 0.0),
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
    intake = school.total_intake
    reserved = math.ceil(0.25 * intake)
    sc = math.floor(0.075 * intake)
    st = math.floor(0.015 * intake)
    general_rte = max(0, reserved - sc - st)
    initial = {
        SeatBucket.SC: sc,
        SeatBucket.ST: st,
        SeatBucket.GENERAL_RTE: general_rte,
    }
    return SeatMatrix(
        school_id=school.school_id,
        entry_class=school.entry_class,
        total_intake=intake,
        total_reserved=reserved,
        initial_quota=dict(initial),
        available=dict(initial),
        filled={SeatBucket.SC: 0, SeatBucket.ST: 0, SeatBucket.GENERAL_RTE: 0},
    )


def _age_years_on_june_1(dob: date, academic_year: int) -> float:
    ref = date(academic_year, 6, 1)
    # Exact birthday check on 1 June: turning 4 or 6 on 1 June counts as >= 4 or >= 6
    years = ref.year - dob.year
    if (ref.month, ref.day) < (dob.month, dob.day):
        years -= 1
    return float(years)


class ReferenceStudentAdapter:
    """Reference adapter implementing Kashish's Student Module contract for standalone runs."""

    def __init__(
        self,
        applicants: Sequence[ApplicantRecord],
    ) -> None:
        self._applicants = {a.applicant_id: a for a in applicants}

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
                item[1].get("applied_at", "").strip(),
                item[0],
            )
        )

        seen_aadhaar: set[str] = set()
        applicants: list[ApplicantRecord] = []

        for _, row in indexed_rows:
            app_id = row["applicant_id"].strip()
            aadhaar = row["aadhaar_hash"].strip()
            entry_class = EntryClass.parse(row["entry_class"])
            category = row["category"].strip().upper()
            income = int(row["annual_income"])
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
            ][:5]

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

            if eligible and row.get("dob"):
                dob = datetime.strptime(row["dob"].strip(), "%Y-%m-%d").date()
                age = _age_years_on_june_1(dob, academic_year)
                if entry_class == EntryClass.LKG and not (4.0 <= age < 5.0):
                    eligible = False
                    status = ApplicantStatus.INELIGIBLE
                    reason = f"LKG age {age} outside [4, 5) on 1 June (BR-02)"
                elif entry_class == EntryClass.CLASS_1 and not (6.0 <= age < 7.0):
                    eligible = False
                    status = ApplicantStatus.INELIGIBLE
                    reason = f"Class 1 age {age} outside [6, 7) on 1 June (BR-02)"

            if eligible:
                is_disadvantaged = (
                    category in DISADVANTAGED_CATEGORIES
                    or is_cwsn
                    or is_orphan
                    or is_hiv
                )
                if not is_disadvantaged and income > WEAKER_SECTION_INCOME_LIMIT:
                    eligible = False
                    status = ApplicantStatus.INELIGIBLE
                    reason = f"Income {income} exceeds {WEAKER_SECTION_INCOME_LIMIT} (BR-03)"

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
