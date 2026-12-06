# -*- coding: utf-8 -*-
"""生肖关系矩阵渲染（纯字符串生成，不依赖 Streamlit）。"""


ZHI_ORDER = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

RELATION_META = {
    "冲": ("冲", "#d64545", 1),
    "刑": ("刑", "#b03a2e", 2),
    "害": ("害", "#c9772b", 3),
    "破": ("破", "#b8860b", 4),
    "六合": ("六合", "#2f7d63", 5),
    "三合": ("三合", "#3b82c4", 6),
    "三会": ("三会", "#6b8e23", 7),
    "暗合": ("暗合", "#7a6aa8", 8),
}


def _relations_between(a, b, atts):
    """返回 a 对 b 的关系标签列表（去重，保持优先级顺序）。"""
    if a == b:
        return []
    att = atts.get(a) or {}
    labels = []
    if att.get("冲") == b:
        labels.append("冲")
    if att.get("刑") == b or att.get("被刑") == b:
        labels.append("刑")
    if att.get("害") == b:
        labels.append("害")
    if att.get("破") == b:
        labels.append("破")
    if att.get("六") == b:
        labels.append("六合")
    if b in (att.get("合") or []):
        labels.append("三合")
    if b in (att.get("会") or []):
        labels.append("三会")
    if att.get("暗") == b:
        labels.append("暗合")
    seen = set()
    ordered = []
    for label in labels:
        if label not in seen:
            seen.add(label)
            ordered.append(label)
    return ordered


def zodiac_relation_matrix_html(atts, animal_names, current_zhi=None):
    """生成 12×12 生肖关系矩阵；current_zhi 为 None 时不高亮当前生肖。"""
    header_cells = "".join(
        f'<th class="axis">{animal_names.get(z, z)}</th>' for z in ZHI_ORDER
    )
    body_rows = []
    for a in ZHI_ORDER:
        tds = []
        for b in ZHI_ORDER:
            if a == b:
                text = animal_names.get(a, a)
                cls = "self"
                title = ""
                color = "#3a2f22"
            else:
                labels = _relations_between(a, b, atts)
                if labels:
                    text = "".join(labels)
                    primary = min(labels, key=lambda x: RELATION_META[x][2])
                    color = RELATION_META[primary][1]
                    title = f"{animal_names.get(a, a)}→{animal_names.get(b, b)}：{'、'.join(labels)}"
                else:
                    text = "—"
                    color = "#d8d0bd"
                    title = ""
                cls = "current" if current_zhi and (a == current_zhi or b == current_zhi) else ""
            cls_attr = f' class="{cls}"' if cls else ""
            tds.append(
                f'<td{cls_attr} style="color:{color}" title="{title}">{text}</td>'
            )
        body_rows.append(
            '<tr>'
            f'<th class="axis">{animal_names.get(a, a)}</th>'
            + "".join(tds)
            + "</tr>"
        )
    return (
        '<table class="sx-matrix"><thead><tr><th class="axis">自己 ↓ / 对方 →</th>'
        + header_cells
        + "</tr></thead><tbody>"
        + "".join(body_rows)
        + "</tbody></table>"
    )


def zodiac_export_html(atts, animal_names, current_zhi=None, current_animal=""):
    """生成可独立打开/打印的生肖关系矩阵 HTML。"""
    title = f"{current_animal}生肖关系矩阵" if current_animal else "生肖关系矩阵"
    matrix = zodiac_relation_matrix_html(atts, animal_names, current_zhi)
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>{title}</title>
<style>
body{{background:#faf5ea;color:#2f2a22;font-family:'Noto Serif SC','SimSun',serif;padding:24px}}
h1{{color:#3a2f22;letter-spacing:2px}}p{{color:#7a7060}}
.sx-matrix{{width:100%;border-collapse:separate;border-spacing:2px;margin-top:10px}}
.sx-matrix th,.sx-matrix td{{border:1px solid rgba(176,58,46,.12);border-radius:6px;padding:6px 4px;text-align:center;font-size:11px;background:#fffdf7}}
.sx-matrix th.axis{{background:rgba(184,134,11,.08);color:#8a6d1f;font-weight:700;white-space:nowrap}}
.sx-matrix td.self{{background:#f3ead4;color:#3a2f22;font-weight:700}}
.sx-matrix td.current{{outline:2px solid rgba(176,58,46,.35)}}
</style></head><body>
<h1>{title}</h1>
<p>行＝自己，列＝对方；冲/刑/害/破以暖色显示，六合/三合/三会以冷色显示。</p>
{matrix}
</body></html>"""
