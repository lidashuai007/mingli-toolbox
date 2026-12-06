# -*- coding: utf-8 -*-
"""生成/更新 kangxi_strokes_data.py 的脚本。

数据源（MIT License）：
- https://github.com/w2xg2022/kangxizidian
- 上游 https://github.com/breezyreeds/kangxi-strokecount

本脚本只导入合法单字且康熙笔画为 1–64 的条目，输出为纯数据模块。
该表只作补充；data_kb.KANGXI_STROKES 中人工校订的常用姓名用字仍优先。
"""

import csv
import json
import os
import urllib.request


HERE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(HERE, "tmp_kangxi.csv")
OUT_PATH = os.path.join(HERE, "kangxi_strokes_data.py")
URL = "https://cdn.jsdelivr.net/gh/w2xg2022/kangxizidian@main/kangxi-strokecount.csv"


def load_rows():
    if not os.path.exists(CSV_PATH):
        print("下载数据源...")
        with urllib.request.urlopen(URL, timeout=60) as response:
            data = response.read()
        with open(CSV_PATH, "wb") as handle:
            handle.write(data)
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as handle:
        return list(csv.reader(handle))


def main():
    rows = load_rows()
    source = {}
    skipped = 0
    for row in rows:
        if not row or len(row) < 4:
            skipped += 1
            continue
        character = row[2]
        if len(character) != 1:
            skipped += 1
            continue
        try:
            strokes = int(row[3])
        except ValueError:
            skipped += 1
            continue
        if not 1 <= strokes <= 64:
            skipped += 1
            continue
        source[character] = strokes

    ordered = sorted(source.items(), key=lambda item: ord(item[0]))
    header = (
        "# -*- coding: utf-8 -*-\n"
        '"""康熙字典笔画扩展表（自动生成，请勿手改）。\n'
        "\n"
        "数据来源：https://github.com/w2xg2022/kangxizidian（MIT License）\n"
        "上游来源：https://github.com/breezyreeds/kangxi-strokecount（MIT License）\n"
        "生成脚本：expand_kangxi.py\n"
        "本表仅作补充；data_kb.KANGXI_STROKES 中的人工校订常用字优先。\n"
        "注意：简繁字未做统一映射，简体字形与繁体字形的康熙笔画可能不同。\n"
        '"""\n'
        "KANGXI_STROKES_EXT = {\n"
    )
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(header)
        for character, strokes in ordered:
            key = json.dumps(character, ensure_ascii=False)
            handle.write(f"    {key}: {strokes},\n")
        handle.write("}\n")

    print(f"有效条目：{len(source)}")
    print(f"跳过条目：{skipped}")
    print(f"输出文件：{OUT_PATH}")


if __name__ == "__main__":
    main()
