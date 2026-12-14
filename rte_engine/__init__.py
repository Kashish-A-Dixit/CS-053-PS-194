"""RTE 25% quota lottery and waitlist engine."""

from .engine import RTELotteryEngine
from .interfaces import ReferenceSchoolAdapter, ReferenceStudentAdapter
from .models import (
    ApplicantRecord,
    ApplicantStatus,
    EntryClass,
    ReportingEvent,
    ReportingOutcome,
    SchoolRecord,
    SeatBucket,
    SeatMatrix,
)

__all__ = [
    "ApplicantRecord",
    "ApplicantStatus",
    "EntryClass",
    "RTELotteryEngine",
    "ReferenceSchoolAdapter",
    "ReferenceStudentAdapter",
    "ReportingEvent",
    "ReportingOutcome",
    "SchoolRecord",
    "SeatBucket",
    "SeatMatrix",
]
