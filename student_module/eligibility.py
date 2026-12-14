
from datetime import date


def calculate_age(date_of_birth, reference_date):
    """
    Calculate completed age on the given reference date.
    """

    age = reference_date.year - date_of_birth.year

    if (reference_date.month, reference_date.day) < (
        date_of_birth.month, date_of_birth.day
    ):
        age -= 1

    return age


def check_eligibility(applicant, academic_year):
    """
    Check student eligibility according to the capstone rules.
    Age is calculated on 1 June of the academic year.
    """

    reasons = []

    # Step 1: Get the reference date
    reference_date = date(academic_year, 6, 1)

    # Step 2: Get student information
    dob = applicant["date_of_birth"]
    entry_class = applicant["entry_class"]
    category = applicant["category"]
    income = applicant["annual_income"]
    documents = applicant["documents"]

    # Step 3: Calculate age
    age = calculate_age(dob, reference_date)

    # Step 4: Check age eligibility
    if entry_class == "LKG":
        if not 4 <= age < 5:
            reasons.append("Age is not eligible for LKG")

    elif entry_class == "CLASS_1":
        if not 6 <= age < 7:
            reasons.append("Age is not eligible for Class 1")

    else:
        reasons.append("Invalid entry class")

    # Step 5: Check income eligibility
    disadvantaged = (
        category in {
            "SC",
            "ST",
            "ORPHAN",
            "CWSN",
            "CHILD_WITH_SPECIAL_NEEDS",
            "HIV_AFFECTED",
        }
        or applicant.get("is_cwsn", False)
        or applicant.get("is_orphan", False)
        or applicant.get("is_hiv_affected", False)
    )
    if category == "WEAKER_SECTION" and not disadvantaged:
        if income > 350000:
            reasons.append("Family income exceeds Rs. 3,50,000")

    # Other listed disadvantaged categories have no income ceiling.

    # Step 6: Check document verification
    if not documents:
        reasons.append("Document information is missing")

    elif not all(documents.values()):
        reasons.append("One or more documents failed verification")

    # Step 7: Return the result
    if reasons:
        return {
            "status": "INELIGIBLE",
            "age": age,
            "reasons": reasons
        }

    return {
        "status": "ELIGIBLE",
        "age": age,
        "reasons": ["All applicable eligibility checks passed"]
    }
