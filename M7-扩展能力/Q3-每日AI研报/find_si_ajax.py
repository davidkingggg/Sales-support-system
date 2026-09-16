# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

url = 'https://x.qhkch.com/variety/si'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
with urllib.request.urlopen(req) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

# 搜索包含 url 的 js 语句
matches = re.findall(r'(\$\.get\([^)]+\)|\$\.post\([^)]+\)|\$\.ajax\([^)]+\)|fetch\([^)]+\)|axios\.[a-z]+\([^)]+\))', html)
print("Ajax calls in variety/si:")
for m in matches:
    print(" ", m)

# 搜索所有的 API 路径
apis = re.findall(r'[\'"](/ajax/[^\'"]+|/api/[^\'"]+)[\'"]', html)
print("APIs in variety/si:")
for a in set(apis):
    print(" ", a)
