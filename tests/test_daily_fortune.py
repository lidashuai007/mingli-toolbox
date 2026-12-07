# -*- coding: utf-8 -*-
import datetime
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import daily_fortune


class TestDailyFortune(unittest.TestCase):
    def test_relation_liuhe(self):
        names = [n for n, _ in daily_fortune.relation_to_day("戌", "卯")]
        self.assertIn("六合", names)
        self.assertNotIn("相冲", names)

    def test_relation_chong(self):
        names = [n for n, _ in daily_fortune.relation_to_day("酉", "卯")]
        self.assertIn("相冲", names)

    def test_relation_sanhe(self):
        names = [n for n, _ in daily_fortune.relation_to_day("卯", "卯")]
        self.assertIn("三合", names)

    def test_animal_daily_rating(self):
        self.assertEqual(daily_fortune.animal_daily("狗", "卯")["rating"], "大吉")
        self.assertEqual(daily_fortune.animal_daily("鸡", "卯")["rating"], "凶")
        self.assertEqual(daily_fortune.animal_daily("兔", "卯")["rating"], "吉")

    def test_animal_daily_has_citation(self):
        dog = daily_fortune.animal_daily("狗", "卯")
        self.assertIn("六合", dog["cite"])
        rooster = daily_fortune.animal_daily("鸡", "卯")
        self.assertIn("沖", rooster["cite"])

    def test_daily_fortune_has_twelve_animals(self):
        result = daily_fortune.daily_fortune()
        self.assertEqual(len(result["animals"]), 12)
        self.assertEqual(
            [a["animal"] for a in result["animals"]],
            ["鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪"],
        )
        self.assertIn("yi", result["overview"])
        self.assertIn("ji", result["overview"])
        self.assertIn("day_gz", result["overview"])

    def test_daily_fortune_has_positions_and_xiu(self):
        result = daily_fortune.daily_fortune()
        positions = result["overview"]["positions"]
        self.assertEqual(
            set(positions),
            {"喜神", "财神", "福神", "阳贵", "阴贵"},
        )
        self.assertTrue(all(positions.values()))
        xiu = result["overview"]["xiu"]
        self.assertTrue(xiu["name"])
        self.assertIn(xiu["luck"], ("吉", "凶"))
        self.assertTrue(xiu["song"])

    def test_daily_fortune_deterministic(self):
        d = datetime.date(2026, 12, 7)
        self.assertEqual(daily_fortune.daily_fortune(d), daily_fortune.daily_fortune(d))

    def test_daily_fortune_has_zeji_classical_fields(self):
        ov = daily_fortune.daily_fortune()["overview"]
        self.assertIn("zhi_xing", ov)
        self.assertTrue(ov["zhi_xing"]["value"])
        self.assertIn("吉凶", ov["zhi_xing"]["info"])
        self.assertIn("说", ov["zhi_xing"]["info"])
        self.assertTrue(ov["zhi_xing"]["cite"])

        self.assertIn("tian_shen", ov)
        self.assertTrue(ov["tian_shen"]["name"])
        self.assertIn(ov["tian_shen"]["type"], ("黄道", "黑道"))
        self.assertTrue(ov["tian_shen"]["info"]["说"])

        self.assertIn("pengzu", ov)
        self.assertTrue(ov["pengzu"]["gan"]["text"])
        self.assertTrue(ov["pengzu"]["zhi"]["text"])
        self.assertTrue(ov["pengzu"]["cite"])

        self.assertTrue(ov["day_lu"]["text"])
        self.assertTrue(ov["day_na_yin"]["text"])
        self.assertTrue(ov["day_chong_shengxiao"])
        self.assertTrue(ov["day_sha"])

    def test_daily_fortune_zeji_known_date(self):
        d = datetime.date(2026, 12, 7)
        ov = daily_fortune.daily_fortune(d)["overview"]
        self.assertEqual(ov["zhi_xing"]["value"], "平")
        self.assertEqual(ov["tian_shen"]["name"], "玉堂")
        self.assertEqual(ov["tian_shen"]["type"], "黄道")
        self.assertEqual(ov["pengzu"]["gan"]["text"], "乙不栽植千株不长")
        self.assertEqual(ov["pengzu"]["zhi"]["text"], "卯不穿井水泉不香")

    def test_daily_action_plan_liuhe_merges_jianchu(self):
        plan = daily_fortune.daily_action_plan("狗", "卯", jianchu_value="建")
        self.assertIn("出行", plan["yi"])
        self.assertIn("合作、洽谈、会友", plan["yi"])
        self.assertIn("动土", plan["ji"])
        self.assertIn("六合", plan["cite"])
        self.assertIn("建除", plan["cite"])

    def test_daily_action_plan_chong_adds_taboo(self):
        plan = daily_fortune.daily_action_plan("鸡", "卯", jianchu_value="建")
        self.assertIn("重要决策、长途出行", plan["ji"])
        self.assertIn("論沖", plan["cite"])

    def test_daily_fortune_animals_have_plan(self):
        animals = daily_fortune.daily_fortune()["animals"]
        self.assertEqual(len(animals), 12)
        for item in animals:
            self.assertIn("plan", item)
            self.assertIn("yi", item["plan"])
            self.assertIn("ji", item["plan"])
            self.assertTrue(item["plan"]["cite"])


if __name__ == "__main__":
    unittest.main()
