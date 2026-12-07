# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ziwei_analysis import (
    decadal_plain,
    format_sihua,
    yearly_plain,
    yearly_palace_branches,
    yearly_trine_summary_lines,
)


class TestZiweiAnalysis(unittest.TestCase):
    def setUp(self):
        self.result = {
            "palaces": [
                {
                    "name": "命宫",
                    "earthlyBranch": "子",
                    "majorStars": [{"name": "天机"}, {"name": "太阴"}],
                },
                {"name": "财帛", "earthlyBranch": "丑", "majorStars": []},
            ]
        }

    def test_format_sihua(self):
        self.assertEqual(
            format_sihua(["破军", "巨门"]),
            "破军化禄（缘起、增加、机遇）；巨门化权（掌握、竞争、权力）",
        )

    def test_decadal_plain_has_palace_and_stars(self):
        decadal = {
            "palaceName": "命宫",
            "mutagen": ["破军", "巨门"],
        }
        text = decadal_plain(self.result, decadal)
        self.assertIn("命宫主先天性格与命运主轴", text)
        self.assertIn("天机、太阴", text)
        self.assertIn("破军化禄", text)
        self.assertIn("巨门化权", text)

    def test_decadal_plain_without_mutagen(self):
        decadal = {"palaceName": "财帛", "mutagen": []}
        text = decadal_plain(self.result, decadal)
        self.assertIn("四化不明显", text)

    def test_yearly_plain(self):
        result = {
            "yearly": {
                "palaceNames": ["财帛", "官禄", "命宫"],
                "index": 2,
                "mutagen": ["太阳", "武曲", "天同", "太阴"],
            }
        }
        text = yearly_plain(result, 2026, 37)
        self.assertIn("2026 年（约 37 虚岁）", text)
        self.assertIn("流年命宫在「命宫」", text)
        self.assertIn("太阳化禄", text)
        self.assertIn("太阴化忌", text)
        self.assertIn("见化忌", text)

    def test_yearly_palace_branches(self):
        result = {
            "yearly": {
                "palaceNames": [
                    "财帛", "子女", "夫妻", "兄弟", "命宫", "父母",
                    "福德", "田宅", "官禄", "仆役", "迁移", "疾厄",
                ],
                "index": 4,
                "earthlyBranch": "午",
            }
        }
        branches = yearly_palace_branches(result)
        self.assertEqual(branches[4], "午")
        self.assertEqual(branches[5], "未")
        self.assertEqual(branches[0], "寅")
        self.assertEqual(branches[3], "巳")
        self.assertEqual(branches[11], "丑")

    def test_yearly_trine_summary_lines(self):
        result = {
            "yearly": {
                "palaceNames": [
                    "财帛", "子女", "夫妻", "兄弟", "命宫", "父母",
                    "福德", "田宅", "官禄", "仆役", "迁移", "疾厄",
                ],
                "index": 4,
                "earthlyBranch": "午",
                "stars": [["流禄"], [], [], [], ["流羊"], [], [], [], [], [], [], []],
            }
        }
        lines = yearly_trine_summary_lines(result)
        self.assertTrue(lines[0].startswith("- 流年三方四正（命宫·午）"))
        joined = "\n".join(lines)
        self.assertIn("命宫（午）：流耀 流羊", joined)
        self.assertIn("迁移（子）", joined)
        self.assertIn("财帛（寅）", joined)


if __name__ == "__main__":
    unittest.main()
