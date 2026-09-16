# -*- coding: utf-8 -*-
import urllib.request
import re

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
}

req = urllib.request.Request('https://x.qhkch.com/', headers=headers)
with urllib.request.urlopen(req, timeout=10) as resp:
    html = resp.read().decode('utf-8', errors='ignore')

scripts = re.findall(r'<script[^>]+src=[\'"]([^\'"]+)[\'"]', html)
print("Scripts on homepage:")
for s in scripts:
    print(s)

# 看看网页内有没有 inline 的关键词
matches = re.findall(r'(login|auth|dragon|rank|position|member)', html, re.I)
print("Keywords found:", set(matches))
