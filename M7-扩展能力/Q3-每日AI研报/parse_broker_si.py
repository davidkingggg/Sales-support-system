# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

url = 'https://x.qhkch.com/broker/si'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req, timeout=10) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

# 提取所有 table
tables = re.findall(r'<table[^>]*>(.*?)</table>', html, re.DOTALL)
print(f"Total tables: {len(tables)}")
for i, t in enumerate(tables):
    # 提取 th
    ths = re.findall(r'<th[^>]*>(.*?)</th>', t, re.DOTALL)
    clean_ths = [re.sub(r'<[^>]+>', '', th).strip() for th in ths]
    # 提取 tr 前两行
    trs = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.DOTALL)
    print(f"\n--- Table {i+1} (rows: {len(trs)}) ---")
    print("Headers:", [h for h in clean_ths if h])
    if len(trs) > 1:
        tds = re.findall(r'<td[^>]*>(.*?)</td>', trs[1], re.DOTALL)
        clean_tds = [re.sub(r'<[^>]+>', '', td).strip() for td in tds]
        print("Row 1:", [d for d in clean_tds if d][:8])
