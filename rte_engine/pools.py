"""Build distance and preference priority pools for each school."""

from __future__ import annotations

from dataclasses import dataclass

from .interfaces import haversine_km
from .models import (
    ApplicantRecord,
    DistanceBand,
    PrecedenceGroup,
    SchoolRecord,
)


@dataclass(frozen=True)
class PoolCandidate:
    """Unranked applicant entry in one school's precedence bucket."""

    school_id: str
    applicant_id: str
    preference_rank: int
    distance_km: float
    distance_band: DistanceBand
    precedence_group: PrecedenceGroup


def _precedence_group(applicant: ApplicantRecord, school_id: str) -> PrecedenceGroup:
    category = applicant.category.strip().upper()
    if (
        applicant.is_cwsn
        or applicant.is_orphan
        or category in {"CWSN", "CHILD_WITH_SPECIAL_NEEDS", "ORPHAN"}
    ):
        return PrecedenceGroup.CWSN_ORPHAN
    if school_id in applicant.enrolled_rte_sibling_schools:
        return PrecedenceGroup.SIBLING
    if applicant.is_girl:
        return PrecedenceGroup.GIRL
    return PrecedenceGroup.OTHER


def build_school_priority_buckets(
    schools: dict[str, SchoolRecord],
    applicants: dict[str, ApplicantRecord],
) -> dict[
    str,
    dict[tuple[DistanceBand, PrecedenceGroup], list[PoolCandidate]],
]:
    """Group eligible applicants into ordered distance and precedence buckets."""
    buckets = {
        school_id: {
            (band, group): []
            for band in DistanceBand
            for group in PrecedenceGroup
        }
        for school_id in schools
    }

    for applicant_id, applicant in sorted(applicants.items()):
        if not applicant.is_eligible:
            continue

        seen_preferences: set[str] = set()
        for preference_rank, school_id in enumerate(applicant.preferences[:5], start=1):
            if school_id in seen_preferences:
                continue
            seen_preferences.add(school_id)
            if school_id not in schools:
                raise ValueError(
                    f"Applicant {applicant_id} prefers unknown school {school_id!r}"
                )

            school = schools[school_id]
            if applicant.entry_class != school.entry_class:
                continue

            distance = applicant.school_distances_km.get(school_id)
            if distance is None:
                distance = haversine_km(
                    applicant.latitude,
                    applicant.longitude,
                    school.latitude,
                    school.longitude,
                )
            band = DistanceBand.from_distance_km(distance)
            if band is None:
                continue

            candidate = PoolCandidate(
                school_id=school_id,
                applicant_id=applicant_id,
                preference_rank=preference_rank,
                distance_km=distance,
                distance_band=band,
                precedence_group=_precedence_group(applicant, school_id),
            )
            buckets[school_id][(band, candidate.precedence_group)].append(candidate)

    return buckets
