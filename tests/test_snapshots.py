# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mingli_core import resolve_birth_datetime


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SNAPSHOT_FILE = os.path.join(PROJECT_ROOT, "tests", "fixtures", "snapshots.json")
ZIWEI_SCRIPT = os.path.join(PROJECT_ROOT, "ziwei", "ziwei.mjs")


def load_snapshots():
    with open(SNAPSHOT_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def four_pillars(eight):
    return " ".join(
        [eight.getYear(), eight.getMonth(), eight.getDay(), eight.getTime()]
    )


def node_available():
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


class TestBaziSnapshot(unittest.TestCase):
    def test_snapshots(self):
        for case in load_snapshots()["bazi"]:
            with self.subTest(case=case["id"]):
                inp = case["input"]
                r = resolve_birth_datetime(
                    inp["cal_type"], inp["y"], inp["mo"], inp["d"], inp["h"], inp["mi"],
                    is_leap_month=inp.get("is_leap_month", False),
                    longitude=inp.get("longitude", 120.0),
                    use_true_solar=inp.get("use_true_solar", False),
                    zi_time_mode=inp.get("zi_time_mode", "晚子时"),
                )
                exp = case["expect"]
                self.assertEqual(four_pillars(r["eight"]), exp["pillars"])
                self.assertEqual(
                    (r["y_used"], r["mo_used"], r["d_used"], r["h_used"], r["mi_used"]),
                    (exp["y_used"], exp["mo_used"], exp["d_used"], exp["h_used"], exp["mi_used"]),
                )
                self.assertEqual(r["solar"].toYmdHms(), exp["solar_ymdhms"])
                self.assertEqual(r["offset_minutes"], exp["offset_minutes"])


@unittest.skipUnless(node_available(), "node 不可用")
class TestZiweiSnapshot(unittest.TestCase):
    def test_snapshots(self):
        for case in load_snapshots()["ziwei"]:
            with self.subTest(case=case["id"]):
                inp = case["input"]
                out = subprocess.run(
                    [
                        "node", ZIWEI_SCRIPT,
                        str(inp["year"]), str(inp["month"]), str(inp["day"]),
                        str(inp["hour"]), inp["gender"],
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                )
                self.assertEqual(out.returncode, 0, out.stderr or out.stdout)
                data = json.loads(out.stdout)
                exp = case["expect"]
                self.assertEqual(data["soul"], exp["soul"])
                self.assertEqual(data["body"], exp["body"])
                self.assertEqual(data["fiveElementsClass"], exp["fiveElementsClass"])
                actual_palaces = {
                    p["name"]: [s["name"] for s in p.get("majorStars", [])]
                    for p in data.get("palaces", [])
                }
                self.assertEqual(actual_palaces, exp["palaces"])


if __name__ == "__main__":
    unittest.main()
