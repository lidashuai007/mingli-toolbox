# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shengxiao_render import (
    RELATION_META,
    ZHI_ORDER,
    _relations_between,
    zodiac_export_html,
    zodiac_relation_matrix_html,
)


ATTS = {
    "子": {"冲": "午", "刑": "卯", "被刑": "卯", "合": ["申", "辰"], "会": ["亥", "丑"], "害": "未", "破": "酉", "六": "丑", "暗": ""},
    "午": {"冲": "子", "刑": "午", "被刑": "午", "合": ["寅", "戌"], "会": ["巳", "未"], "害": "丑", "破": "卯", "六": "未", "暗": "亥"},
}
NAMES = {z: z for z in ZHI_ORDER}


class TestRelationsBetween(unittest.TestCase):
    def test_chong_and_xing_combined(self):
        self.assertEqual(_relations_between("子", "卯", ATTS), ["刑"])

    def test_liuhe_and_sanhui_combined(self):
        rels = _relations_between("子", "丑", ATTS)
        self.assertEqual(rels, ["六合", "三会"])

    def test_no_relation(self):
        self.assertEqual(_relations_between("子", "巳", ATTS), [])


class TestMatrixHtml(unittest.TestCase):
    def test_current_highlight_and_relation(self):
        html = zodiac_relation_matrix_html(ATTS, NAMES, current_zhi="子")
        self.assertIn("六合", html)
        self.assertIn('class="current"', html)
        self.assertIn("自己 ↓ / 对方 →", html)

    def test_all_meta_keys_exist(self):
        self.assertEqual(len(RELATION_META), 8)

    def test_export_contains_title_and_matrix(self):
        html = zodiac_export_html(ATTS, NAMES, current_zhi="子", current_animal="鼠")
        self.assertIn("<title>鼠生肖关系矩阵</title>", html)
        self.assertIn("sx-matrix", html)
        self.assertIn("行＝自己，列＝对方", html)


if __name__ == "__main__":
    unittest.main()
