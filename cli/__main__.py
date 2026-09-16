# -*- coding: utf-8 -*-
"""
cli/__main__.py — 支持 `python -m cli [command]` 的模块化入口
直接复用 sales_cli.main() 逻辑。
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from sales_cli import main

if __name__ == "__main__":
    main()
