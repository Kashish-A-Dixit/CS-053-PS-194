
from student_module.student_details import create_applicant


# Create a sample student application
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

# Display the result
print("Student application created successfully!")
print(student)
