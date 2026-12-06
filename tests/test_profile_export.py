# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from profile_export import (
    history_row_to_json,
    history_row_to_markdown,
    history_rows_to_csv,
    history_rows_to_markdown,
    history_rows_to_json,
    parse_profiles_json,
)


class TestProfileExport(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {
                "id": 1,
                "created_at": "2026-12-06 10:00:00",
                "module": "八字",
                "name": "测试",
                "category": "客户",
                "note": "示例",
                "payload": '{"姓名": "测试", "四柱": ["甲子", "乙丑"]}',
            }
        ]

    def test_csv_has_header_and_value(self):
        csv_text = history_rows_to_csv(self.rows)
        self.assertIn("id,created_at,module,name,category,note,payload", csv_text)
        self.assertIn("八字", csv_text)
        self.assertIn("测试", csv_text)

    def test_markdown_has_section_and_payload(self):
        md = history_rows_to_markdown(self.rows)
        self.assertIn("# 命例档案导出", md)
        self.assertIn("## [八字] 测试", md)
        self.assertIn('"四柱"', md)

    def test_single_row_markdown(self):
        md = history_row_to_markdown(self.rows[0])
        self.assertIn("## [八字] 测试", md)
        self.assertIn('"四柱"', md)

    def test_single_row_json(self):
        payload = history_row_to_json(self.rows[0])
        self.assertIn('"module": "八字"', payload)
        self.assertIn('"name": "测试"', payload)

    def test_bulk_json_roundtrip(self):
        text = history_rows_to_json(self.rows)
        profiles, error = parse_profiles_json(text)
        self.assertIsNone(error)
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]["module"], "八字")
        self.assertEqual(profiles[0]["name"], "测试")
        self.assertEqual(profiles[0]["payload"]["四柱"], ["甲子", "乙丑"])

    def test_bulk_json_roundtrip_tags(self):
        rows = [
            {
                "id": 2,
                "created_at": "2026-12-06 11:00:00",
                "module": "八字",
                "name": "带标签",
                "category": "",
                "note": "",
                "payload": "{}",
                "tags": '["财运", "事业"]',
            }
        ]
        text = history_rows_to_json(rows)
        profiles, error = parse_profiles_json(text)
        self.assertIsNone(error)
        self.assertEqual(profiles[0]["tags"], ["财运", "事业"])

    def test_parse_single_row_object(self):
        profiles, error = parse_profiles_json(
            '{"module": "紫微", "name": "某人", "payload": {"命宫": "申"}}'
        )
        self.assertIsNone(error)
        self.assertEqual(len(profiles), 1)
        self.assertEqual(profiles[0]["module"], "紫微")

    def test_parse_array_of_rows(self):
        profiles, error = parse_profiles_json(
            '[{"module": "八字", "payload": {"a": 1}}, {"module": "生肖", "payload": {"b": 2}}]'
        )
        self.assertIsNone(error)
        self.assertEqual(len(profiles), 2)
        self.assertEqual(profiles[1]["module"], "生肖")

    def test_parse_invalid_json_returns_error(self):
        profiles, error = parse_profiles_json("{not valid json")
        self.assertTrue(error)
        self.assertEqual(profiles, [])

    def test_parse_missing_payload_returns_error(self):
        profiles, error = parse_profiles_json('[{"module": "八字"}]')
        self.assertTrue(error)
        self.assertEqual(profiles, [])


if __name__ == "__main__":
    unittest.main()
