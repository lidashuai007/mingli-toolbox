# -*- coding: utf-8 -*-
"""生成/更新 name_dict_data.py 的脚本。

数据源（MIT License）：https://github.com/shunshi-ai/kangxi-mcp
原始数据：packages/kangxi-core/data/chars.json.gz

字段说明：
- wx：五行（木/火/土/金/水）
- bs：简体笔画
- kx：康熙笔画（按姓名学部首规则计）

本脚本只写入合法单字条目；data_kb 中已有的人工校订常用字仍优先。
"""

import gzip
import json
import os
import urllib.request


HERE = os.path.dirname(os.path.abspath(__file__))
GZ_PATH = os.path.join(HERE, "tmp_chars.json.gz")
OUT_PATH = os.path.join(HERE, "name_dict_data.py")
URL = "https://cdn.jsdelivr.net/gh/shunshi-ai/kangxi-mcp@HEAD/packages/kangxi-core/data/chars.json.gz"
VALID_WUXING = {"木", "火", "土", "金", "水"}


def load_data():
    if not os.path.exists(GZ_PATH):
        print("下载数据源...")
        with urllib.request.urlopen(URL, timeout=120) as response:
            payload = response.read()
        with open(GZ_PATH, "wb") as handle:
            handle.write(payload)
    with gzip.open(GZ_PATH, "rt", encoding="utf-8") as handle:
        return json.load(handle)["chars"]


def main():
    chars = load_data()
    wuxing = {}
    kangxi = {}
    radical = {}
    skipped = 0
    for character, item in chars.items():
        if len(character) != 1:
            skipped += 1
            continue
        wx = item.get("wx")
        bs = item.get("bs")
        kx = item.get("kx")
        if wx in VALID_WUXING and isinstance(bs, int) and 1 <= bs <= 64:
            wuxing[character] = (wx, bs)
        if isinstance(kx, int) and 1 <= kx <= 64:
            kangxi[character] = kx
        rad = item.get("rad")
        if isinstance(rad, str) and rad.strip():
            radical[character] = rad.strip()

    header = (
        "# -*- coding: utf-8 -*-\n"
        '"""姓名汉字字典扩展表（自动生成，请勿手改）。\n'
        "\n"
        "数据来源：https://github.com/shunshi-ai/kangxi-mcp（MIT License）\n"
        "生成脚本：expand_name_dict.py\n"
        "仅作补充；data_kb 中的人工校订常用字优先。\n"
        '"""\n'
        "SHUNSHI_NAME_CHAR_WUXING = {\n"
    )
    with open(OUT_PATH, "w", encoding="utf-8") as handle:
        handle.write(header)
        for character in sorted(wuxing, key=ord):
            wx, bs = wuxing[character]
            key = json.dumps(character, ensure_ascii=False)
            handle.write(f"    {key}: ({json.dumps(wx, ensure_ascii=False)}, {bs}),\n")
        handle.write("}\n\n")
        handle.write("SHUNSHI_KANGXI_STROKES = {\n")
        for character in sorted(kangxi, key=ord):
            key = json.dumps(character, ensure_ascii=False)
            handle.write(f"    {key}: {kangxi[character]},\n")
        handle.write("}\n")
        handle.write("\nSHUNSHI_RADICALS = {\n")
        for character in sorted(radical, key=ord):
            key = json.dumps(character, ensure_ascii=False)
            handle.write(f"    {key}: {json.dumps(radical[character], ensure_ascii=False)},\n")
        handle.write("}\n")

    print(f"五行/简体笔画条目：{len(wuxing)}")
    print(f"康熙笔画条目：{len(kangxi)}")
    print(f"部首条目：{len(radical)}")
    print(f"跳过条目：{skipped}")
    print(f"输出文件：{OUT_PATH}")


if __name__ == "__main__":
    main()
