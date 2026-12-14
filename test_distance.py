import unittest

from student_module.distance import calculate_distance, get_distance_band


class DistanceTests(unittest.TestCase):
    def test_distance_is_zero_for_identical_coordinates(self):
        self.assertAlmostEqual(0.0, calculate_distance(12.9, 77.5, 12.9, 77.5))

    def test_band_edges_include_one_and_six_kilometres(self):
        self.assertEqual("BAND_1", get_distance_band(1.0))
        self.assertEqual("BAND_2", get_distance_band(1.0001))
        self.assertEqual("BAND_3", get_distance_band(6.0))
        self.assertEqual("NOT_ELIGIBLE", get_distance_band(6.0001))


if __name__ == "__main__":
    unittest.main()
