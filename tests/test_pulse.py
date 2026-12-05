import unittest
from pulse_check import calculate_p95


class TestPulseCheck(unittest.TestCase):
    def test_p95_single_value(self):
        self.assertEqual(calculate_p95([120.5]), 120.5)

    def test_p95_multiple_values(self):
        data = [10.0, 20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0, 100.0]
        self.assertEqual(calculate_p95(data), 90.0)


if __name__ == "__main__":
    unittest.main()
