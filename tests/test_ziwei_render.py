# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ziwei_render import (
    decadal_branch_for_age,
    decadal_list_rows,
    trine_opposite,
    ziwei_export_html,
    ziwei_html,
    ziwei_yearly_grid_html,
    ziwei_yearly_trine_html,
)


def make_palace(branch, name="命宫", decadal=None):
    return {
        "name": name,
        "earthlyBranch": branch,
        "majorStars": [],
        "minorStars": [],
        "adjectiveStars": [],
        "decadal": decadal or {},
    }


class TestDecadalBranchForAge(unittest.TestCase):
    def test_age_within_range(self):
        result = {
            "palaces": [
                make_palace("子", "命宫", {"range": [3, 12]}),
                make_palace("丑", "迁移", {"range": [63, 72]}),
            ]
        }
        self.assertEqual(decadal_branch_for_age(result, 10), "子")
        self.assertEqual(decadal_branch_for_age(result, 70), "丑")

    def test_age_outside_ranges(self):
        result = {"palaces": [make_palace("子", "命宫", {"range": [3, 12]})]}
        self.assertIsNone(decadal_branch_for_age(result, 99))


class TestTrineOpposite(unittest.TestCase):
    def test_zi_trine(self):
        opposite, trines = trine_opposite("子")
        self.assertEqual(opposite, "午")
        self.assertEqual(set(trines), {"申", "辰"})


class TestZiweiHtmlHighlight(unittest.TestCase):
    def test_decadal_class(self):
        result = {"palaces": [make_palace("子", "命宫")]}
        html = ziwei_html(result, show_decadal=False, decadal_branch="子")
        self.assertIn('class="zw-cell decadal"', html)

    def test_selected_class(self):
        result = {"palaces": [make_palace("子", "命宫")]}
        html = ziwei_html(result, selected_branch="子", show_decadal=False)
        self.assertIn('class="zw-cell selected"', html)

    def test_mutagen_highlight_class(self):
        palace = make_palace("子", "命宫")
        palace["majorStars"] = [{"name": "天同", "mutagen": "忌"}]
        result = {"palaces": [palace]}
        html = ziwei_html(result, show_decadal=False, mutagen_highlight=True)
        self.assertIn('class="zw-cell mutagen-hit"', html)


class TestDecadalListRows(unittest.TestCase):
    def test_rows_are_normalized(self):
        result = {
            "decadalList": [
                {
                    "palaceName": "命宫",
                    "ageRange": [3, 12],
                    "yearRange": [2002, 2011],
                    "heavenlyStem": "癸",
                    "earthlyBranch": "未",
                    "mutagen": ["破军", "巨门"],
                },
                {
                    "palaceName": "兄弟",
                    "ageRange": [13, 22],
                    "yearRange": [2012, 2021],
                    "heavenlyStem": "壬",
                    "earthlyBranch": "午",
                    "mutagen": [],
                },
            ]
        }
        rows = decadal_list_rows(result)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["gz"], "癸未")
        self.assertEqual(rows[0]["age"], "3–12")
        self.assertEqual(rows[0]["mutagen"], "破军、巨门")
        self.assertEqual(rows[1]["mutagen"], "无")

    def test_export_contains_decadal_table(self):
        result = {
            "chineseDate": "庚辰 甲申 丙午 己丑",
            "fiveElementsClass": "木三局",
            "soul": "武曲",
            "body": "文昌",
            "palaces": [],
            "decadalList": [
                {
                    "palaceName": "命宫",
                    "ageRange": [3, 12],
                    "yearRange": [2002, 2011],
                    "heavenlyStem": "癸",
                    "earthlyBranch": "未",
                    "mutagen": ["破军", "巨门"],
                }
            ],
        }
        html = ziwei_export_html(result)
        self.assertIn("大限流转", html)
        self.assertIn("癸未", html)
        self.assertIn("3–12 岁", html)
        self.assertIn("大白话", html)
        self.assertIn("命宫主先天性格与命运主轴", html)

    def test_export_keeps_highlight_note(self):
        result = {
            "chineseDate": "庚辰 甲申 丙午 己丑",
            "fiveElementsClass": "木三局",
            "soul": "武曲",
            "body": "文昌",
            "palaces": [],
            "decadalList": [],
        }
        html = ziwei_export_html(result, selected_branch="子", decadal_branch="丑")
        self.assertIn("导出时保留高亮", html)
        self.assertIn("所选宫位", html)
        self.assertIn("当前大限", html)

    def test_export_mutagen_highlight_note(self):
        result = {
            "chineseDate": "庚辰 甲申 丙午 己丑",
            "fiveElementsClass": "木三局",
            "soul": "武曲",
            "body": "文昌",
            "palaces": [],
            "decadalList": [],
        }
        html = ziwei_export_html(result, mutagen_highlight=True)
        self.assertIn("四化星", html)

    def test_export_contains_yearly_table(self):
        result = {
            "chineseDate": "庚辰 甲申 丙午 己丑",
            "fiveElementsClass": "木三局",
            "soul": "武曲",
            "body": "文昌",
            "palaces": [
                make_palace("卯", "命宫"),
                make_palace("辰", "父母"),
            ],
            "decadalList": [],
            "yearly": {
                "heavenlyStem": "丙",
                "earthlyBranch": "午",
                "index": 1,
                "palaceNames": ["命宫", "父母"],
                "mutagen": ["天同", "天机", "文昌", "廉贞"],
                "stars": [["流禄"], ["流羊"]],
            },
        }
        html = ziwei_export_html(result)
        self.assertIn("流年盘", html)
        self.assertIn("丙午年", html)
        self.assertIn("天同化禄", html)
        self.assertIn("流羊", html)

    def test_yearly_trine_html_has_self_and_opposite(self):
        result = {
            "yearly": {
                "heavenlyStem": "丙",
                "earthlyBranch": "午",
                "index": 4,
                "palaceNames": [
                    "财帛", "子女", "夫妻", "兄弟", "命宫", "父母",
                    "福德", "田宅", "官禄", "仆役", "迁移", "疾厄",
                ],
                "mutagen": ["天同"],
                "stars": [["流禄"], [], [], [], ["流羊"], [], [], [], [], [], [], []],
            },
            "palaces": [
                {"name": "命宫", "earthlyBranch": "午", "majorStars": [], "minorStars": [], "adjectiveStars": []},
                {"name": "迁移", "earthlyBranch": "子", "majorStars": [], "minorStars": [], "adjectiveStars": []},
            ],
        }
        html = ziwei_yearly_trine_html(result, "命宫")
        self.assertIn("流年三方四正", html)
        self.assertIn("命宫", html)
        self.assertIn("迁移", html)
        self.assertIn("午", html)
        self.assertIn("子", html)

    def test_yearly_grid_html_renders_cells(self):
        result = {
            "yearly": {
                "heavenlyStem": "丙",
                "earthlyBranch": "午",
                "index": 4,
                "palaceNames": [
                    "财帛", "子女", "夫妻", "兄弟", "命宫", "父母",
                    "福德", "田宅", "官禄", "仆役", "迁移", "疾厄",
                ],
                "mutagen": ["天同"],
                "stars": [["流禄"], [], [], [], ["流羊"], [], [], [], [], [], [], []],
            },
            "palaces": [
                {"name": "命宫", "earthlyBranch": "午", "majorStars": [], "minorStars": [], "adjectiveStars": []},
            ],
        }
        html = ziwei_yearly_grid_html(result, "命宫")
        self.assertIn("ziwei-grid", html)
        self.assertIn("流年盘", html)
        self.assertIn("命宫", html)
        self.assertIn("流羊", html)


if __name__ == "__main__":
    unittest.main()
