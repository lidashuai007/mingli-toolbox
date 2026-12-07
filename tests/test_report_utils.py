# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import report_utils
from version import ENGINE_VERSION, SCHEMA_VERSION


class TestBuildReportMarkdown(unittest.TestCase):
    def test_meta_and_rule_tag(self):
        md = report_utils.build_report_markdown({
            "inputs": [("历法", "公历"), ("出生地", "广东广州")],
            "rules": {"八字": ["四柱：甲子 乙丑 丙寅 丁卯"]},
            "ai": {},
            "modules": {"八字": True, "紫微": False},
            "generated_at": "2026-12-06 03:00:00",
        })
        self.assertIn(ENGINE_VERSION, md)
        self.assertIn(str(SCHEMA_VERSION), md)
        self.assertIn("（规则生成）", md)
        self.assertIn("未计算", md)
        self.assertIn("四柱：甲子 乙丑 丙寅 丁卯", md)

    def test_ai_disclaimer_only_when_ai_present(self):
        no_ai = report_utils.build_report_markdown({
            "inputs": [], "rules": {}, "ai": {}, "modules": {},
        })
        self.assertNotIn(report_utils.AI_DISCLAIMER, no_ai)
        with_ai = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {},
            "ai": {"八字": [{"role": "assistant", "content": "示例解读"}]},
            "modules": {},
        })
        self.assertIn(report_utils.AI_DISCLAIMER, with_ai)
        self.assertIn("示例解读", with_ai)

    def test_ai_multiple_messages_and_classics(self):
        md = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {},
            "ai": {
                "古书合参": [
                    {"role": "user", "content": "伤官如何合参？"},
                    {"role": "assistant", "content": "各书分歧较大，应并列呈现。"},
                ]
            },
            "modules": {},
        })
        self.assertIn("### 古书合参", md)
        self.assertIn("- **你**：伤官如何合参？", md)
        self.assertIn("- **AI**：各书分歧较大，应并列呈现。", md)

    def test_ai_timestamp_rendered(self):
        md = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {},
            "ai": {
                "八字": [
                    {"role": "assistant", "content": "时间戳测试", "time": "10:30:15"},
                ]
            },
            "modules": {},
        })
        self.assertIn("[10:30:15]", md)
        self.assertIn("- **AI**：[10:30:15] 时间戳测试", md)

    def test_citation_sources_section(self):
        md = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {},
            "ai": {},
            "modules": {"八字": True, "紫微": False},
        })
        self.assertIn("## 四、引用来源清单", md)
        self.assertIn("《淵海子平》", md)
        self.assertIn("**八字**", md)

    def test_brief_report_has_citation_sources(self):
        md = report_utils.build_report_markdown({
            "inputs": [("姓名", "测试")],
            "rules": {},
            "ai": {},
            "modules": {"姓名": True},
        }, brief=True)
        self.assertIn("## 引用来源", md)
        self.assertIn("**姓名**", md)

    def test_daily_fortune_module_rendered(self):
        md = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {"每日运势": ["- 二十八宿值日：张宿（吉）测试歌诀"]},
            "ai": {},
            "modules": {"每日运势": True},
        })
        self.assertIn("### 每日运势 （规则生成）", md)
        self.assertIn("二十八宿值日：张宿（吉）测试歌诀", md)

    def test_classics_module_rendered(self):
        md = report_utils.build_report_markdown({
            "inputs": [],
            "rules": {"古书合参": ["- 检索词：伤官", "- 按流派聚合：子平用神"]},
            "ai": {},
            "modules": {"古书合参": True},
        })
        self.assertIn("### 古书合参 （规则生成）", md)
        self.assertIn("检索词：伤官", md)

    def test_ziwei_decadal_report_lines(self):
        ziwei_result = {
            "decadalList": [
                {
                    "palaceName": "命宫",
                    "ageRange": [3, 12],
                    "yearRange": [2002, 2011],
                    "heavenlyStem": "癸",
                    "earthlyBranch": "未",
                    "mutagen": ["破军", "巨门"],
                }
            ]
        }
        lines = report_utils.ziwei_decadal_report_lines(ziwei_result)
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0], "- 大限流转：")
        self.assertIn("命宫（癸未）3–12 岁", lines[1])
        self.assertIn("2002–2011 年", lines[1])
        self.assertIn("四化：破军、巨门", lines[1])

    def test_ziwei_decadal_report_lines_empty(self):
        self.assertEqual(report_utils.ziwei_decadal_report_lines({}), [])
        self.assertEqual(report_utils.ziwei_decadal_report_lines(None), [])

    def test_copy_button_html_is_injection_safe(self):
        html = report_utils.copy_button_html("<script>alert(1)</script>")
        self.assertIn('id="copy-report-btn"', html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_copy_button_html_custom_id(self):
        html = report_utils.copy_button_html("测试引用", button_id="copy-cite-test")
        self.assertIn('id="copy-cite-test"', html)
        self.assertNotIn('id="copy-report-btn"', html)


class TestReportExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old_export_dir = report_utils.EXPORT_DIR
        report_utils.EXPORT_DIR = self.tmp

    def tearDown(self):
        report_utils.EXPORT_DIR = self.old_export_dir
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_export_creates_file_with_meta(self):
        md = report_utils.build_report_markdown({
            "inputs": [("姓名", "测试")], "rules": {}, "ai": {}, "modules": {},
        })
        path = report_utils.export_report_markdown(md, "测试", "20261206_030000")
        self.assertTrue(os.path.exists(path))
        with open(path, "r", encoding="utf-8") as fh:
            self.assertIn("命理工具箱 · 综合报告", fh.read())

    def test_export_overwrites_same_name(self):
        md = "内容A"
        p1 = report_utils.export_report_markdown(md, "重复导出", "20261206_030000")
        p2 = report_utils.export_report_markdown("内容B", "重复导出", "20261206_030000")
        self.assertEqual(p1, p2)
        with open(p2, "r", encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "内容B")

    def test_filename_sanitized(self):
        self.assertNotIn("/", report_utils.report_filename('a/b:c', "20261206_030000"))
        self.assertNotIn("\\", report_utils.report_filename('a\\b', "20261206_030000"))

    def test_filename_has_variant(self):
        self.assertIn("简洁版", report_utils.report_filename("测试", "20261206_030000", "简洁版"))
        self.assertIn("完整版", report_utils.report_filename("", "20261206_030000", "完整版"))

    def test_html_filename_matches_markdown(self):
        md_name = report_utils.report_filename("测试", "20261206_030000", "完整版")
        html_name = report_utils.report_html_filename("测试", "20261206_030000", "完整版")
        self.assertTrue(html_name.endswith(".html"))
        self.assertEqual(md_name.replace(".md", ".html"), html_name)

    def test_export_html_creates_standalone_file(self):
        html = report_utils.build_report_html({
            "inputs": [("姓名", "测试")],
            "rules": {},
            "ai": {},
            "modules": {},
        })
        path = report_utils.export_report_html(html, "测试", "20261206_030000", "完整版")
        self.assertTrue(os.path.exists(path))
        with open(path, "r", encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("<!doctype html>", content)
        self.assertIn("命理工具箱 · 综合报告", content)

    def test_html_has_cover_page_and_print_footer(self):
        html = report_utils.build_report_html({
            "inputs": [("姓名", "测试")],
            "rules": {"八字": ["四柱：甲子 乙丑 丙寅 丁卯"]},
            "ai": {},
            "modules": {"八字": True},
        })
        self.assertIn("cover-page", html)
        self.assertIn("cover-title", html)
        self.assertIn("print-footer", html)
        self.assertIn("page-break-after: always", html)
        self.assertIn(ENGINE_VERSION, html)
        self.assertIn(str(SCHEMA_VERSION), html)


if __name__ == "__main__":
    unittest.main()
