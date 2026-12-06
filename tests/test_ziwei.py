# -*- coding: utf-8 -*-
import json
import os
import subprocess
import sys
import unittest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIWEI_DIR = os.path.join(PROJECT_ROOT, "ziwei")
GOLDEN_FILE = os.path.join(PROJECT_ROOT, "tests", "fixtures", "golden_cases.json")


def node_available():
    try:
        subprocess.run(["node", "--version"], capture_output=True, check=True)
        return True
    except Exception:
        return False


def load_ziwei_cases():
    with open(GOLDEN_FILE, "r", encoding="utf-8") as f:
        return json.load(f)["ziwei"]


def run_iztro_chart(case):
    inp = case["input"]
    script = (
        "const { astro } = require('iztro');"
        f"const r = astro.bySolar({json.dumps(inp['solar'])}, {inp['timeIndex']}, "
        f"{json.dumps(inp['gender'])}, {str(inp.get('adjustAge', True)).lower()}, "
        f"{json.dumps(inp.get('lang', 'zh-CN'))});"
        "console.log(JSON.stringify({w: r.fiveElementsClass, s: r.soul, b: r.body}));"
    )
    return subprocess.run(
        ["node", "-e", script], cwd=ZIWEI_DIR, capture_output=True, text=True
    )


@unittest.skipUnless(node_available(), "node 不可用")
class TestZiweiGolden(unittest.TestCase):
    def test_golden_cases(self):
        cases = load_ziwei_cases()
        self.assertTrue(cases)
        for case in cases:
            with self.subTest(case=case["id"]):
                out = run_iztro_chart(case)
                self.assertEqual(out.returncode, 0, out.stderr)
                data = json.loads(out.stdout.strip().splitlines()[-1])
                exp = case["expect"]
                self.assertEqual(data["w"], exp["fiveElementsClass"])
                self.assertEqual(data["s"], exp["soul"])
                self.assertEqual(data["b"], exp["body"])


if __name__ == "__main__":
    unittest.main()
