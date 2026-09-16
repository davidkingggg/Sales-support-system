# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

for path in ['/variety/si', '/variety/si/detail', '/variety/si/rank', '/variety/si/position']:
    url = 'https://x.qhkch.com' + path
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            # 搜索包含“手”或者机构名称的段落
            brokers = re.findall(r'(中信期货|国泰君安|银河期货|永安期货|华泰期货|浙商期货|东证期货|广发期货|光大期货|申银万国)', html)
            print(f"Path {path} -> Length: {len(html)}, Brokers found count: {len(brokers)}, unique: {set(brokers)}")
    except Exception as e:
        print(f"Path {path} -> {e}")
