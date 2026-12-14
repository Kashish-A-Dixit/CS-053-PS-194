
from datetime import date
import math


def create_applicant(
    applicant_id,
    name,
    date_of_birth,
    entry_class,
    category,
    annual_income,
    documents,
    home_latitude,
    home_longitude,
    preferences
):
    # Check student name
    if not name or not name.strip():
        raise ValueError("Student name cannot be empty")

    # Check date format
    try:
        date_of_birth = date.fromisoformat(date_of_birth)
    except ValueError:
        raise ValueError("Date of birth must be in YYYY-MM-DD format")

    # Check entry class
    if entry_class not in ["LKG", "CLASS_1"]:
        raise ValueError("Entry class must be LKG or CLASS_1")

    # Check category
    allowed_categories = [
        "WEAKER_SECTION",
        "SC",
        "ST",
        "ORPHAN",
        "CWSN",
        "CHILD_WITH_SPECIAL_NEEDS",
        "HIV_AFFECTED"
    ]

    if category not in allowed_categories:
        raise ValueError("Invalid student category")

    # Check annual income
    if (
        not isinstance(annual_income, (int, float))
        or isinstance(annual_income, bool)
        or not math.isfinite(annual_income)
        or annual_income < 0
    ):
        raise ValueError("Invalid annual income")

    # Check documents
    if not isinstance(documents, dict) or not documents:
        raise ValueError("Document information is required")

    if not all(isinstance(value, bool) for value in documents.values()):
        raise ValueError("Document verification must be True or False")

    # Check home coordinates
    if (
        not isinstance(home_latitude, (int, float))
        or isinstance(home_latitude, bool)
        or not math.isfinite(home_latitude)
        or not -90 <= home_latitude <= 90
    ):
        raise ValueError("Invalid home latitude")

    if (
        not isinstance(home_longitude, (int, float))
        or isinstance(home_longitude, bool)
        or not math.isfinite(home_longitude)
        or not -180 <= home_longitude <= 180
    ):
        raise ValueError("Invalid home longitude")

    # Check school preferences
    if not isinstance(preferences, list) or not 1 <= len(preferences) <= 5:
        raise ValueError("Select between 1 and 5 schools")

    if any(not isinstance(school, str) or not school.strip() for school in preferences):
        raise ValueError("Invalid school preference")

    if len(set(preferences)) != len(preferences):
        raise ValueError("Duplicate school preferences are not allowed")

    # Create applicant record
    applicant = {
        "applicant_id": applicant_id,
        "name": name.strip(),
        "date_of_birth": date_of_birth,
        "entry_class": entry_class,
        "category": category,
        "annual_income": annual_income,
        "documents": documents,
        "home_latitude": float(home_latitude),
        "home_longitude": float(home_longitude),
        "preferences": preferences
    }

    return applicant
