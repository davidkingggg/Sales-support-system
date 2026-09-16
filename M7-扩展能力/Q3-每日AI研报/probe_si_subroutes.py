# -*- coding: utf-8 -*-
import urllib.request
import re

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

paths = [
    '/variety/si',
    '/variety/si/detail',
    '/variety/si/rank',
    '/variety/si/broker',
    '/variety_broker/si',
    '/variety/si/structure',
    '/market/variety/si',
    '/variety/si/seat'
]

for p in paths:
    u = 'https://x.qhkch.com' + p
    try:
        req = urllib.request.Request(u, headers=headers)
        with urllib.request.urlopen(req, timeout=4) as resp:
            content = resp.read().decode('utf-8', errors='ignore')
            has_si_table = ('多单' in content or '空单' in content or '席位' in content)
            print(f"{p} -> {resp.getcode()}, len {len(content)}, has_si_table: {has_si_table}")
    except Exception as e:
        print(f"{p} -> {e}")
