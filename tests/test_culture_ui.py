# -*- coding: utf-8 -*-
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import culture_ui


class TestCultureUI(unittest.TestCase):
    def test_fixed_date_returns_greeting(self):
        msg = culture_ui.cultural_greeting(datetime.date(2024, 1, 15), time_zhi="午")
        self.assertIn("今日农历", msg)
        self.assertIn("节气", msg)
        self.assertIn("小寒", msg)
        self.assertIn("日中午时", msg)

    def test_greeting_accepts_datetime(self):
        msg = culture_ui.cultural_greeting(datetime.datetime(2024, 1, 15, 12, 0), time_zhi="午")
        self.assertIn("今日农历", msg)

    def test_greeting_none_falls_back_to_today(self):
        msg = culture_ui.cultural_greeting(None)
        self.assertIsInstance(msg, str)
        self.assertTrue(len(msg) > 0)
        self.assertIn("今日农历", msg)

    def test_solar_terms_complete(self):
        terms = culture_ui.list_solar_term_greetings()
        self.assertEqual(len(terms), 24)
        for name, text in terms.items():
            self.assertIsInstance(name, str)
            self.assertIsInstance(text, str)
            self.assertTrue(len(text) > 0)

    def test_hours_complete(self):
        hours = culture_ui.list_hour_greetings()
        self.assertEqual(len(hours), 12)
        for name, text in hours.items():
            self.assertIn(name, "子丑寅卯辰巳午未申酉戌亥")
            self.assertTrue(len(text) > 0)

    def test_unknown_hour_falls_back_safely(self):
        msg = culture_ui.cultural_greeting(datetime.date(2024, 1, 15), time_zhi="不存在的时辰")
        self.assertIn("今日农历", msg)


if __name__ == "__main__":
    unittest.main()
