"""Process reporting events, waitlist rounds, seat conversion, and closure."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

from .allotment import (
    AllotmentState,
    fill_vacancies_to_fixpoint,
    remove_from_all_pools,
    release_seat,
)
from .models import (
    ApplicantStatus,
    PoolEntry,
    ReportingEvent,
    ReportingOutcome,
    RoundSummary,
    SeatBucket,
)
from .pools import build_school_priority_buckets
from student_module.seat_matrix import convert_unfilled_sc_st_seats


def run_initial_allotment_round(state: AllotmentState) -> RoundSummary:
    if state.current_round != 0:
        raise ValueError("Initial allotment has already been run")
    state.current_round = 1
    summary = RoundSummary(round_number=1)
    summary.allotments.extend(fill_vacancies_to_fixpoint(state, 1))
    return summary


def _process_reporting(
    state: AllotmentState,
    events: Iterable[ReportingEvent],
    round_number: int,
    mark_unreported_as_no_show: bool,
) -> tuple[list[ReportingEvent], list[str]]:
    all_events = list(events)
    for event in all_events:
        if not 1 <= event.round_number <= 3:
            raise ValueError("Reporting event round_number must be from 1 to 3")
        if (
            not isinstance(event.day_reported, int)
            or isinstance(event.day_reported, bool)
            or event.day_reported < 1
        ):
            raise ValueError("day_reported must be a positive integer")
        if not isinstance(event.outcome, ReportingOutcome):
            raise ValueError("Reporting event outcome is invalid")
    current_events = sorted(
        (event for event in all_events if event.round_number == round_number),
        key=lambda event: (event.applicant_id, event.school_id),
    )
    processed: list[ReportingEvent] = []
    vacant_schools: list[str] = []
    seen_applicants: set[str] = set()

    def apply_event(event: ReportingEvent) -> None:
        if event.applicant_id in seen_applicants:
            raise ValueError(
                f"Applicant {event.applicant_id} has multiple reporting outcomes "
                f"in round {round_number}"
            )
        seen_applicants.add(event.applicant_id)
        held = state.current_allotments.get(event.applicant_id)
        if held is None or held.school_id != event.school_id:
            raise ValueError(
                f"Applicant {event.applicant_id} does not hold a seat at "
                f"{event.school_id} in round {round_number}"
            )
        if not 1 <= event.day_reported <= 7:
            outcome = ReportingOutcome.NO_SHOW
        else:
            outcome = event.outcome

        normalized = ReportingEvent(
            round_number=event.round_number,
            applicant_id=event.applicant_id,
            school_id=event.school_id,
            outcome=outcome,
            day_reported=event.day_reported,
            reason=event.reason,
        )
        applicant = state.applicants[event.applicant_id]
        if outcome == ReportingOutcome.CONFIRM:
            applicant.status = ApplicantStatus.CONFIRMED
        elif outcome == ReportingOutcome.DECLINE:
            release_seat(state, event.applicant_id)
            remove_from_all_pools(state, event.applicant_id)
            applicant.status = ApplicantStatus.DECLINED
            vacant_schools.append(event.school_id)
        elif outcome == ReportingOutcome.NO_SHOW:
            release_seat(state, event.applicant_id)
            if state.no_show_exits_all_pools:
                remove_from_all_pools(state, event.applicant_id)
            else:
                state.active_waitlists[event.school_id].discard(event.applicant_id)
                for lower_school in applicant.preferences[held.preference_rank :]:
                    if lower_school in state.active_waitlists:
                        state.active_waitlists[lower_school].discard(event.applicant_id)
            applicant.status = ApplicantStatus.NO_SHOW
            vacant_schools.append(event.school_id)
        elif outcome == ReportingOutcome.DOC_FAIL:
            release_seat(state, event.applicant_id)
            remove_from_all_pools(state, event.applicant_id)
            applicant.status = ApplicantStatus.CANCELLED_DOC_FAIL
            vacant_schools.append(event.school_id)
        processed.append(normalized)

    for event in current_events:
        if event.applicant_id not in state.applicants:
            raise ValueError(f"Unknown applicant {event.applicant_id!r} in reporting event")
        apply_event(event)

    if mark_unreported_as_no_show:
        pending = [
            record
            for applicant_id, record in state.current_allotments.items()
            if record.round_number == round_number
            and state.applicants[applicant_id].status == ApplicantStatus.ALLOTTED
        ]
        for record in sorted(pending, key=lambda item: item.applicant_id):
            apply_event(
                ReportingEvent(
                    round_number=round_number,
                    applicant_id=record.applicant_id,
                    school_id=record.school_id,
                    outcome=ReportingOutcome.NO_SHOW,
                    day_reported=8,
                    reason="No report received within seven days",
                )
            )

    return processed, vacant_schools


def _convert_unfilled_sc_st(state: AllotmentState, summary: RoundSummary) -> None:
    for matrix in state.seat_matrices.values():
        if matrix.sc_st_converted:
            continue
        sc = matrix.available[SeatBucket.SC]
        st = matrix.available[SeatBucket.ST]
        conversion = convert_unfilled_sc_st_seats(
            {
                "sc_quota": matrix.initial_quota[SeatBucket.SC],
                "st_quota": matrix.initial_quota[SeatBucket.ST],
                "other_rte_quota": matrix.initial_quota[SeatBucket.GENERAL_RTE],
            },
            sc,
            st,
            round_number=2,
        )
        matrix.available[SeatBucket.SC] = 0
        matrix.available[SeatBucket.ST] = 0
        converted_sc = conversion["sc_converted_to_other_rte"]
        converted_st = conversion["st_converted_to_other_rte"]
        matrix.available[SeatBucket.GENERAL_RTE] += converted_sc + converted_st
        matrix.converted_to_general[SeatBucket.SC] += converted_sc
        matrix.converted_to_general[SeatBucket.ST] += converted_st
        matrix.sc_st_converted = True
        summary.sc_converted_to_general += converted_sc
        summary.st_converted_to_general += converted_st


def advance_waitlist_round(
    state: AllotmentState,
    events: Iterable[ReportingEvent],
    *,
    mark_unreported_as_no_show: bool = True,
) -> RoundSummary:
    if not 1 <= state.current_round < 3:
        raise ValueError("Waitlist rounds can advance only from round 1 or 2")
    processed, _ = _process_reporting(
        state,
        events,
        state.current_round,
        mark_unreported_as_no_show,
    )

    next_round = state.current_round + 1
    state.current_round = next_round
    summary = RoundSummary(
        round_number=next_round,
        reporting_processed=processed,
    )
    summary.allotments.extend(fill_vacancies_to_fixpoint(state, next_round))
    if next_round == 2:
        _convert_unfilled_sc_st(state, summary)
    return summary


def close_final_round(
    state: AllotmentState,
    events: Iterable[ReportingEvent],
    *,
    mark_unreported_as_no_show: bool = True,
) -> RoundSummary:
    if state.current_round != 3:
        raise ValueError("Admissions can close only after round 3")
    processed, _ = _process_reporting(
        state,
        events,
        state.current_round,
        mark_unreported_as_no_show,
    )
    summary = RoundSummary(round_number=3, reporting_processed=processed)
    for matrix in state.seat_matrices.values():
        for bucket, available in tuple(matrix.available.items()):
            matrix.lapsed[bucket] += available
            matrix.available[bucket] = 0
            summary.lapsed_seats += available
    return summary


def load_reporting_events_csv(path: str | Path) -> list[ReportingEvent]:
    events: list[ReportingEvent] = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {
            "round_number",
            "applicant_id",
            "school_id",
            "outcome",
        }
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError(f"Reporting CSV must include columns {sorted(required)}")
        for line_number, row in enumerate(reader, start=2):
            try:
                round_number = int(row["round_number"])
                if not 1 <= round_number <= 3:
                    raise ValueError("round_number must be from 1 to 3")
                events.append(
                    ReportingEvent(
                        round_number=round_number,
                        applicant_id=row["applicant_id"].strip(),
                        school_id=row["school_id"].strip(),
                        outcome=ReportingOutcome(row["outcome"].strip().upper()),
                        day_reported=int(row.get("day_reported") or 1),
                        reason=(row.get("reason") or "").strip(),
                    )
                )
            except (TypeError, ValueError) as error:
                raise ValueError(
                    f"Invalid reporting event on CSV line {line_number}: {error}"
                ) from error
    return events


def process_appeal_reinsertion(state: AllotmentState, applicant_id: str) -> None:
    """Reinsert a corrected eligible applicant at the end of applicable waitlists."""
    applicant = state.applicants.get(applicant_id)
    if applicant is None:
        raise ValueError(f"Unknown applicant {applicant_id!r}")
    if not applicant.is_eligible:
        raise ValueError("An appeal must correct eligibility before reinsertion")
    if applicant.status in {
        ApplicantStatus.REJECTED_DUPLICATE,
        ApplicantStatus.REJECTED_PREV_CANCELLED,
    }:
        raise ValueError("Duplicate and prior-cancellation rejections cannot be appealed")
    applicant.status = ApplicantStatus.ELIGIBLE
    single_applicant_buckets = build_school_priority_buckets(
        state.schools, {applicant_id: applicant}
    )
    for school_id, buckets in single_applicant_buckets.items():
        entries = [
            candidate
            for candidates in buckets.values()
            for candidate in candidates
        ]
        if not entries:
            continue
        candidate = entries[0]
        ranked_pool = state.ranked_pools[school_id]
        if any(entry.applicant_id == applicant_id for entry in ranked_pool):
            continue
        ranked_pool.append(
            PoolEntry(
                school_id=school_id,
                entry_class=state.schools[school_id].entry_class,
                applicant_id=applicant_id,
                preference_rank=candidate.preference_rank,
                distance_km=candidate.distance_km,
                distance_band=candidate.distance_band,
                precedence_group=candidate.precedence_group,
                lottery_rank=max(
                    (entry.lottery_rank for entry in ranked_pool), default=0
                )
                + 1,
                target_bucket=applicant.target_bucket(),
            )
        )
        state.active_waitlists.setdefault(school_id, set()).add(applicant_id)
