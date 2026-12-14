import math


ENTRY_CLASSES = ("LKG", "CLASS_1")


def create_school(
    school_id,
    name,
    entry_class,
    total_intake,
    latitude,
    longitude,
    neighbourhood_ward,
):
    """Validate and create a school record for its entry class."""
    if not isinstance(school_id, str) or not school_id.strip():
        raise ValueError("School ID cannot be empty")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("School name cannot be empty")
    if entry_class not in ENTRY_CLASSES:
        raise ValueError("Entry class must be LKG or CLASS_1")
    if (
        not isinstance(total_intake, int)
        or isinstance(total_intake, bool)
        or total_intake <= 0
    ):
        raise ValueError("Total intake must be a positive integer")
    if (
        not isinstance(latitude, (int, float))
        or isinstance(latitude, bool)
        or not math.isfinite(latitude)
        or not -90 <= latitude <= 90
    ):
        raise ValueError("Invalid school latitude")
    if (
        not isinstance(longitude, (int, float))
        or isinstance(longitude, bool)
        or not math.isfinite(longitude)
        or not -180 <= longitude <= 180
    ):
        raise ValueError("Invalid school longitude")
    if not isinstance(neighbourhood_ward, str) or not neighbourhood_ward.strip():
        raise ValueError("Neighbourhood ward cannot be empty")

    return {
        "school_id": school_id.strip(),
        "name": name.strip(),
        "entry_class": entry_class,
        "total_intake": total_intake,
        "latitude": float(latitude),
        "longitude": float(longitude),
        "neighbourhood_ward": neighbourhood_ward.strip(),
    }
