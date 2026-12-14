"""[LEON - LOTTERY MODULE] Deterministic seeded lottery ranker.

Implements BR-06:
Within each precedence group (Band, Sub-Group) at a school, applicants are
sorted canonically by `applicant_id` and shuffled using a deterministic PRNG
seeded with `str(seed) + school_id`. Concatenating buckets in precedence order
yields each school's deterministic lottery waitlist with 1-based ranks.
"""

from __future__ import annotations

import random

from .models import (
    ApplicantRecord,
    DistanceBand,
    PoolEntry,
    PrecedenceGroup,
    SchoolRecord,
)
from .pools import PoolCandidate, build_school_priority_buckets


def run_seeded_lottery(
    seed: str,
    schools: dict[str, SchoolRecord],
    applicants: dict[str, ApplicantRecord],
) -> dict[str, list[PoolEntry]]:
    """Run the deterministic seeded lottery for every school.

    Args:
        seed: Supplied lottery seed string (or integer converted to string).
        schools: Mapping of school_id -> SchoolRecord.
        applicants: Mapping of applicant_id -> ApplicantRecord.

    Returns:
        Mapping of school_id -> ranked list of PoolEntry (rank 1..N).
    """
    seed_prefix = str(seed)
    buckets_by_school = build_school_priority_buckets(schools, applicants)
    ranked_pools: dict[str, list[PoolEntry]] = {}

    for school_id in sorted(schools):
        school = schools[school_id]
        # BR-06: Deterministic PRNG seeded with seed concatenated with school_id
        rng = random.Random(f"{seed_prefix}{school_id}")
        school_buckets = buckets_by_school[school_id]

        ranked_entries: list[PoolEntry] = []
        rank_counter = 1

        for band in DistanceBand:
            for group in PrecedenceGroup:
                bucket: list[PoolCandidate] = sorted(
                    school_buckets[(band, group)],
                    key=lambda c: c.applicant_id,
                )
                if not bucket:
                    continue
                rng.shuffle(bucket)
                for candidate in bucket:
                    applicant = applicants[candidate.applicant_id]
                    ranked_entries.append(
                        PoolEntry(
                            school_id=school_id,
                            entry_class=school.entry_class,
                            applicant_id=candidate.applicant_id,
                            preference_rank=candidate.preference_rank,
                            distance_km=candidate.distance_km,
                            distance_band=candidate.distance_band,
                            precedence_group=candidate.precedence_group,
                            lottery_rank=rank_counter,
                            target_bucket=applicant.target_bucket(),
                        )
                    )
                    rank_counter += 1

        ranked_pools[school_id] = ranked_entries

    return ranked_pools
