#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""离线周易筮法命令行工具（无 AI、无联网依赖）。"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from ichingshifa import ichingshifa
from offline_render import format_details


def main():
    parser = argparse.ArgumentParser(description="周易筮法六爻卜卦（离线版）")
    sub = parser.add_subparsers(dest="mode", required=True)

    sub.add_parser("random", help="随机大衍筮法起卦")

    p_lines = sub.add_parser("lines", help="手动输入六爻值（初→上，6/7/8/9）")
    p_lines.add_argument("values", help="例如 789789")

    p_time = sub.add_parser("time", help="按指定时间起卦")
    p_time.add_argument("year", type=int)
    p_time.add_argument("month", type=int)
    p_time.add_argument("day", type=int)
    p_time.add_argument("hour", type=int, default=12, nargs="?")
    p_time.add_argument("minute", type=int, default=0, nargs="?")

    args = parser.parse_args()
    iching = ichingshifa.Iching()

    if args.mode == "random":
        text = format_details(iching.bookgua_details())
    elif args.mode == "lines":
        if len(args.values) != 6 or set(args.values) - set("6789"):
            sys.exit("六爻值必须是 6 位数字，每爻为 6/7/8/9")
        text = format_details(iching.mget_bookgua_details(args.values))
    else:
        text = iching.display_pan(
            args.year, args.month, args.day, args.hour, args.minute
        )

    sys.stdout.write(text + "\n")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
