# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db
from streamlit.testing.v1 import AppTest


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestProfileBatchArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        db.init_db()
        cls.ids = [
            db.save_history(
                "八字",
                {"schema_version": 1, "姓名": "批量归档甲"},
                name="批量归档甲",
                category="批量归档测试",
                note="回归",
            ),
            db.save_history(
                "姓名",
                {"schema_version": 1, "姓名": "批量归档乙"},
                name="批量归档乙",
                category="批量归档测试",
                note="回归",
            ),
        ]
        cls.at = AppTest.from_file(
            os.path.join(PROJECT_ROOT, "main.py"),
            default_timeout=240,
        )
        cls.at.run()
        cls.at.session_state["active_module"] = "📁 命例档案"
        cls.at.run()

    @classmethod
    def tearDownClass(cls):
        for hid in cls.ids:
            db.delete_history(hid)

    def test_01_batch_archive_controls_exist_without_exception(self):
        self.assertEqual(len(self.at.exception), 0)
        ms = self.at.get_by_key("profile_bulk_archive")
        self.assertIsNotNone(ms)
        self.assertIsNotNone(self.at.get_by_key("profile_archive_all_btn"))

    def test_02_batch_archive_action_marks_selected_rows(self):
        ms = self.at.get_by_key("profile_bulk_archive")
        ms.set_value(self.ids)
        self.at.run()
        btn = self.at.get_by_key("profile_bulk_archive_btn")
        self.assertIsNotNone(btn)
        btn.click()
        self.at.run()
        for hid in self.ids:
            row = db.get_history(hid)
            self.assertIsNotNone(row)
            self.assertTrue(row["archived"])


if __name__ == "__main__":
    unittest.main()
