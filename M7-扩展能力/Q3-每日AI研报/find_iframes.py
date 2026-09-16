# -*- coding: utf-8 -*-
import urllib.request
import re

url = 'https://x.qhkch.com/variety/si'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

iframes = re.findall(r'<iframe[^>]+src=[\'"]([^\'"]+)[\'"]', html)
print("Iframes in variety/si:")
for f in iframes:
    print(" ", f)
