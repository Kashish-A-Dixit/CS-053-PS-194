"""[LEON - LOTTERY MODULE] Preference-ordered seat allotment and invariant enforcement.

Implements:
- BR-07: Preference-ordered allotment; allotting preference k removes applicant
         from waitlists of preferences k+1..5 while keeping waitlists 1..k-1.
- BR-08: Single-seat invariant; upgrading from k to h < k immediately releases
         the lower seat into that school's waitlist movement.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from .models import (
    AllotmentRecord,
    ApplicantRecord,
    ApplicantStatus,
    PoolEntry,
    SchoolRecord,
    SeatBucket,
    SeatMatrix,
)


@dataclass
class AllotmentState:
    """Mutable state maintained across all rounds by Leon's Lottery Module."""

    seed: str
    schools: dict[str, SchoolRecord]
    seat_matrices: dict[str, SeatMatrix]
    applicants: dict[str, ApplicantRecord]
    ranked_pools: dict[str, list[PoolEntry]]
    active_waitlists: dict[str, set[str]] = field(default_factory=dict)
    current_allotments: dict[str, AllotmentRecord] = field(default_factory=dict)
    school_holders: dict[str, set[str]] = field(default_factory=dict)
    current_round: int = 0
    allow_sc_st_in_converted_general: bool = True
    no_show_exits_all_pools: bool = True

    @classmethod
    def initialize(
        cls,
        seed: str,
        schools: dict[str, SchoolRecord],
        seat_matrices: dict[str, SeatMatrix],
        applicants: dict[str, ApplicantRecord],
        ranked_pools: dict[str, list[PoolEntry]],
        *,
        allow_sc_st_in_converted_general: bool = True,
        no_show_exits_all_pools: bool = True,
    ) -> "AllotmentState":
        active_waitlists = {
            school_id: {entry.applicant_id for entry in entries}
            for school_id, entries in ranked_pools.items()
        }
        school_holders = {school_id: set() for school_id in schools}
        return cls(
            seed=seed,
            schools=schools,
            seat_matrices=seat_matrices,
            applicants=applicants,
            ranked_pools=ranked_pools,
            active_waitlists=active_waitlists,
            school_holders=school_holders,
            allow_sc_st_in_converted_general=allow_sc_st_in_converted_general,
            no_show_exits_all_pools=no_show_exits_all_pools,
        )


def _match_open_bucket(
    state: AllotmentState,
    seat_matrix: SeatMatrix,
    entry: PoolEntry,
) -> SeatBucket | None:
    """Select an available seat bucket compatible with the applicant."""
    target = entry.target_bucket
    if not seat_matrix.sc_st_converted:
        if seat_matrix.available.get(target, 0) > 0:
            return target
        return None

    # After Round 2 conversion, SC/ST unfilled seats have merged into GENERAL_RTE.
    if target in {SeatBucket.SC, SeatBucket.ST}:
        if seat_matrix.available.get(target, 0) > 0:
            return target
        if (
            state.allow_sc_st_in_converted_general
            and seat_matrix.available.get(SeatBucket.GENERAL_RTE, 0) > 0
        ):
            return SeatBucket.GENERAL_RTE
        return None

    if seat_matrix.available.get(SeatBucket.GENERAL_RTE, 0) > 0:
        return SeatBucket.GENERAL_RTE
    return None


def release_seat(
    state: AllotmentState,
    applicant_id: str,
    vacant_schools_queue: deque[str] | None = None,
) -> str | None:
    """Release an applicant's currently held seat and return the vacated school_id."""
    held = state.current_allotments.pop(applicant_id, None)
    if held is None:
        return None

    school_id = held.school_id
    state.school_holders[school_id].discard(applicant_id)

    matrix = state.seat_matrices[school_id]
    matrix.filled[held.bucket] -= 1
    assert matrix.filled[held.bucket] >= 0, "Seat matrix filled count went negative"

    # If SC/ST seats already converted after Round 2, any released SC/ST seat goes
    # directly into GENERAL_RTE so it can be filled in Round 3 rather than stranded.
    dest_bucket = held.bucket
    if matrix.sc_st_converted and held.bucket in {SeatBucket.SC, SeatBucket.ST}:
        dest_bucket = SeatBucket.GENERAL_RTE
        matrix.converted_to_general[held.bucket] += 1
    matrix.available[dest_bucket] += 1

    if vacant_schools_queue is not None and school_id not in vacant_schools_queue:
        vacant_schools_queue.append(school_id)

    return school_id


def remove_from_lower_preferences(
    state: AllotmentState,
    applicant_id: str,
    allotted_preference_rank: int,
) -> None:
    """BR-07: Remove applicant from waitlists of preferences k+1 onward."""
    applicant = state.applicants[applicant_id]
    for school_id in applicant.preferences[allotted_preference_rank:]:
        if school_id in state.active_waitlists:
            state.active_waitlists[school_id].discard(applicant_id)


def remove_from_all_pools(state: AllotmentState, applicant_id: str) -> None:
    """Remove an applicant from every school's active waitlist (DECLINE / DOC_FAIL / NO_SHOW)."""
    for waitlist in state.active_waitlists.values():
        waitlist.discard(applicant_id)


def fill_vacancies_to_fixpoint(
    state: AllotmentState,
    round_number: int,
    initial_schools: list[str] | None = None,
) -> list[AllotmentRecord]:
    """Allot open seats and cascade preference upgrades until no valid move remains.

    Guarantees:
    - BR-08: Every applicant holds at most 1 seat at any instant.
    - Termination: Each move strictly improves an applicant's preference rank
      (None -> k, or k -> h < k), bounded by max 5 preferences per applicant.
    """
    if initial_schools is None:
        seed_schools = [
            sid
            for sid in sorted(state.schools)
            if state.seat_matrices[sid].total_available() > 0
        ]
    else:
        seed_schools = sorted(set(initial_schools))

    queue: deque[str] = deque(seed_schools)
    moves: list[AllotmentRecord] = []

    while queue:
        school_id = queue.popleft()
        matrix = state.seat_matrices[school_id]
        if matrix.total_available() <= 0:
            continue

        waitlist_set = state.active_waitlists[school_id]
        for entry in state.ranked_pools[school_id]:
            if matrix.total_available() <= 0:
                break
            if entry.applicant_id not in waitlist_set:
                continue

            applicant = state.applicants[entry.applicant_id]
            if not applicant.is_eligible:
                continue
            if applicant.status in {
                ApplicantStatus.DECLINED,
                ApplicantStatus.CANCELLED_DOC_FAIL,
                ApplicantStatus.INELIGIBLE,
                ApplicantStatus.REJECTED_DUPLICATE,
                ApplicantStatus.REJECTED_PREV_CANCELLED,
            }:
                continue
            if (
                applicant.status == ApplicantStatus.NO_SHOW
                and state.no_show_exits_all_pools
            ):
                continue

            held = state.current_allotments.get(entry.applicant_id)
            if held is not None and entry.preference_rank >= held.preference_rank:
                # Either already holds this exact school (==) or holds a better preference (<)
                continue

            bucket = _match_open_bucket(state, matrix, entry)
            if bucket is None:
                continue

            # Valid allotment or upgrade! Enforce single-seat invariant atomically.
            upgraded_from_school = None
            upgraded_from_pref = None
            action = "ALLOTTED"
            if held is not None:
                upgraded_from_school = held.school_id
                upgraded_from_pref = held.preference_rank
                action = "UPGRADED"
                release_seat(state, entry.applicant_id, queue)

            matrix.available[bucket] -= 1
            matrix.filled[bucket] += 1
            state.school_holders[school_id].add(entry.applicant_id)

            record = AllotmentRecord(
                round_number=round_number,
                school_id=school_id,
                entry_class=entry.entry_class,
                applicant_id=entry.applicant_id,
                preference_rank=entry.preference_rank,
                bucket=bucket,
                lottery_rank=entry.lottery_rank,
                action=action,
                upgraded_from_school_id=upgraded_from_school,
                upgraded_from_preference=upgraded_from_pref,
            )
            state.current_allotments[entry.applicant_id] = record
            applicant.status = ApplicantStatus.ALLOTTED

            # BR-07: Remove from k+1..5, stay on 1..k-1
            remove_from_lower_preferences(
                state, entry.applicant_id, entry.preference_rank
            )
            moves.append(record)

    verify_single_seat_invariant(state)
    return moves


def verify_single_seat_invariant(state: AllotmentState) -> None:
    """Assert that every applicant holds at most one seat and counts match matrices."""
    seen_applicants: set[str] = set()
    for school_id, holders in state.school_holders.items():
        for applicant_id in holders:
            if applicant_id in seen_applicants:
                raise AssertionError(
                    f"Double allotment detected for applicant {applicant_id}"
                )
            seen_applicants.add(applicant_id)
            held = state.current_allotments.get(applicant_id)
            if held is None or held.school_id != school_id:
                raise AssertionError(
                    f"Inconsistent allotment state for {applicant_id} at {school_id}"
                )
        matrix = state.seat_matrices[school_id]
        if len(holders) != matrix.total_filled():
            raise AssertionError(
                f"Holder count {len(holders)} != matrix filled {matrix.total_filled()} at {school_id}"
            )
        if matrix.total_available() + matrix.total_filled() + matrix.total_lapsed() != matrix.total_reserved:
            raise AssertionError(
                f"Seat conservation violated at {school_id}"
            )
