# -*- coding: utf-8 -*-
import urllib.request
import re

req = urllib.request.Request('https://cdn.qhkch.com/dist-js/varietyFrame2.js?v=c6663736-20260726', headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as resp:
    txt = resp.read().decode('utf-8', errors='ignore')

matches = re.findall(r'[\'"]([^\'"]*(?:\.php|/api/|/ajax/)[^\'"]*)[\'"]', txt)
print("Endpoints in varietyFrame2.js:")
for m in sorted(set(matches)):
    print(" ", m)
