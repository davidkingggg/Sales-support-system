# -*- coding: utf-8 -*-
import urllib.request
import re

req = urllib.request.Request('https://cdn.qhkch.com/dist-js/variety.js?v=c6663736', headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req, timeout=10) as resp:
    txt = resp.read().decode('utf-8', errors='ignore')

print("variety.js length:", len(txt))
# 查找所有的 url: '/...' 或 url: "..."
urls = re.findall(r'url\s*:\s*[\'"]([^\'"]+)[\'"]', txt)
print("Ajax URLs in variety.js:")
for u in set(urls):
    print(" ", u)

# 查找包含 ajax 的路径
ajax_paths = re.findall(r'[\'"](/ajax/[^\'"]+)[\'"]', txt)
print("Ajax paths:")
for a in set(ajax_paths):
    print(" ", a)
