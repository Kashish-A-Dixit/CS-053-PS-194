def calculate_seat_matrix(school):
    """Calculate an entry-class RTE seat quota using BR-01 rounding rules."""
    if not isinstance(school, dict):
        raise ValueError("School must be a school record")

    school_id = school.get("school_id")
    entry_class = school.get("entry_class")
    intake = school.get("total_intake")
    if not isinstance(school_id, str) or not school_id.strip():
        raise ValueError("School record must contain a valid school_id")
    if entry_class not in ("LKG", "CLASS_1"):
        raise ValueError("School record must contain a valid entry_class")
    if not isinstance(intake, int) or isinstance(intake, bool) or intake <= 0:
        raise ValueError("School record must contain a positive integer total_intake")

    reserved_seats = (intake + 3) // 4
    sc_seats = intake * 75 // 1000
    st_seats = intake * 15 // 1000
    other_rte_seats = reserved_seats - sc_seats - st_seats
    return {
        "school_id": school_id.strip(),
        "entry_class": entry_class,
        "total_intake": intake,
        "reserved_seats": reserved_seats,
        "sc_quota": sc_seats,
        "st_quota": st_seats,
        "other_rte_quota": other_rte_seats,
        "sc_converted_to_other_rte": 0,
        "st_converted_to_other_rte": 0,
        "other_rte_available_seats": other_rte_seats,
    }


def convert_unfilled_sc_st_seats(seat_matrix, unfilled_sc, unfilled_st, round_number):
    """Convert unfilled SC/ST quotas into the general RTE pool after round 2."""
    if not isinstance(seat_matrix, dict):
        raise ValueError("Seat matrix must be a seat-matrix record")
    for field, value in (("unfilled_sc", unfilled_sc), ("unfilled_st", unfilled_st)):
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError("{} must be a non-negative integer".format(field))
    if (
        not isinstance(round_number, int)
        or isinstance(round_number, bool)
        or not 1 <= round_number <= 3
    ):
        raise ValueError("Round number must be an integer from 1 to 3")

    sc_quota = seat_matrix.get("sc_quota")
    st_quota = seat_matrix.get("st_quota")
    other_quota = seat_matrix.get("other_rte_quota")
    quotas = (sc_quota, st_quota, other_quota)
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0 for value in quotas):
        raise ValueError("Seat matrix must contain valid SC, ST, and other RTE quotas")
    if unfilled_sc > sc_quota or unfilled_st > st_quota:
        raise ValueError("Unfilled seats cannot exceed the original SC/ST quotas")

    updated = dict(seat_matrix)
    if round_number == 2:
        updated["sc_converted_to_other_rte"] = unfilled_sc
        updated["st_converted_to_other_rte"] = unfilled_st
        updated["other_rte_available_seats"] = other_quota + unfilled_sc + unfilled_st
    return updated
