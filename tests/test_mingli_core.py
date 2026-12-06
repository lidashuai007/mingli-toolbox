# -*- coding: utf-8 -*-
import datetime
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mingli_core import equation_of_time_minutes, leap_month_of_year, resolve_birth_datetime


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOLDEN_FILE = os.path.join(PROJECT_ROOT, "tests", "fixtures", "golden_cases.json")


def four_pillars(eight):
    return " ".join(
        [eight.getYear(), eight.getMonth(), eight.getDay(), eight.getTime()]
    )


def load_golden_cases():
    with open(GOLDEN_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def run_bazi_case(case):
    inp = case["input"]
    kwargs = {
        k: v for k, v in inp.items()
        if k not in {"cal_type", "y", "mo", "d", "h", "mi"}
    }
    return resolve_birth_datetime(
        inp["cal_type"], inp["y"], inp["mo"], inp["d"], inp["h"], inp["mi"], **kwargs
    )


def assert_bazi_case(testcase, case):
    r = run_bazi_case(case)
    exp = case["expect"]
    if "y_used" in exp:
        testcase.assertEqual(
            (r["y_used"], r["mo_used"], r["d_used"]),
            (exp["y_used"], exp["mo_used"], exp["d_used"]),
        )
    if "h_used" in exp:
        testcase.assertEqual(r["h_used"], exp["h_used"])
    if "mi_used" in exp:
        testcase.assertEqual(r["mi_used"], exp["mi_used"])
    if "pillars" in exp:
        testcase.assertEqual(four_pillars(r["eight"]), exp["pillars"])
    if "day" in exp:
        testcase.assertEqual(r["eight"].getDay(), exp["day"])
    if "time" in exp:
        testcase.assertEqual(r["eight"].getTime(), exp["time"])
    if "solar_ymd" in exp:
        testcase.assertEqual(r["solar"].toYmd(), exp["solar_ymd"])
    if "solar_ymdhms" in exp:
        testcase.assertEqual(r["solar"].toYmdHms(), exp["solar_ymdhms"])


class TestBaziGoldenCases(unittest.TestCase):
    def test_golden_cases(self):
        cases = load_golden_cases()["bazi"]
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case=case["id"]):
                assert_bazi_case(self, case)


class TestLeapMonth(unittest.TestCase):
    def test_leap_second_month(self):
        self.assertEqual(leap_month_of_year(2023), 2)


class TestEquationOfTime(unittest.TestCase):
    def test_mid_june_near_zero(self):
        val = equation_of_time_minutes(datetime.datetime(2020, 6, 15, 12, 0, 0))
        self.assertLess(abs(val), 5.0)

    def test_november_positive(self):
        val = equation_of_time_minutes(datetime.datetime(2020, 11, 3, 12, 0, 0))
        self.assertGreater(val, 10.0)


class TestTimezoneOffset(unittest.TestCase):
    def test_utc8_offset_is_noop(self):
        r = resolve_birth_datetime(
            "公历", 1990, 6, 15, 10, 0,
            use_true_solar=False,
            tz_offset_minutes=480,
        )
        self.assertEqual((r["y_used"], r["mo_used"], r["d_used"]), (1990, 6, 15))
        self.assertEqual((r["h_used"], r["mi_used"]), (10, 0))

    def test_utc0_shift_to_eight_am(self):
        r = resolve_birth_datetime(
            "公历", 1990, 6, 15, 0, 0,
            use_true_solar=False,
            tz_offset_minutes=0,
        )
        self.assertEqual((r["y_used"], r["mo_used"], r["d_used"]), (1990, 6, 15))
        self.assertEqual((r["h_used"], r["mi_used"]), (8, 0))

    def test_utc_negative_crosses_day(self):
        r = resolve_birth_datetime(
            "公历", 1990, 6, 15, 1, 0,
            use_true_solar=False,
            tz_offset_minutes=-300,
        )
        self.assertEqual((r["y_used"], r["mo_used"], r["d_used"]), (1990, 6, 15))
        self.assertEqual((r["h_used"], r["mi_used"]), (14, 0))


if __name__ == "__main__":
    unittest.main()
