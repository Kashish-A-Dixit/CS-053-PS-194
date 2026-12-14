"""Local web interface for exploring the RTE admission lottery."""

from __future__ import annotations

import argparse
import json
import tempfile
import threading
import uuid
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .allotment import AllotmentState
from .engine import RTELotteryEngine
from .interfaces import ReferenceSchoolAdapter, ReferenceStudentAdapter
from .models import (
    ApplicantStatus,
    ReportingEvent,
    ReportingOutcome,
    SeatBucket,
)
from .waitlist import load_reporting_events_csv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = Path(__file__).with_name("web")
MAX_REQUEST_BYTES = 10 * 1024 * 1024


@dataclass
class Simulation:
    engine: RTELotteryEngine
    sample_events: list[ReportingEvent]
    use_sample_reporting: bool = True
    closed: bool = False


_SIMULATIONS: dict[str, Simulation] = {}
_SIMULATION_LOCK = threading.RLock()


def create_simulation(
    seed: str,
    *,
    academic_year: int = 2026,
    schools_csv: str | None = None,
    applicants_csv: str | None = None,
    reporting_csv: str | None = None,
    use_sample_reporting: bool = True,
) -> tuple[str, Simulation]:
    if not isinstance(seed, str) or not seed.strip():
        raise ValueError("A lottery seed is required")
    if isinstance(academic_year, bool) or not isinstance(academic_year, int):
        raise ValueError("Academic year must be an integer")
    if not 1900 <= academic_year <= 2200:
        raise ValueError("Academic year must be between 1900 and 2200")

    sample_schools = PROJECT_ROOT / "schools.csv"
    sample_applicants = PROJECT_ROOT / "applicants.csv"
    sample_reporting = PROJECT_ROOT / "reporting_events.csv"

    with tempfile.TemporaryDirectory(prefix="rte-lottery-") as temp_dir:
        temp_root = Path(temp_dir)
        schools_path = sample_schools
        applicants_path = sample_applicants
        reporting_path = sample_reporting
        if schools_csv is not None:
            schools_path = temp_root / "schools.csv"
            schools_path.write_text(schools_csv, encoding="utf-8")
        if applicants_csv is not None:
            applicants_path = temp_root / "applicants.csv"
            applicants_path.write_text(applicants_csv, encoding="utf-8")
        if reporting_csv is not None:
            reporting_path = temp_root / "reporting.csv"
            reporting_path.write_text(reporting_csv, encoding="utf-8")

        school_module = ReferenceSchoolAdapter.from_csv(schools_path)
        student_module = ReferenceStudentAdapter.from_csv(
            applicants_path,
            academic_year=academic_year,
            schools=school_module.get_schools(),
        )
        engine = RTELotteryEngine(school_module, student_module)
        engine.initialize(seed)
        engine.run_round_1()
        should_load_reporting = reporting_csv is not None or (
            use_sample_reporting
            and schools_csv is None
            and applicants_csv is None
        )
        sample_events = (
            load_reporting_events_csv(reporting_path)
            if should_load_reporting
            else []
        )

    simulation = Simulation(
        engine=engine,
        sample_events=sample_events,
        use_sample_reporting=use_sample_reporting and bool(sample_events),
    )
    session_id = uuid.uuid4().hex
    with _SIMULATION_LOCK:
        _SIMULATIONS[session_id] = simulation
    return session_id, simulation


def _event_from_payload(data: dict[str, Any], round_number: int) -> ReportingEvent:
    if not isinstance(data, dict):
        raise ValueError("Each reporting outcome must be an object")
    try:
        applicant_id = data["applicant_id"]
        school_id = data["school_id"]
        outcome = data["outcome"]
        day_reported = data.get("day_reported", 1)
        if not isinstance(applicant_id, str) or not applicant_id.strip():
            raise ValueError("applicant_id must be a non-empty string")
        if not isinstance(school_id, str) or not school_id.strip():
            raise ValueError("school_id must be a non-empty string")
        if not isinstance(outcome, str):
            raise ValueError("outcome must be a string")
        if (
            not isinstance(day_reported, int)
            or isinstance(day_reported, bool)
        ):
            raise ValueError("day_reported must be an integer")
        return ReportingEvent(
            round_number=round_number,
            applicant_id=applicant_id.strip(),
            school_id=school_id.strip(),
            outcome=ReportingOutcome(outcome.upper()),
            day_reported=day_reported,
            reason=str(data.get("reason", "")),
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid reporting outcome: {error}") from error


def advance_simulation(
    simulation: Simulation,
    *,
    events: list[dict[str, Any]] | None = None,
    use_sample_events: bool = False,
) -> None:
    if simulation.closed:
        raise ValueError("This simulation has already closed admissions")
    state = simulation.engine.state
    if state is None:
        raise ValueError("Simulation has not been initialized")

    if use_sample_events:
        reporting_events = [
            event
            for event in simulation.sample_events
            if event.round_number == state.current_round
        ]
    else:
        reporting_events = [
            _event_from_payload(event, state.current_round)
            for event in (events or [])
        ]
    simulation.use_sample_reporting = use_sample_events

    if state.current_round < 3:
        simulation.engine.advance_round(
            reporting_events,
            mark_unreported_as_no_show=True,
        )
    else:
        simulation.engine.close_admissions(
            reporting_events,
            mark_unreported_as_no_show=True,
        )
        simulation.closed = True


def _record_data(record: Any, state: AllotmentState) -> dict[str, Any]:
    applicant = state.applicants[record.applicant_id]
    return {
        "round": record.round_number,
        "school_id": record.school_id,
        "applicant_id": record.applicant_id,
        "name": applicant.name,
        "preference_rank": record.preference_rank,
        "bucket": record.bucket.value,
        "lottery_rank": record.lottery_rank,
        "action": record.action,
        "upgraded_from_school_id": record.upgraded_from_school_id,
    }


def simulation_snapshot(session_id: str, simulation: Simulation) -> dict[str, Any]:
    state = simulation.engine.state
    if state is None:
        raise ValueError("Simulation has not been initialized")

    rounds: dict[str, list[dict[str, Any]]] = {}
    for round_number, summary in sorted(simulation.engine.round_summaries.items()):
        rounds[str(round_number)] = [
            _record_data(record, state) for record in summary.allotments
        ]

    pending = []
    for applicant_id, record in sorted(state.current_allotments.items()):
        applicant = state.applicants[applicant_id]
        if (
            record.round_number == state.current_round
            and applicant.status == ApplicantStatus.ALLOTTED
        ):
            pending.append(
                {
                    "applicant_id": applicant_id,
                    "name": applicant.name,
                    "school_id": record.school_id,
                    "preference_rank": record.preference_rank,
                    "lottery_rank": record.lottery_rank,
                }
            )

    waitlists = []
    for school_id in sorted(state.schools):
        entries = []
        for entry in state.ranked_pools[school_id]:
            applicant = state.applicants[entry.applicant_id]
            entries.append(
                {
                    "rank": entry.lottery_rank,
                    "applicant_id": entry.applicant_id,
                    "name": applicant.name,
                    "preference_rank": entry.preference_rank,
                    "distance_km": entry.distance_km,
                    "distance_band": entry.distance_band.name,
                    "priority": entry.precedence_group.label,
                    "status": applicant.status.value,
                    "active": entry.applicant_id
                    in state.active_waitlists[school_id],
                }
            )
        waitlists.append(
            {
                "school_id": school_id,
                "name": state.schools[school_id].name,
                "entries": entries,
            }
        )

    seat_matrices = []
    for school_id in sorted(state.seat_matrices):
        matrix = state.seat_matrices[school_id]
        seat_matrices.append(
            {
                "school_id": school_id,
                "entry_class": matrix.entry_class.value,
                "intake": matrix.total_intake,
                "reserved": matrix.total_reserved,
                "initial": {
                    bucket.value: matrix.initial_quota[bucket]
                    for bucket in SeatBucket
                },
                "available": {
                    bucket.value: matrix.available[bucket]
                    for bucket in SeatBucket
                },
                "filled": {
                    bucket.value: matrix.filled[bucket]
                    for bucket in SeatBucket
                },
                "converted": {
                    bucket.value: matrix.converted_to_general.get(bucket, 0)
                    for bucket in (SeatBucket.SC, SeatBucket.ST)
                },
                "lapsed": matrix.total_lapsed(),
            }
        )

    applicants = [
        {
            "applicant_id": applicant.applicant_id,
            "name": applicant.name,
            "category": applicant.category,
            "eligible": applicant.is_eligible,
            "status": applicant.status.value,
            "reason": applicant.ineligibility_reason,
            "preferences": applicant.preferences,
        }
        for applicant in sorted(
            state.applicants.values(), key=lambda item: item.applicant_id
        )
    ]

    return {
        "session_id": session_id,
        "seed": state.seed,
        "current_round": state.current_round,
        "closed": simulation.closed,
        "has_reporting_data": bool(simulation.sample_events),
        "use_sample_reporting": simulation.use_sample_reporting,
        "schools_count": len(state.schools),
        "applicants_count": len(state.applicants),
        "eligible_count": sum(a.is_eligible for a in state.applicants.values()),
        "reserved_seats": sum(m.total_reserved for m in state.seat_matrices.values()),
        "allotted_count": len(state.current_allotments),
        "pending": pending,
        "rounds": rounds,
        "waitlists": waitlists,
        "seat_matrices": seat_matrices,
        "applicants": applicants,
    }


class RTEWebHandler(BaseHTTPRequestHandler):
    server_version = "RTEAdmissionDemo/1.0"

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in {"/", "/index.html"}:
            self._send_file(WEB_ROOT / "index.html", "text/html; charset=utf-8")
            return
        if path == "/app.js":
            self._send_file(WEB_ROOT / "app.js", "text/javascript; charset=utf-8")
            return
        if path == "/styles.css":
            self._send_file(WEB_ROOT / "styles.css", "text/css; charset=utf-8")
            return
        if path.startswith("/api/sessions/"):
            session_id = path.rsplit("/", 1)[-1]
            with _SIMULATION_LOCK:
                simulation = _SIMULATIONS.get(session_id)
                if simulation is not None:
                    self._send_json(200, simulation_snapshot(session_id, simulation))
                    return
            self._send_json(404, {"error": "Simulation not found"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        try:
            data = self._read_json()
            path = urlparse(self.path).path
            if path == "/api/sessions":
                seed = data.get("seed")
                academic_year = data.get("academic_year", 2026)
                use_sample_reporting = data.get("use_sample_reporting", True)
                if not isinstance(seed, str):
                    raise ValueError("A lottery seed is required")
                if (
                    not isinstance(academic_year, int)
                    or isinstance(academic_year, bool)
                ):
                    raise ValueError("Academic year must be an integer")
                if not isinstance(use_sample_reporting, bool):
                    raise ValueError("use_sample_reporting must be a boolean")
                session_id, simulation = create_simulation(
                    seed,
                    academic_year=academic_year,
                    schools_csv=data.get("schools_csv"),
                    applicants_csv=data.get("applicants_csv"),
                    reporting_csv=data.get("reporting_csv"),
                    use_sample_reporting=use_sample_reporting,
                )
                self._send_json(
                    201, simulation_snapshot(session_id, simulation)
                )
                return

            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "api" and parts[1] == "sessions":
                session_id = parts[2]
                with _SIMULATION_LOCK:
                    simulation = _SIMULATIONS.get(session_id)
                    if simulation is None:
                        self._send_json(404, {"error": "Simulation not found"})
                        return
                    advance_simulation(
                        simulation,
                        events=data.get("events"),
                        use_sample_events=bool(data.get("use_sample_events", False)),
                    )
                    self._send_json(
                        200, simulation_snapshot(session_id, simulation)
                    )
                return
            self._send_json(404, {"error": "Not found"})
        except (ValueError, TypeError, KeyError, OSError) as error:
            self._send_json(400, {"error": str(error)})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "sessions":
            with _SIMULATION_LOCK:
                removed = _SIMULATIONS.pop(parts[2], None)
            if removed is None:
                self._send_json(404, {"error": "Simulation not found"})
            else:
                self._send_json(200, {"deleted": True})
            return
        self._send_json(404, {"error": "Not found"})

    def _read_json(self) -> dict[str, Any]:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length") from error
        if content_length < 0 or content_length > MAX_REQUEST_BYTES:
            raise ValueError("Request body exceeds the 10 MB limit")
        body = self.rfile.read(content_length)
        data = json.loads(body.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object")
        return data

    def _send_file(self, path: Path, content_type: str) -> None:
        try:
            content = path.read_bytes()
        except OSError:
            self._send_json(404, {"error": "Frontend asset not found"})
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:",
        )
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        content = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format_string: str, *args: Any) -> None:
        super().log_message(format_string, *args)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Start the local RTE admission lottery web demo"
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    if args.host not in {"127.0.0.1", "localhost"}:
        parser.error("The demo server may only bind to localhost")
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")

    server = ThreadingHTTPServer((args.host, args.port), RTEWebHandler)
    print(f"RTE admission demo available at http://{args.host}:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping RTE admission demo.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
