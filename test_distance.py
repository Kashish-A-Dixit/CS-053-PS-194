from student_module.distance import calculate_distance, get_distance_band

distance = calculate_distance(
    12.9000, 77.5000,
    12.9100, 77.5000
)

band = get_distance_band(distance)

print("DISTANCE REPORT")
print("----------------")
print("Distance:", round(distance, 2), "km")
print("Distance Band:", band)