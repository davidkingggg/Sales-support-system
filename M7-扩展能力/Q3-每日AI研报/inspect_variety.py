# -*- coding: utf-8 -*-
import urllib.request
import re

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}

req = urllib.request.Request('https://x.qhkch.com/variety/si', headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

print("HTML length:", len(html))
# 查找页面中的 script 标签或 AJAX 请求
scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
print("Inline scripts count:", len(scripts))
for i, s in enumerate(scripts):
    if 'si' in s.lower() or 'table' in s.lower() or 'ajax' in s.lower() or 'fetch' in s.lower():
        print(f"--- Script {i} snippet ---")
        print(s[:300])

# 查找外链脚本
ext_scripts = re.findall(r'<script[^>]+src=[\'"]([^\'"]+)[\'"]', html)
print("External scripts in variety/si:")
for s in ext_scripts:
    print(s)
