# 周易筮法 · 离线版

基于 [kentang2017/ichingshifa](https://github.com/kentang2017/ichingshifa) 核心库剥离的纯离线版本，已移除 `cerebras_client`、AI 设置与聊天界面，不依赖任何云 API。

## 目录

- `src/ichingshifa/` — 核心排盘库（含 `data.pkl` 六十四卦数据）
- `cli.py` — 命令行工具
- `app_offline.py` — 离线 Streamlit 界面

## 安装

```bash
python -m pip install -r requirements-offline.txt
```

只跑命令行的话，可以不装 `streamlit`：

```bash
python -m pip install numpy bidict cn2an ephem lunar_python
```

## 使用

```bash
# 随机大衍筮法起卦
python cli.py random

# 手动输入六爻值（初→上，6/7/8/9）
python cli.py lines 789789

# 按指定时间起卦（年 月 日 时 [分]）
python cli.py time 2024 8 15 14
```

启动离线界面：

```bash
python -m streamlit run app_offline.py
```
