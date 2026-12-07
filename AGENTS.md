# 命理工具箱 · 项目级说明（供 AI / 工程师接手）

## 项目定位

本地离线命理工具箱：八字排盘、周易占卜、紫微斗数、生肖命理、姓名命理、古书合参、
流派合参、每日运势、命例档案、综合报告，共十一个页签。UI 用 Streamlit，默认浅色宣纸主题。

## 唯一主入口

```powershell
cd E:\命理
python -m streamlit run main.py --server.address 127.0.0.1 --server.port 8505
```

或双击 `启动命理.bat`。不要修改旧版 `bazi_app.py` / `app_offline.py` /
`app_full_offline.py` 作为主入口。

## 关键文件

- `main.py`：唯一主入口，含 UI、规则编排、古书引用、AI 解读与异步生成。
- `mingli_core.py`：排盘内核 `resolve_birth_datetime(...)`，处理时区、真太阳时、
  均时差、农历闰月、早/晚子时；返回 `y_used/mo_used/d_used/h_used/mi_used/offset_minutes`。
- `db.py`：SQLite 数据层，`mingli.db` 路径基于本文件位置，WAL 模式、短连接。
- `data_kb.py`：天干地支、五行、神煞、格局、姓名、紫微、流派、古籍流派映射等常量。
- `kangxi_strokes_data.py`：全量康熙字典笔画扩展表（MIT 数据源，自动生成）。
- `expand_kangxi.py`：重新生成康熙笔画扩展表的脚本。
- `name_dict_data.py`：姓名汉字字典扩展表（五行/简体笔画/康熙笔画，MIT 数据源）。
- `expand_name_dict.py`：重新生成姓名汉字字典扩展表的脚本。
- `ai_layer.py`：Ollama / 联网备用 AI；缓存键含输入、模型、提示词版本、引擎版本、重生成序号。
- `schools.py`：八字五派合参与权重投票。
- `daily_fortune.py`：每日黄历宜忌与十二生肖逐日运势（纯本地规则，无 AI/联网）。
- `name_rules.py` / `name_phonetic.py`：姓名拆字、复姓、三才五格、音律、改名候选。
- 姓名笔画：`data_kb.KANGXI_STROKES` 合并 `kangxi_strokes_data.py` 的 63,696 字
  全量表与 `name_dict_data.py` 的 20,794 字姓名学康熙笔画，姓名学字典值优先。
- 姓名五行：`data_kb.NAME_CHAR_WUXING` 合并 `name_dict_data.py` 的 12,463 字
  五行/简体笔画，人工校订常用字优先，减少“未定”。
- 五行流派：姓名页提供“手工校订 / 顺时字典”切换；默认手工校订，常用字沿用
  人工值，其余由字典补齐，切换后取名候选与综合报告同步沿用。
- 姓名部首：`name_dict_data.SHUNSHI_RADICALS` 提供 20,770 字康熙部首；
  `analyze_name` 的逐字结果包含“部首”，供界面、试算与报告展示溯源。
- 康熙模式简繁映射：`data_kb.NAME_S2T` 收录姓名学常用低歧义简体字；
  未人工校订的字先转繁体本字，再用全量表取康熙笔画。
- `ziwei_render.py` / `ziwei_analysis.py`：紫微盘渲染、大限/流年大白话。
- `report_utils.py` / `classics_export.py` / `profile_export.py`：报告、古书、命例导出。
- `city_coords.py`：省市区经纬度与三级联动数据。
- `version.py`：`ENGINE_VERSION` 与 `SCHEMA_VERSION`。
- `tests/`：unittest 回归与黄金命例；`tests/fixtures/golden_cases.json`、`snapshots.json` 为数据文件驱动。

## 数据与古籍

- 古籍存于 `mingli.db` 的 `classics` 表，检索做繁→简归一、同义词扩展、上下文片段。
- 已入库《淵海子平》《神峰通考》《子平真詮》《滴天髓》《滴天髓闡微》《窮通寶鑑》
  《三命通會》《李虛中命書》《珞琭子三命消息賦注》《玉照定真經》《五行大義》
  《紫微斗數全書》《周易》《說文解字》《康熙字典》《太上感應篇》。
- 扩充脚本：`expand_yuanhai.py`、`split_classic_sections.py`、`expand_shenfeng.py`、
  `expand_ziping.py` 等；这些脚本会删除并重建对应书籍的章节条目。

## AI 与排盘分工

- 排盘、农历、真太阳时、紫微盘、周易卦象等**确定性结果只走本地规则**。
- AI（Ollama 本地优先）只做白话解读与古书合参总结，**不参与排盘**。
- AI 生成为后台异步 + 可停止；缓存键必须包含规范化输入、模型、提示词版本、
  引擎版本与重生成序号，避免旧缓存误命中。
- 姓名 AI 提示词由 `name_context_text` 生成，包含笔画体系、五行流派、
  逐字部首/五行/笔画/关系，确保解读口径与规则结果一致。

## 测试

```powershell
cd E:\命理
python -X utf8 -m unittest discover -s tests
```

## 修改约束

- 不改变既有排盘结果；黄金命例与快照测试必须全绿。
- 不引入 ORM、向量库、重型前端框架；保持纯本地可运行。
- 数据库结构变更必须向后兼容；不得删除用户历史数据。
- 编辑使用 `apply_patch`；不要 `git commit`，除非用户明确要求。
- 一次只做目标范围内的改动，不顺手重构无关文件。
