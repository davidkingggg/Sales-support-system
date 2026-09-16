# -*- coding: utf-8 -*-
"""
cli/ui.py — CLI 终端交互与渲染组件
提供纯 Python 标准库实现的彩色终端、表格打印、指标卡片与标准 JSON 机器格式支持。
全平台（Windows/Linux/macOS）原生 UTF-8 编码安全保障。
"""
import sys
import json
from typing import List, Dict, Any, Optional

# Windows 终端 UTF-8 输出重定向
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

class Colors:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    
    RED = "\033[31m"
    GREEN = "\033[32m"
    YELLOW = "\033[33m"
    BLUE = "\033[34m"
    MAGENTA = "\033[35m"
    CYAN = "\033[36m"
    WHITE = "\033[37m"
    
    BG_BLUE = "\033[44m"
    BG_RED = "\033[41m"

def c(text: Any, color: str) -> str:
    return f"{color}{text}{Colors.RESET}"

def print_header(title: str, subtitle: Optional[str] = None):
    print("\n" + c("━" * 68, Colors.CYAN))
    print(c(f"  ⚡ {title}", Colors.BOLD + Colors.CYAN))
    if subtitle:
        print(c(f"     {subtitle}", Colors.DIM))
    print(c("━" * 68, Colors.CYAN) + "\n")

def print_success(msg: str):
    print(f"  {c('✔', Colors.GREEN)} {msg}")

def print_warning(msg: str):
    print(f"  {c('⚠', Colors.YELLOW)} {c(msg, Colors.YELLOW)}")

def print_error(msg: str):
    print(f"  {c('✖', Colors.RED)} {c(msg, Colors.RED)}")

def print_info(msg: str):
    print(f"  {c('ℹ', Colors.BLUE)} {msg}")

def print_table(headers: List[str], rows: List[List[Any]], align: Optional[List[str]] = None):
    """
    轻量级无依赖 ASCII 表格输出
    """
    if not headers or not rows:
        print(c("  (无数据)", Colors.DIM))
        return

    # 计算各列最大字符宽度 (考虑中文字符2宽度)
    def visual_len(s: Any) -> int:
        st = str(s)
        length = 0
        for ch in st:
            length += 2 if ord(ch) > 127 else 1
        return length

    col_widths = [visual_len(h) for h in headers]
    for row in rows:
        for idx, val in enumerate(row):
            if idx < len(col_widths):
                col_widths[idx] = max(col_widths[idx], visual_len(val))

    def pad(s: Any, width: int, right_align: bool = False) -> str:
        st = str(s)
        v_len = visual_len(st)
        spaces = max(0, width - v_len)
        return (" " * spaces + st) if right_align else (st + " " * spaces)

    # 打印表头
    head_line = "  ".join(pad(c(h, Colors.BOLD), col_widths[i] + (len(c(h, Colors.BOLD)) - len(h))) for i, h in enumerate(headers))
    sep_line = "  ".join("─" * w for w in col_widths)
    print(head_line)
    print(c(sep_line, Colors.DIM))

    # 打印行
    for row in rows:
        line_parts = []
        for i, val in enumerate(row):
            is_right = align and i < len(align) and align[i] == "right"
            w = col_widths[i]
            line_parts.append(pad(val, w, right_align=is_right))
        print("  ".join(line_parts))
    print()

def print_json(data: Any):
    """
    机器模式纯 JSON 输出 (无额外修饰)
    """
    print(json.dumps(data, ensure_ascii=False, indent=2))
