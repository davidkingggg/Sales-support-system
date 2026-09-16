# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

for path in ['/variety/si/position', '/broker/si']:
    url = 'https://x.qhkch.com' + path
    print(f"=== Fetching {url} ===")
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode('utf-8', errors='ignore')
        print(f"Len: {len(html)}")
        # 查找 title
        title_m = re.search(r'<title>(.*?)</title>', html)
        if title_m:
            print("Title:", title_m.group(1))
        
        # 查找包含中信、国泰、永安、净持仓等关键词
        keywords = ['中信', '国泰', '永安', '银河', '华泰', '净持仓', '多头', '空头', '龙虎榜']
        found = [k for k in keywords if k in html]
        print("Found keywords:", found)

        # 查找表格或 JSON 数据块
        tables = re.findall(r'<table[^>]*>.*?</table>', html, re.DOTALL)
        print("Tables count:", len(tables))

        # 查找 inline json (如 var data = ... 或 let rows = ...)
        json_snippets = re.findall(r'(?:let|var|const)\s+([a-zA-Z0-9_]+)\s*=\s*(\[\{.*?\}\]);', html, re.DOTALL)
        for var_name, j_str in json_snippets[:3]:
            print(f"Variable {var_name} (len {len(j_str)}): {j_str[:150]}...")
