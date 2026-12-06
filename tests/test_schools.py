# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import schools


class TestSchools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pairs = [("甲", "寅"), ("丙", "寅"), ("甲", "寅"), ("甲", "寅")]
        cls.outputs, cls.chart = schools.run_all_schools(cls.pairs)

    def test_five_schools(self):
        self.assertEqual(len(self.outputs), 5)
        self.assertEqual({o["school"] for o in self.outputs}, set(schools.SCHOOL_META))

    def test_ziping_golden(self):
        ziping = self.outputs[0]
        self.assertEqual(ziping["school"], "子平用神")
        self.assertEqual(ziping["身强弱"]["value"], "身强")
        self.assertEqual(set(ziping["用神"]["value"]), {"金", "火", "土"})
        self.assertIn(ziping["格局"]["value"], {"正官格", "七杀格", "正财格", "偏财格", "正印格", "偏印格", "食神格", "伤官格", "建禄格", "月刃格", "月令主气"})

    def test_wangshuai_distinct(self):
        ws = next(o for o in self.outputs if o["school"] == "旺衰")
        self.assertEqual(ws["用神"]["value"], ["金"])

    def test_verdicts_valid(self):
        for key in schools.SCHOOL_META:
            v = schools.school_verdict(key, self.chart, "庚申")
            self.assertIn(v, ("吉", "平", "凶"))


class TestVote(unittest.TestCase):
    def test_consensus_high(self):
        outputs = [
            {"school": "A", "d": {"value": "x", "basis": ""}},
            {"school": "B", "d": {"value": "x", "basis": ""}},
            {"school": "C", "d": {"value": "y", "basis": ""}},
        ]
        vote = schools.categorical_vote(outputs, "d", {"A": 1.0, "B": 1.0, "C": 1.0})
        self.assertEqual(vote["winner"], "x")
        self.assertAlmostEqual(vote["confidence"], 2 / 3, places=3)
        self.assertEqual(len(vote["contradictions"]), 1)
        self.assertEqual(schools.level_from_confidence(vote["confidence"], vote["voter_count"]), "高")

    def test_all_disagree_low(self):
        outputs = [
            {"school": "A", "d": {"value": "x", "basis": ""}},
            {"school": "B", "d": {"value": "y", "basis": ""}},
            {"school": "C", "d": {"value": "z", "basis": ""}},
        ]
        vote = schools.categorical_vote(outputs, "d", {"A": 1.0, "B": 1.0, "C": 1.0})
        self.assertAlmostEqual(vote["confidence"], 1 / 3, places=3)
        self.assertEqual(len(vote["contradictions"]), 2)
        self.assertEqual(schools.level_from_confidence(vote["confidence"], vote["voter_count"]), "低")

    def test_yongshen_consensus(self):
        outputs = [
            {"school": "子平", "用神": {"value": ["金", "火", "土"]}},
            {"school": "调候", "用神": {"value": ["火"]}},
        ]
        ys = schools.yongshen_consensus(outputs, {"子平": 1.0, "调候": 1.0})
        self.assertEqual(ys["support"]["火"], 2.0)
        self.assertEqual(ys["support"]["金"], 1.0)


if __name__ == "__main__":
    unittest.main()
