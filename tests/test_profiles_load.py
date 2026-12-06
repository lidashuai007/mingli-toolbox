# -*- coding: utf-8 -*-
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
from streamlit.testing.v1 import AppTest


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestProfileLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()
        cls.form = {
            "历法": "农历",
            "年": 1990,
            "月": 5,
            "日": 5,
            "时": 23,
            "分": 30,
            "闰月": True,
            "省": "广东",
            "市": "广州",
            "区": "天河",
            "真太阳时": True,
            "经度": 113.32,
            "性别": "女",
            "子时": "早子时",
            "时区": "UTC+8（北京 / 新加坡）",
            "姓名": "测试载入",
        }
        cls.hid = db.save_history(
            "八字",
            {"schema_version": 1, "姓名": "测试载入", "form": cls.form},
            name="测试载入",
            category="回归",
            note="载入回填",
        )
        cls.at = AppTest.from_file(
            os.path.join(PROJECT_ROOT, "main.py"),
            default_timeout=240,
        )
        cls.at.run()
        cls.at.session_state["active_module"] = "📁 命例档案"
        cls.at.run()

    @classmethod
    def tearDownClass(cls):
        db.delete_history(cls.hid)

    def test_load_backfills_form(self):
        btn = self.at.get_by_key(f"prof_load_{self.hid}")
        self.assertIsNotNone(btn)
        btn.click()
        self.at.run()
        ss = self.at.session_state
        self.assertEqual(ss["in_cal_type"], "农历")
        self.assertEqual(ss["in_date"], datetime.date(1990, 5, 5))
        self.assertEqual(ss["in_time"], datetime.time(23, 30))
        self.assertTrue(ss["in_leap_month"])
        self.assertEqual(ss["in_province"], "广东")
        self.assertEqual(ss["in_city"], "广州")
        self.assertEqual(ss["in_district"], "天河")
        self.assertTrue(ss["in_true_solar"])
        self.assertAlmostEqual(ss["in_longitude"], 113.32, places=5)
        self.assertEqual(ss["in_gender"], "女")
        self.assertEqual(ss["in_zi_mode"], "早子时")
        self.assertEqual(ss["in_timezone"], "UTC+8（北京 / 新加坡）")
        self.assertEqual(ss["name_input"], "测试载入")


if __name__ == "__main__":
    unittest.main()
