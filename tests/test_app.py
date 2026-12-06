# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from streamlit.testing.v1 import AppTest


class TestStreamlitRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.at = AppTest.from_file(
            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py"),
            default_timeout=240,
        )
        cls.at.run()

    def test_no_exceptions(self):
        self.assertEqual(len(self.at.exception), 0)

    def test_ten_tabs(self):
        self.assertEqual(len(self.at.tabs), 10)

    def test_home_dashboard_present(self):
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("首页总览" in v for v in markdown_values))
        self.assertTrue(any("module-card" in v for v in markdown_values))

    def test_home_hero_has_cultural_greeting(self):
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any("节气" in v for v in markdown_values))
        self.assertTrue(any("今日农历" in v for v in markdown_values))

    def test_wuxing_radar_rendered(self):
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any('viewBox="0 0 320 300"' in v for v in markdown_values))

    def test_pillar_luopan_rendered(self):
        markdown_values = [m.value for m in self.at.markdown]
        self.assertTrue(any('class="luopan"' in v for v in markdown_values))
        self.assertTrue(any('lp-center' in v for v in markdown_values))

    def test_sidebar_guide_and_faq_present(self):
        expander_labels = {e.label for e in self.at.expander}
        self.assertIn("📖 三步上手", expander_labels)
        self.assertIn("❓ 命理结果是绝对的吗？", expander_labels)
        self.assertIn("❓ 我的数据会上传吗？", expander_labels)

    def test_expected_controls_present(self):
        checkboxes = {c.label for c in self.at.checkbox}
        radios = {r.label for r in self.at.radio}
        self.assertIn("允许联网 AI 备用", checkboxes)
        self.assertIn("真太阳时修正（经度 + 均时差）", checkboxes)
        self.assertIn("子时流派（八字日柱）", radios)
        self.assertIn("界面模式", radios)

    def test_report_citation_locator_present(self):
        expander_labels = {e.label for e in self.at.expander}
        self.assertIn("📍 引用原文定位", expander_labels)
        self.assertTrue(any(label.startswith("报告·") for label in expander_labels))

    def test_liunian_table_has_detailed_plain_text(self):
        liunian_df = None
        for dataframe in self.at.dataframe:
            value = dataframe.value
            columns = list(getattr(value, "columns", []))
            if "白话提示" in columns and "干支" in columns:
                liunian_df = value
                break
        self.assertIsNotNone(liunian_df)
        first_tip = str(liunian_df.iloc[0]["白话提示"])
        self.assertIn("运：", first_tip)


if __name__ == "__main__":
    unittest.main()
