# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from name_rules import (
    analyze_name,
    char_wuxing,
    compute_wuge,
    detect_surname,
    name_distribution,
    name_combination_suggestions,
    name_suggestions,
    wuge_luck,
)
from name_phonetic import phonetic_note, shape_note
from data_kb import KANGXI_STROKES, KANGXI_STROKES_EXT, NAME_S2T


class TestDetectSurname(unittest.TestCase):
    def test_single(self):
        self.assertEqual(detect_surname(["张", "三"]), (1, "张"))

    def test_compound(self):
        self.assertEqual(detect_surname(["欧", "阳", "锋"]), (2, "欧阳"))

    def test_empty(self):
        self.assertEqual(detect_surname([]), (1, ""))


class TestCharWuxing(unittest.TestCase):
    def test_known_char(self):
        self.assertEqual(char_wuxing("王"), ("土", 4))

    def test_kangxi_override(self):
        self.assertEqual(char_wuxing("王", stroke_system="康熙"), ("土", 4))

    def test_radical_character_resolves_from_dict(self):
        self.assertEqual(char_wuxing("水"), ("水", 4))

    def test_extended_dict_covers_common_name_chars(self):
        self.assertEqual(char_wuxing("沐"), ("水", 7))
        self.assertEqual(char_wuxing("梓"), ("木", 11))
        self.assertEqual(char_wuxing("铭", stroke_system="康熙"), ("金", 14))

    def test_wuxing_school_toggle(self):
        self.assertEqual(char_wuxing("李", "简体", "手工校订"), ("木", 7))
        self.assertEqual(char_wuxing("李", "简体", "顺时字典"), ("火", 7))
        self.assertEqual(char_wuxing("明", "简体", "手工校订"), ("火", 8))
        self.assertEqual(char_wuxing("明", "简体", "顺时字典"), ("水", 8))


class TestKangxiStrokesData(unittest.TestCase):
    def test_shunshi_kangxi_values(self):
        self.assertEqual(KANGXI_STROKES["张"], 11)
        self.assertEqual(KANGXI_STROKES["陈"], 16)
        self.assertEqual(KANGXI_STROKES["王"], 4)

    def test_extended_entries_loaded(self):
        self.assertEqual(KANGXI_STROKES["沐"], 8)
        self.assertEqual(KANGXI_STROKES["張"], 11)
        self.assertGreater(len(KANGXI_STROKES), 1000)

    def test_all_entries_valid(self):
        for character, strokes in KANGXI_STROKES.items():
            self.assertEqual(len(character), 1)
            self.assertIsInstance(strokes, int)
            self.assertGreaterEqual(strokes, 1)
            self.assertLessEqual(strokes, 64)


class TestNameS2T(unittest.TestCase):
    def test_simplified_name_char_uses_traditional_stroke(self):
        self.assertEqual(char_wuxing("铭", stroke_system="康熙")[1], 14)
        self.assertEqual(char_wuxing("钰", stroke_system="康熙")[1], 13)
        self.assertEqual(char_wuxing("辉", stroke_system="康熙")[1], 15)

    def test_kangxi_stroke_uses_shunshi_dict(self):
        self.assertEqual(char_wuxing("涵", stroke_system="康熙")[1], 12)
        self.assertEqual(char_wuxing("张", stroke_system="康熙")[1], 11)

    def test_s2t_targets_exist_in_full_table(self):
        for simplified, traditional in NAME_S2T.items():
            self.assertEqual(len(simplified), 1)
            self.assertEqual(len(traditional), 1)
            self.assertIn(traditional, KANGXI_STROKES_EXT)


class TestComputeWuge(unittest.TestCase):
    def test_single_two_chars(self):
        self.assertEqual(
            compute_wuge(["张", "伟"], [8, 11], 1),
            {"天格": 9, "人格": 19, "地格": 12, "外格": 2, "总格": 19},
        )

    def test_single_three_chars(self):
        self.assertEqual(
            compute_wuge(["张", "三", "丰"], [8, 3, 4], 1),
            {"天格": 9, "人格": 11, "地格": 7, "外格": 5, "总格": 15},
        )

    def test_compound_three_chars(self):
        self.assertEqual(
            compute_wuge(["欧", "阳", "锋"], [8, 6, 12], 2),
            {"天格": 14, "人格": 18, "地格": 13, "外格": 2, "总格": 26},
        )

    def test_compound_four_chars(self):
        self.assertEqual(
            compute_wuge(["欧", "阳", "小", "明"], [8, 6, 3, 8], 2),
            {"天格": 14, "人格": 9, "地格": 11, "外格": 9, "总格": 25},
        )

    def test_unknown_stroke_returns_none(self):
        self.assertIsNone(compute_wuge(["张", "沐"], [8, None], 1))

    def test_single_four_chars_returns_none(self):
        self.assertIsNone(compute_wuge(["张", "三", "丰", "四"], [8, 3, 4, 5], 1))


class TestAnalyzeName(unittest.TestCase):
    def setUp(self):
        self.xishen = {"favorite": {"金", "土"}, "avoid": {"水", "木"}}

    def test_single_surname_structure(self):
        r = analyze_name("张伟", self.xishen)
        self.assertEqual(r["chars"], ["张", "伟"])
        self.assertEqual(r["surname"], "张")
        self.assertEqual(r["given"], "伟")
        self.assertIsInstance(r["wuge"], dict)
        self.assertEqual(len(r["rows"]), 2)
        self.assertIn(r["overall"], (
            "姓名整体偏向补益喜用，较贴合八字用神。",
            "姓名整体偏带忌神，宜结合大运流年看是否可解。",
            "姓名与喜忌关系偏中性，影响不明显。",
        ))

    def test_rows_include_radical(self):
        r = analyze_name("张伟", self.xishen)
        self.assertEqual(r["rows"][0]["部首"], "弓")
        self.assertEqual(r["rows"][1]["部首"], "亻")

    def test_result_includes_settings(self):
        r = analyze_name("张伟", self.xishen, stroke_system="康熙", wuxing_school="顺时字典")
        self.assertEqual(r["stroke_system"], "康熙")
        self.assertEqual(r["wuxing_school"], "顺时字典")

    def test_kangxi_corrections_are_locked(self):
        r = analyze_name("陈涵", self.xishen, stroke_system="康熙")
        self.assertEqual(r["rows"][0]["字"], "陈")
        self.assertEqual(r["rows"][0]["部首"], "阝")
        self.assertEqual(r["rows"][0]["笔画"], "16")
        self.assertEqual(r["rows"][1]["字"], "涵")
        self.assertEqual(r["rows"][1]["部首"], "氵")
        self.assertEqual(r["rows"][1]["笔画"], "12")

    def test_compound_surname(self):
        r = analyze_name("欧阳锋", self.xishen)
        self.assertEqual(r["surname"], "欧阳")
        self.assertEqual(r["surname_len"], 2)
        self.assertEqual(r["given"], "锋")

    def test_compound_surname_no_given_warns(self):
        r = analyze_name("欧阳", self.xishen)
        self.assertTrue(any("没有名字" in w for w in r["warnings"]))
        self.assertIsNone(r["wuge"])

    def test_single_char_warns(self):
        r = analyze_name("张", self.xishen)
        self.assertTrue(any("缺少名字" in w for w in r["warnings"]))
        self.assertIsNone(r["wuge"])

    def test_four_char_single_surname_warns(self):
        r = analyze_name("张三丰四", self.xishen)
        self.assertTrue(any("4 字及以上" in w for w in r["warnings"]))
        self.assertIsNone(r["wuge"])

    def test_five_char_compound_surname_warns(self):
        r = analyze_name("欧阳小小明", self.xishen)
        self.assertTrue(any("5 字及以上" in w for w in r["warnings"]))
        self.assertIsNone(r["wuge"])


class TestNameSuggestions(unittest.TestCase):
    def test_prefers_favorite_and_excludes_used_and_avoid(self):
        rows = name_suggestions(
            ["张", "伟"],
            favorite=["金", "土"],
            avoid=["水", "木"],
            limit=50,
        )
        self.assertTrue(rows)
        for row in rows:
            self.assertIn(row["五行"], {"金", "土"})
            self.assertNotIn(row["字"], {"张", "伟"})


class TestNameCombinationSuggestions(unittest.TestCase):
    def test_combines_surname_with_favorite_and_wuge(self):
        combos = name_combination_suggestions(
            ["张", "伟"],
            favorite=["金", "土"],
            avoid=["水", "木"],
            stroke_system="简体",
        )
        self.assertTrue(combos)
        for combo in combos:
            self.assertTrue(combo["名"])
            self.assertTrue(combo["五格"])
            self.assertIn("音律", combo)
            for ch in combo["名"]:
                wx, _stroke = char_wuxing(ch, "简体")
                self.assertIn(wx, {"金", "土"})
            self.assertNotIn("伟", combo["名"])


class TestNamePhonetic(unittest.TestCase):
    def test_rhyme(self):
        self.assertEqual(phonetic_note(["明", "静"]), "叠韵")

    def test_alliteration(self):
        self.assertEqual(phonetic_note(["伟", "文"]), "双声")


class TestNameShape(unittest.TestCase):
    def test_same_water_radical(self):
        self.assertEqual(shape_note(["涛", "海"]), "同旁水")

    def test_same_heart_radical(self):
        self.assertEqual(shape_note(["思", "志"]), "同旁心")

    def test_same_speech_radical(self):
        self.assertEqual(shape_note(["诺", "诗"]), "同旁讠")

    def test_same_spirit_radical(self):
        self.assertEqual(shape_note(["福", "禄"]), "同旁礻")

    def test_no_shared_radical(self):
        self.assertEqual(shape_note(["伟", "文"]), "")


class TestNameDistribution(unittest.TestCase):
    def test_counts_relation_and_wuxing(self):
        rows = [
            {"字": "张", "五行": "火", "关系": "中和/未定"},
            {"字": "伟", "五行": "土", "关系": "补益喜用"},
            {"字": "磊", "五行": "土", "关系": "补益喜用"},
        ]
        relation_counts, wx_counts = name_distribution(rows)
        self.assertEqual(relation_counts["补益喜用"], 2)
        self.assertEqual(relation_counts["中和/未定"], 1)
        self.assertEqual(relation_counts["冲忌需注意"], 0)
        self.assertEqual(wx_counts["土"], 2)
        self.assertEqual(wx_counts["火"], 1)
        self.assertEqual(wx_counts["水"], 0)


class TestWugeLuck(unittest.TestCase):
    def test_known_luck(self):
        self.assertEqual(wuge_luck(1)["label"], "吉")
        self.assertIn("根基稳固", wuge_luck(1)["desc"])
        self.assertEqual(wuge_luck(81)["label"], "吉")
        self.assertEqual(wuge_luck(44)["label"], "凶")
        self.assertEqual(wuge_luck(38)["label"], "半吉")

    def test_out_of_range(self):
        self.assertIsNone(wuge_luck(0))
        self.assertIsNone(wuge_luck(82))


if __name__ == "__main__":
    unittest.main()
