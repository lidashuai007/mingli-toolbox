# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bazi_export import liunian_rows_to_csv, liunian_rows_to_markdown


class TestBaziExport(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "年份": 2026,
                "年龄": 37,
                "干支": "丙午",
                "十神": "正官",
                "五行": "火",
                "喜忌": "喜",
                "白话提示": "正官运，事业可期。",
            }
        ]

    def test_csv_has_header_and_value(self):
        csv_text = liunian_rows_to_csv(self.rows)
        self.assertIn("年份,年龄,干支,十神,五行,喜忌,白话提示", csv_text)
        self.assertIn("2026", csv_text)
        self.assertIn("正官运", csv_text)

    def test_markdown_has_table(self):
        md = liunian_rows_to_markdown(self.rows)
        self.assertIn("# 八字流年详批导出", md)
        self.assertIn("| 年份 | 年龄 | 干支 | 十神 | 五行 | 喜忌 | 白话提示 |", md)
        self.assertIn("| 2026 | 37 | 丙午 | 正官 | 火 | 喜 | 正官运，事业可期。 |", md)


if __name__ == "__main__":
    unittest.main()
