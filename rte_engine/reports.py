"""Stable text reports for allotments, waitlists, and seat utilisation."""

from __future__ import annotations

from .allotment import AllotmentState
from .models import (
    RoundSummary,
    SeatBucket,
)


def format_round_allotment_report(
    summary: RoundSummary, state: AllotmentState
) -> str:
    lines = [
        f"ALLOTMENTS - ROUND {summary.round_number}",
        "SCHOOL | RANK | APPLICANT | NAME | PREF | SEAT | ACTION",
    ]
    records = sorted(
        summary.allotments,
        key=lambda record: (record.school_id, record.lottery_rank, record.applicant_id),
    )
    if not records:
        lines.append("No allotments this round.")
    for record in records:
        applicant = state.applicants[record.applicant_id]
        lines.append(
            f"{record.school_id} | {record.lottery_rank} | {record.applicant_id} | "
            f"{applicant.name} | {record.preference_rank} | {record.bucket.value} | "
            f"{record.action}"
        )
    lines.append(
        "SC/ST converted: "
        f"SC={summary.sc_converted_to_general}, ST={summary.st_converted_to_general}; "
        f"lapsed={summary.lapsed_seats}"
    )
    return "\n".join(lines)


def format_waitlist_report(
    state: AllotmentState,
    school_id: str | None = None,
    active_only: bool = False,
) -> str:
    school_ids = [school_id] if school_id is not None else sorted(state.schools)
    lines = ["WAITLISTS"]
    for current_school_id in school_ids:
        if current_school_id not in state.schools:
            raise ValueError(f"Unknown school {current_school_id!r}")
        lines.extend(
            [
                f"SCHOOL {current_school_id} - {state.schools[current_school_id].name}",
                "RANK | APPLICANT | NAME | PREF | DISTANCE_KM | BAND | PRIORITY | STATUS",
            ]
        )
        active = state.active_waitlists[current_school_id]
        for entry in state.ranked_pools[current_school_id]:
            if active_only and entry.applicant_id not in active:
                continue
            applicant = state.applicants[entry.applicant_id]
            lines.append(
                f"{entry.lottery_rank} | {entry.applicant_id} | {applicant.name} | "
                f"{entry.preference_rank} | {entry.distance_km:.3f} | "
                f"{entry.distance_band.name} | {entry.precedence_group.label} | "
                f"{applicant.status.value}"
            )
    return "\n".join(lines)


def format_seat_matrix_report(state: AllotmentState) -> str:
    lines = [
        "SEAT MATRIX UTILISATION",
        "SCHOOL | CLASS | INTAKE | RESERVED | SC (QUOTA/FILLED/CONVERTED) | "
        "ST (QUOTA/FILLED/CONVERTED) | GENERAL RTE (QUOTA/FILLED/OPEN) | LAPSED",
    ]
    for school_id in sorted(state.schools):
        matrix = state.seat_matrices[school_id]
        sc = SeatBucket.SC
        st = SeatBucket.ST
        general = SeatBucket.GENERAL_RTE
        lines.append(
            f"{school_id} | {matrix.entry_class.value} | {matrix.total_intake} | "
            f"{matrix.total_reserved} | "
            f"{matrix.initial_quota[sc]}/{matrix.filled[sc]}/"
            f"{matrix.converted_to_general[sc]} | "
            f"{matrix.initial_quota[st]}/{matrix.filled[st]}/"
            f"{matrix.converted_to_general[st]} | "
            f"{matrix.initial_quota[general] + matrix.converted_to_general[sc] + matrix.converted_to_general[st]}/"
            f"{matrix.filled[general]}/"
            f"{matrix.available[general]} | {matrix.total_lapsed()}"
        )
    return "\n".join(lines)
