# -*- coding: utf-8 -*-
"""择日类古籍条目（本地、确定性）。

彭祖百忌为通行本公版民俗文本；建除十二神、黄黑道十二神为参照《協紀辨方書》
等择日典籍所作的「今译整理」。全部写入 classics 表，供古书合参按关键词检索，
source_label 明确区分「原文/公版文本」与「今译整理」，不冒充古籍原文。
"""

import daily_fortune_kb as dfk


SCHOOL = "择日"


# 二十八宿值日：名称、所属四象方位与位置均为传统天文划分；释义为今译整理。
TWENTY_EIGHT_XIU = {
    "角": "东方苍龙七宿之首，如龙角，主生发、文事与名望。",
    "亢": "东方苍龙七宿之二，如龙颈，主刚健、防卫。",
    "氐": "东方苍龙七宿之三，如龙胸，主根基、田宅。",
    "房": "东方苍龙七宿之四，如龙腹，主车驾、宫室。",
    "心": "东方苍龙七宿之五，如龙心，主权威、火象。",
    "尾": "东方苍龙七宿之六，如龙尾，主臣属、收成。",
    "箕": "东方苍龙七宿之末，主风、口舌，宜谨言。",
    "斗": "北方玄武七宿之首，主度量、文昌，利文书。",
    "牛": "北方玄武七宿之二，主耕耘、牺牲，利劳作。",
    "女": "北方玄武七宿之三，主织作、婚嫁，利女事。",
    "虚": "北方玄武七宿之四，主虚耗、祭祀，宜守静。",
    "危": "北方玄武七宿之五，主高险、屋宇，谨慎行事。",
    "室": "北方玄武七宿之六，主营建、宫室，利修造。",
    "壁": "北方玄武七宿之末，主文书、图书，利学业。",
    "奎": "西方白虎七宿之首，主文章、武库，利文事。",
    "娄": "西方白虎七宿之二，主聚众、畜牧，利集议。",
    "胃": "西方白虎七宿之三，主仓廪、谷藏，利纳财。",
    "昴": "西方白虎七宿之四，主狱讼、阴私，谨慎。",
    "毕": "西方白虎七宿之五，主田猎、兵戈，宜果断。",
    "觜": "西方白虎七宿之六，为参宿之辅，宜谨言。",
    "参": "西方白虎七宿之末，主杀伐、刑名，谨慎。",
    "井": "南方朱雀七宿之首，主水、井泉，利济人。",
    "鬼": "南方朱雀七宿之二，主祠祀、阴私，谨慎。",
    "柳": "南方朱雀七宿之三，主草木、烹饪，利宴会。",
    "星": "南方朱雀七宿之四，主文章、锦绣，利文事。",
    "张": "南方朱雀七宿之五，主珍宝、宴享，利庆贺。",
    "翼": "南方朱雀七宿之六，主羽翼、远行，利出行。",
    "轸": "南方朱雀七宿之末，主车驾、丧葬，谨慎。",
}


def build_entries():
    entries = []
    for key, item in dfk.PENGZU.items():
        entries.append(
            {
                "book": "彭祖百忌",
                "title": f"彭祖百忌·{key}",
                "content": f"{item['text']}；{item['说']}",
                "source_label": "通行本公版民俗文本",
            }
        )
    for key, item in dfk.JIAN_CHU.items():
        entries.append(
            {
                "book": "協紀辨方書",
                "title": f"建除十二神·{key}日",
                "content": f"{key}日：{item['说']} 宜：{'、'.join(item['宜']) or '无'}；忌：{'、'.join(item['忌']) or '无'}。",
                "source_label": "今译整理，参照《協紀辨方書·建除十二神》",
            }
        )
    for key, item in dfk.HUANG_HEI.items():
        entries.append(
            {
                "book": "協紀辨方書",
                "title": f"黃黑道十二神·{key}",
                "content": f"{key}：{item['道']}，{'吉神' if item['吉凶'] == '吉' else '凶神'}；{item['说']}",
                "source_label": "今译整理，参照《協紀辨方書·黃黑道》",
            }
        )
    for key, note in TWENTY_EIGHT_XIU.items():
        entries.append(
            {
                "book": "星曆考原",
                "title": f"二十八宿值日·{key}",
                "content": f"{key}宿：{note}",
                "source_label": "今译整理，参照传统二十八宿值日",
            }
        )
    return entries


ENTRIES = build_entries()


def seed(conn):
    """把择日古籍条目幂等写入 classics 表。"""
    for entry in ENTRIES:
        conn.execute(
            """
            INSERT INTO classics(book, title, content, school, source_label)
            VALUES(?, ?, ?, ?, ?)
            ON CONFLICT(book, title) DO UPDATE SET
                content = excluded.content,
                school = COALESCE(excluded.school, classics.school),
                source_label = COALESCE(excluded.source_label, classics.source_label)
            """,
            (
                entry["book"],
                entry["title"],
                entry["content"],
                SCHOOL,
                entry["source_label"],
            ),
        )

