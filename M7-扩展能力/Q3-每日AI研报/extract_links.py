# -*- coding: utf-8 -*-
import urllib.request
import re

url = 'https://x.qhkch.com/variety/si'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

links = re.findall(r'<a[^>]+href=[\'"]([^\'"]+)[\'"][^>]*>(.*?)</a>', html, re.DOTALL)
print("Links in variety/si:")
for href, text in links:
    clean_text = re.sub(r'<[^>]+>', '', text).strip()
    if any(k in clean_text for k in ['持仓', '席位', '龙虎', '排名', '分析', '结构', '成交', '机构']):
        print(f"  {clean_text} -> {href}")
