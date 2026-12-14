"""[LEON - LOTTERY MODULE] Command-file driven engine & orchestrator."""

from __future__ import annotations

import argparse
import shlex
from pathlib import Path
from typing import Iterable

from .allotment import AllotmentState
from .interfaces import (
    ReferenceSchoolAdapter,
    ReferenceStudentAdapter,
    SchoolModuleProtocol,
    StudentModuleProtocol,
)
from .lottery import run_seeded_lottery
from .models import ReportingEvent, RoundSummary
from .reports import (
    format_round_allotment_report,
    format_seat_matrix_report,
    format_waitlist_report,
)
from .waitlist import (
    advance_waitlist_round,
    close_final_round,
    load_reporting_events_csv,
    process_appeal_reinsertion,
    run_initial_allotment_round,
)


class RTELotteryEngine:
    """High-level coordinator for Leon's Lottery, Allotment & Waitlist Module."""

    def __init__(
        self,
        school_module: SchoolModuleProtocol | None = None,
        student_module: StudentModuleProtocol | None = None,
    ) -> None:
        self.school_module = school_module
        self.student_module = student_module
        self.seed: str | None = None
        self.state: AllotmentState | None = None
        self.round_summaries: dict[int, RoundSummary] = {}
        self.reporting_events: list[ReportingEvent] = []

    def initialize(
        self,
        seed: str,
        *,
        allow_sc_st_in_converted_general: bool = True,
        no_show_exits_all_pools: bool = True,
    ) -> AllotmentState:
        """Load data from School and Student modules, run seeded lottery, and init state."""
        if self.school_module is None or self.student_module is None:
            raise ValueError("Both school_module and student_module must be configured.")

        self.seed = str(seed)
        schools = self.school_module.get_schools()
        seat_matrices = self.school_module.build_seat_matrices()
        applicants = self.student_module.get_applicants(schools)
        ranked_pools = run_seeded_lottery(self.seed, schools, applicants)

        self.state = AllotmentState.initialize(
            seed=self.seed,
            schools=schools,
            seat_matrices=seat_matrices,
            applicants=applicants,
            ranked_pools=ranked_pools,
            allow_sc_st_in_converted_general=allow_sc_st_in_converted_general,
            no_show_exits_all_pools=no_show_exits_all_pools,
        )
        self.round_summaries.clear()
        return self.state

    def run_round_1(self) -> RoundSummary:
        state = self._require_state()
        summary = run_initial_allotment_round(state)
        self.round_summaries[1] = summary
        return summary

    def advance_round(
        self,
        events: Iterable[ReportingEvent] | None = None,
        *,
        mark_unreported_as_no_show: bool = True,
    ) -> RoundSummary:
        state = self._require_state()
        ev_list = list(events) if events is not None else self.reporting_events
        summary = advance_waitlist_round(
            state,
            ev_list,
            mark_unreported_as_no_show=mark_unreported_as_no_show,
        )
        self.round_summaries[summary.round_number] = summary
        return summary

    def close_admissions(
        self,
        events: Iterable[ReportingEvent] | None = None,
        *,
        mark_unreported_as_no_show: bool = True,
    ) -> RoundSummary:
        state = self._require_state()
        ev_list = list(events) if events is not None else self.reporting_events
        summary = close_final_round(
            state,
            ev_list,
            mark_unreported_as_no_show=mark_unreported_as_no_show,
        )
        self.round_summaries[summary.round_number] = summary
        return summary

    def appeal_applicant(self, applicant_id: str) -> None:
        state = self._require_state()
        process_appeal_reinsertion(state, applicant_id)

    def execute_command_file(self, command_file: str | Path) -> list[str]:
        """Execute a command script line-by-line and return generated outputs."""
        cmd_path = Path(command_file)
        base_dir = cmd_path.parent
        outputs: list[str] = []
        academic_year = 2026

        with open(cmd_path, encoding="utf-8") as handle:
            for line_no, raw_line in enumerate(handle, start=1):
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                tokens = shlex.split(line)
                cmd = tokens[0].upper()
                args = tokens[1:]

                if cmd == "ACADEMIC_YEAR":
                    academic_year = int(args[0])
                elif cmd == "LOAD_SCHOOLS":
                    path = self._resolve_path(base_dir, args[0])
                    self.school_module = ReferenceSchoolAdapter.from_csv(path)
                elif cmd == "LOAD_APPLICANTS":
                    if self.school_module is None:
                        raise ValueError(f"Line {line_no}: LOAD_SCHOOLS must precede LOAD_APPLICANTS")
                    path = self._resolve_path(base_dir, args[0])
                    schools = self.school_module.get_schools()
                    self.student_module = ReferenceStudentAdapter.from_csv(
                        path, academic_year=academic_year, schools=schools
                    )
                elif cmd == "SET_SEED":
                    self.seed = args[0]
                elif cmd == "RUN_LOTTERY":
                    seed = args[0] if args else self.seed
                    if seed is None:
                        raise ValueError(f"Line {line_no}: SET_SEED or seed arg required")
                    self.initialize(seed)
                    self.run_round_1()
                elif cmd == "LOAD_REPORTING":
                    path = self._resolve_path(base_dir, args[0])
                    self.reporting_events.extend(load_reporting_events_csv(path))
                elif cmd == "ADVANCE_ROUND":
                    implicit_no_show = any(
                        a.upper() == "IMPLICIT_NO_SHOW" for a in args
                    )
                    self.advance_round(mark_unreported_as_no_show=implicit_no_show)
                elif cmd == "CLOSE_ADMISSIONS":
                    implicit_no_show = any(
                        a.upper() == "IMPLICIT_NO_SHOW" for a in args
                    )
                    self.close_admissions(mark_unreported_as_no_show=implicit_no_show)
                elif cmd == "APPEAL":
                    self.appeal_applicant(args[0])
                elif cmd == "PRINT_ALLOTMENTS":
                    rnd = int(args[0]) if args else self._require_state().current_round
                    if rnd not in self.round_summaries:
                        raise ValueError(
                            f"Line {line_no}: No allotment report exists for round {rnd}"
                        )
                    outputs.append(
                        format_round_allotment_report(
                            self.round_summaries[rnd], self._require_state()
                        )
                    )
                elif cmd == "PRINT_WAITLISTS":
                    school_id = None
                    active_only = False
                    for arg in args:
                        if arg.upper() == "ACTIVE_ONLY":
                            active_only = True
                        else:
                            school_id = arg
                    outputs.append(
                        format_waitlist_report(
                            self._require_state(),
                            school_id=school_id,
                            active_only=active_only,
                        )
                    )
                elif cmd == "PRINT_SEAT_MATRIX":
                    outputs.append(format_seat_matrix_report(self._require_state()))
                else:
                    raise ValueError(f"Line {line_no}: Unknown command {cmd!r}")

        return outputs

    @staticmethod
    def _resolve_path(base_dir: Path, raw: str) -> Path:
        p = Path(raw)
        return p if p.is_absolute() else (base_dir / p)

    def _require_state(self) -> AllotmentState:
        if self.state is None:
            raise ValueError("Lottery engine has not been initialized yet.")
        return self.state


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="PS-194 RTE 25% Quota Lottery & Waitlist Engine (Leon's Module)"
    )
    parser.add_argument("command_file", help="Path to command script file")
    args = parser.parse_args(argv)

    engine = RTELotteryEngine()
    outputs = engine.execute_command_file(args.command_file)
    for block in outputs:
        print(block)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
