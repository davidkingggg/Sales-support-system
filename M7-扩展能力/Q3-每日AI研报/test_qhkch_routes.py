# -*- coding: utf-8 -*-
import urllib.request

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

paths = [
    '/position/si',
    '/rank/si',
    '/rank',
    '/seat/si',
    '/dragon/si',
    '/broker/si',
    '/variety/si/position',
    '/variety/si/rank',
    '/market/seat',
    '/hold/si',
    '/variety_hold/si',
    '/variety_rank/si',
    '/member_rank/si'
]

for p in paths:
    url = 'https://x.qhkch.com' + p
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=4) as resp:
            print(f"{p} -> {resp.getcode()} (len {len(resp.read())})")
    except Exception as e:
        print(f"{p} -> {e}")
