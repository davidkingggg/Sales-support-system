# -*- coding: utf-8 -*-
"""
test_ui_naming.py — 用户界面模块编码泄漏护栏测试

规则（《GUI与CLI完善方案》V1.1 §3 命名规范表）：
  用户可见界面（dashboard.html 可见文本 / sales_gui.py 控件文案 / sales_cli.py help）
  不得出现内部模块编码 M1~M7。

白名单（不算违规）：
  - HTML 注释 <!-- ... -->、JS 注释 // ... 与 /* ... */
  - JS 标识符（变量/函数/ID，如 M7ReportModal、btnPushM7、M7_REPORT）
  - Python 代码注释 # ...、docstring 中的技术说明
  - API 路径（/api/m7/* 为兼容别名，技术层允许）

运行：python test_ui_naming.py
"""
import re
import sys
import os

BASE = os.path.dirname(os.path.abspath(__file__))

M_CODE = re.compile(r'\bM[1-7]\b')

DASHBOARD = os.path.join(BASE, "dashboard.html")
DASHBOARD_M8 = os.path.join(BASE, "M8-前端展示", "综合概念视图.html")
SALES_GUI = os.path.join(BASE, "sales_gui.py")
SALES_CLI = os.path.join(BASE, "sales_cli.py")

failures = []


def strip_html_comments(html):
    return re.sub(r'<!--[\s\S]*?-->', '', html)


def strip_js_comments(js):
    js = re.sub(r'/\*[\s\S]*?\*/', '', js)
    js = re.sub(r'(^|\s)//[^\n]*', r'\1', js)
    return js


def strip_js_identifiers(js):
    # 去掉标识符形态的 M7xxx / xxx_M7_xxx（ camelCase / snake_case 上下文）
    js = re.sub(r'\bM[1-7][A-Za-z0-9_]*', '', js)
    js = re.sub(r'[A-Za-z0-9_]*_?M[1-7](?:_[A-Za-z0-9_]*)?(?![0-9A-Za-z])', '', js)
    return js


def strip_api_paths(text):
    return text.replace('/api/m7', '/api/REPORT_ALIAS')


def check_dashboard(path, label):
    """大屏：剥离注释/标识符/API路径后，剩余可见文本不得含 M 码"""
    if not os.path.exists(path):
        failures.append(f"{label}: 文件不存在 {path}")
        return
    html = open(path, encoding='utf-8').read()
    html = strip_html_comments(html)
    # 提取 <script> 块单独处理
    scripts = re.findall(r'<script[\s\S]*?</script>', html)
    html = re.sub(r'<script[\s\S]*?</script>', '', html)
    for seg in scripts:
        seg = strip_js_comments(seg)
        seg = strip_js_identifiers(seg)
        html += strip_api_paths(seg)
    html = strip_api_paths(html)
    for i, line in enumerate(html.splitlines(), 1):
        if M_CODE.search(line):
            failures.append(f"{label}: 第{i}行含模块编码 → {' '.join(line.split())[:80]}")


def check_sales_gui(path):
    """运维台：剥离 # 注释 / docstring / 标识符后，控件文案不得含 M 码"""
    src = open(path, encoding='utf-8').read()
    src = re.sub(r'"""[\s\S]*?"""', '', src)          # docstring
    src = re.sub(r'^\s*#.*$', '', src, flags=re.M)     # 注释
    src = strip_js_identifiers(src)                     # M7_REPORT 等标识符
    src = strip_api_paths(src)
    for i, line in enumerate(src.splitlines(), 1):
        if M_CODE.search(line):
            failures.append(f"sales_gui.py: 第{i}行含模块编码 → {' '.join(line.split())[:80]}")


def check_sales_cli(path):
    """CLI：help/description 文案不得含 M 码（子命令名 m1~m7 不受影响）"""
    src = open(path, encoding='utf-8').read()
    src = re.sub(r'"""[\s\S]*?"""', '', src)
    src = re.sub(r'^\s*#.*$', '', src, flags=re.M)
    for i, line in enumerate(src.splitlines(), 1):
        # 只检查 help= 字符串文案
        for m in re.finditer(r'help="([^"]*)"', line):
            if M_CODE.search(m.group(1)):
                failures.append(f"sales_cli.py: 第{i}行 help 文案含模块编码 → {m.group(1)}")


def main():
    print("=" * 60)
    print("UI 命名护栏测试（模块编码泄漏检查）")
    print("=" * 60)

    check_dashboard(DASHBOARD, "dashboard.html")
    check_dashboard(DASHBOARD_M8, "M8-前端展示/综合概念视图.html")
    check_sales_gui(SALES_GUI)
    check_sales_cli(SALES_CLI)

    # 双副本一致性检查
    if os.path.exists(DASHBOARD) and os.path.exists(DASHBOARD_M8):
        same = open(DASHBOARD, 'rb').read() == open(DASHBOARD_M8, 'rb').read()
        if same:
            print("  ✓ 大屏双副本一致（dashboard.html ↔ 综合概念视图.html）")
        else:
            failures.append("双副本不一致: dashboard.html 与 M8-前端展示/综合概念视图.html 内容分叉")

    if failures:
        print(f"\n✗ 未通过：共 {len(failures)} 处违规\n")
        for f in failures:
            print("  - " + f)
        sys.exit(1)
    else:
        print("\n✓ 全部通过：三个界面 0 处模块编码泄漏，双副本一致")
        sys.exit(0)


if __name__ == "__main__":
    main()
