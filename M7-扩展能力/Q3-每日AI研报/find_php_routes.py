# -*- coding: utf-8 -*-
import urllib.request
import re

req = urllib.request.Request('https://cdn.qhkch.com/dist-js/variety.js?v=c6663736', headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as resp:
    txt = resp.read().decode('utf-8', errors='ignore')

# 搜索包含 .php 或者 /ajax/ 的字符串
matches = re.findall(r'[\'"]([^\'"]*(?:\.php|/ajax/)[^\'"]*)[\'"]', txt)
for m in set(matches):
    print(m)
