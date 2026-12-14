"""Domain models and enumerations for the RTE 25% Quota Admission Engine.

Shared contracts between:
- Kashish (Student Module: eligibility & distance)
- Jon (School Module: school metadata & seat matrix)
- Leon (Lottery Module: priority pools, seeded lottery, allotment, waitlist)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum
from typing import Optional


class EntryClass(str, Enum):
    """Supported RTE entry classes."""

    LKG = "LKG"
    CLASS_1 = "CLASS_1"

    @classmethod
    def parse(cls, value: str) -> "EntryClass":
        normalized = value.strip().upper().replace(" ", "_")
        if normalized in {"LKG"}:
            return cls.LKG
        if normalized in {"CLASS_1", "CLASS1", "1", "STD_1"}:
            return cls.CLASS_1
        raise ValueError(f"Unsupported entry class: {value!r}")


class SeatBucket(str, Enum):
    """Reserved RTE seat categories within a school's 25% quota (BR-01)."""

    SC = "SC"
    ST = "ST"
    GENERAL_RTE = "GENERAL_RTE"


class DistanceBand(IntEnum):
    """Distance bands by straight-line distance from home to school (BR-04)."""

    BAND_1 = 1  # <= 1.000 km
    BAND_2 = 2  # > 1.000 km and <= 3.000 km
    BAND_3 = 3  # > 3.000 km and <= 6.000 km

    @classmethod
    def from_distance_km(cls, distance_km: float) -> Optional["DistanceBand"]:
        if distance_km < 0:
            raise ValueError(f"Distance cannot be negative: {distance_km}")
        # Guard floating point boundaries explicitly (1.000 km and 6.000 km edge cases)
        rounded = round(distance_km, 6)
        if rounded <= 1.0:
            return cls.BAND_1
        if rounded <= 3.0:
            return cls.BAND_2
        if rounded <= 6.0:
            return cls.BAND_3
        return None


class PrecedenceGroup(IntEnum):
    """Priority sub-groups within each distance band (BR-05)."""

    CWSN_ORPHAN = 0
    SIBLING = 1
    GIRL = 2
    OTHER = 3

    @property
    def label(self) -> str:
        return {
            PrecedenceGroup.CWSN_ORPHAN: "CWSN/Orphan",
            PrecedenceGroup.SIBLING: "Sibling",
            PrecedenceGroup.GIRL: "Girl",
            PrecedenceGroup.OTHER: "Other",
        }[self]


class ApplicantStatus(str, Enum):
    """Lifecycle status of an applicant across the lottery rounds."""

    ELIGIBLE = "ELIGIBLE"
    ALLOTTED = "ALLOTTED"
    CONFIRMED = "CONFIRMED"
    DECLINED = "DECLINED"
    NO_SHOW = "NO_SHOW"
    CANCELLED_DOC_FAIL = "CANCELLED_DOC_FAIL"
    INELIGIBLE = "INELIGIBLE"
    REJECTED_DUPLICATE = "REJECTED_DUPLICATE"
    REJECTED_PREV_CANCELLED = "REJECTED_PREV_CANCELLED"


class ReportingOutcome(str, Enum):
    """Outcome reported within the 7-day confirmation window (BR-09, BR-10)."""

    CONFIRM = "CONFIRM"
    DECLINE = "DECLINE"
    NO_SHOW = "NO_SHOW"
    DOC_FAIL = "DOC_FAIL"


@dataclass(frozen=True)
class SchoolRecord:
    """School metadata provided by Jon's School Module."""

    school_id: str
    name: str
    entry_class: EntryClass
    total_intake: int
    ward: str
    latitude: float = 0.0
    longitude: float = 0.0


@dataclass
class SeatMatrix:
    """25% RTE reserved-seat matrix for a school & entry class (BR-01, BR-11)."""

    school_id: str
    entry_class: EntryClass
    total_intake: int
    total_reserved: int
    initial_quota: dict[SeatBucket, int]
    available: dict[SeatBucket, int]
    filled: dict[SeatBucket, int]
    converted_to_general: dict[SeatBucket, int] = field(
        default_factory=lambda: {SeatBucket.SC: 0, SeatBucket.ST: 0}
    )
    lapsed: dict[SeatBucket, int] = field(
        default_factory=lambda: {
            SeatBucket.SC: 0,
            SeatBucket.ST: 0,
            SeatBucket.GENERAL_RTE: 0,
        }
    )
    sc_st_converted: bool = False

    def total_available(self) -> int:
        return sum(self.available.values())

    def total_filled(self) -> int:
        return sum(self.filled.values())

    def total_lapsed(self) -> int:
        return sum(self.lapsed.values())


@dataclass
class ApplicantRecord:
    """Applicant record produced by Kashish's Student Module for Leon's Lottery Module."""

    applicant_id: str
    aadhaar_hash: str
    name: str
    entry_class: EntryClass
    category: str  # e.g., "SC", "ST", "WEAKER_SECTION", "OBC", "DISADVANTAGED"
    annual_income: int
    is_eligible: bool
    ineligibility_reason: str = ""
    is_cwsn: bool = False
    is_orphan: bool = False
    is_hiv_affected: bool = False
    is_girl: bool = False
    enrolled_rte_sibling_schools: set[str] = field(default_factory=set)
    had_previous_year_cancellation: bool = False
    preferences: list[str] = field(default_factory=list)  # Ordered up to 5 school_ids
    school_distances_km: dict[str, float] = field(default_factory=dict)
    latitude: float = 0.0
    longitude: float = 0.0
    status: ApplicantStatus = ApplicantStatus.ELIGIBLE

    def target_bucket(self) -> SeatBucket:
        """Map applicant social category to the primary reserved-seat bucket."""
        cat = self.category.strip().upper()
        if cat == "SC":
            return SeatBucket.SC
        if cat == "ST":
            return SeatBucket.ST
        return SeatBucket.GENERAL_RTE


@dataclass(frozen=True)
class PoolEntry:
    """An applicant's ranked entry in a specific school's lottery waitlist."""

    school_id: str
    entry_class: EntryClass
    applicant_id: str
    preference_rank: int  # 1-based preference index (1..5)
    distance_km: float
    distance_band: DistanceBand
    precedence_group: PrecedenceGroup
    lottery_rank: int  # 1-based rank within this school's combined pool
    target_bucket: SeatBucket


@dataclass(frozen=True)
class AllotmentRecord:
    """Represents a seat currently or historically allotted to an applicant."""

    round_number: int
    school_id: str
    entry_class: EntryClass
    applicant_id: str
    preference_rank: int
    bucket: SeatBucket
    lottery_rank: int
    action: str  # "ALLOTTED" or "UPGRADED"
    upgraded_from_school_id: Optional[str] = None
    upgraded_from_preference: Optional[int] = None


@dataclass(frozen=True)
class ReportingEvent:
    """Reporting outcome event for an allotted applicant in a given round."""

    round_number: int
    applicant_id: str
    school_id: str
    outcome: ReportingOutcome
    day_reported: int = 1
    reason: str = ""


@dataclass
class RoundSummary:
    """Summary of allotment movements and reporting outcomes for a single round."""

    round_number: int
    allotments: list[AllotmentRecord] = field(default_factory=list)
    reporting_processed: list[ReportingEvent] = field(default_factory=list)
    sc_converted_to_general: int = 0
    st_converted_to_general: int = 0
    lapsed_seats: int = 0
