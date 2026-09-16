# -*- coding: utf-8 -*-
import urllib.request
import re

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}

for path in ['/variety/si', '/market/si', '/variety/sf', '/market/sf']:
    u = 'https://x.qhkch.com' + path
    try:
        req = urllib.request.Request(u, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            print(f"URL {path} -> {resp.getcode()}, len {len(html)}")
            # 搜索页面内的接口请求
            apis = re.findall(r'https?://[^"\'\s]+/api/[^"\'\s]+', html)
            print("  Found full APIs:", set(apis))
    except Exception as e:
        print(f"URL {path} -> {e}")
