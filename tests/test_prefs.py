# -*- coding: utf-8 -*-
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import prefs


class TestRecentPlaces(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.original_path = prefs.RECENT_PLACES_PATH
        prefs.RECENT_PLACES_PATH = os.path.join(self.tmp.name, "recent_places.json")

    def tearDown(self):
        prefs.RECENT_PLACES_PATH = self.original_path
        self.tmp.cleanup()

    def test_missing_file_returns_empty(self):
        self.assertEqual(prefs.load_recent_places(), [])

    def test_save_then_load_roundtrip(self):
        places = [("广东", "广州", "天河"), ("江苏", "南京", "（不指定，用市级）")]
        prefs.save_recent_places(places)
        self.assertEqual(prefs.load_recent_places(), places)

    def test_keeps_only_latest_ten(self):
        places = [("广东", f"市{i}", "区") for i in range(15)]
        prefs.save_recent_places(places)
        loaded = prefs.load_recent_places()
        self.assertEqual(len(loaded), 10)
        self.assertEqual(loaded[0], ("广东", "市5", "区"))
        self.assertEqual(loaded[-1], ("广东", "市14", "区"))

    def test_corrupted_file_returns_empty(self):
        with open(prefs.RECENT_PLACES_PATH, "w", encoding="utf-8") as fh:
            fh.write("{not valid json")
        self.assertEqual(prefs.load_recent_places(), [])

    def test_ignore_invalid_entries(self):
        with open(prefs.RECENT_PLACES_PATH, "w", encoding="utf-8") as fh:
            json.dump(
                [
                    ["广东", "广州", "天河"],
                    "bad",
                    ["江苏"],
                ],
                fh,
                ensure_ascii=False,
            )
        self.assertEqual(prefs.load_recent_places(), [("广东", "广州", "天河")])


if __name__ == "__main__":
    unittest.main()
