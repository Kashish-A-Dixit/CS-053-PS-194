
from student_module.student_details import create_applicant
from student_module.eligibility import check_eligibility
from student_module.distance import calculate_distance, get_distance_band

# Step 1: Create student application
student = create_applicant(
    applicant_id="A101",
    name="Rahul",
    date_of_birth="2021-12-15",
    entry_class="LKG",
    category="WEAKER_SECTION",
    annual_income=250000,
    documents={
        "income_certificate": True,
        "category_certificate": True
    },
    home_latitude=12.9000,
    home_longitude=77.5000,
    preferences=["S01", "S02", "S03"]
)

# Step 2: Check eligibility
eligibility = check_eligibility(student, 2026)

# Step 3: Calculate distance to a school
distance = calculate_distance(
    student["home_latitude"],
    student["home_longitude"],
    12.9100,
    77.5000
)

distance_band = get_distance_band(distance)

# Step 4: Display complete report
print("\nSTUDENT APPLICATION REPORT")
print("--------------------------")
print("Student:", student["name"])
print("Eligibility:", eligibility["status"])
print("Age:", eligibility["age"])
print("Distance:", round(distance, 2), "km")
print("Distance Band:", distance_band)
print("Preferences:", student["preferences"])
print("Reasons:", eligibility["reasons"])
