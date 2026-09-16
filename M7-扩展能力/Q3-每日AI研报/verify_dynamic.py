import re
import sys

sys.stdout.reconfigure(encoding='utf-8')
with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\reports\daily_report_latest.html', 'r', encoding='utf-8') as f:
    html = f.read()

print('=== 动态验证检查 ===')
print('1. 报告标题与日期:', re.findall(r'<title>(.*?)</title>', html)[0])
print('2. 顶部健康度声明:', re.findall(r'<p class="note">(.*?)</p>', html)[0])
print('3. 期货总览表格:', re.findall(r'<tr><td>(工业硅 SI2611.*?)</tr>', html)[0])
print('4. 第一条最新快讯:', re.findall(r'<li>(.*?)</li>', html)[0])
print('5. 动态决策建议:', re.findall(r'<div class="strat buy">(.*?)</div>', html)[0])
