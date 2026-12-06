# -*- coding: utf-8 -*-
"""扩充《三命通會》四庫全書本卷十至十二并写入古书库。"""

import os
import sys
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE_DIR)

import db
from expand_classics_v3 import clean_wikitext, fetch_wikitext


TITLES = [
    ("卷十", "三命通會 (四庫全書本)/卷10"),
    ("卷十一", "三命通會 (四庫全書本)/卷11"),
    ("卷十二", "三命通會 (四庫全書本)/卷12"),
]


def main():
    db.init_db()
    saved = []
    for title, page in TITLES:
        raw = fetch_wikitext(page)
        if not raw.strip():
            print(f"[跳过] 三命通會 / {title}：空内容")
            continue
        content = clean_wikitext(raw)
        if not content.strip():
            print(f"[跳过] 三命通會 / {title}：清洗后为空")
            continue
        db.insert_classic("三命通會", title, content)
        print(f"[入库] 三命通會 / {title}：{len(content)} 字")
        saved.append(title)
        time.sleep(1)
    print("完成。")
    print("本次新增/更新：")
    for title in saved:
        print(f"  - 三命通會 / {title}")


if __name__ == "__main__":
    main()
