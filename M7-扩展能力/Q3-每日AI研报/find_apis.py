# -*- coding: utf-8 -*-
import urllib.request
import re

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
}

for js_url in [
    'https://cdn.qhkch.com/dist-js/varietyFrame2.js?v=c6663736-20260726',
    'https://cdn.qhkch.com/dist-js/dotindex.js?v=c6663736'
]:
    print("Fetching:", js_url)
    try:
        req = urllib.request.Request(js_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            content = resp.read().decode('utf-8', errors='ignore')
            # 搜索 api 路径
            apis = re.findall(r'(/api/[a-zA-Z0-9_/]+)', content)
            print("Found APIs:", set(apis[:25]))
            # 搜索 rank / position 相关的字符串
            ranks = re.findall(r'([a-zA-Z0-9_]*rank[a-zA-Z0-9_]*)', content, re.I)
            print("Rank terms:", set(ranks[:15]))
            # 搜索 login
            logins = re.findall(r'([a-zA-Z0-9_/]*login[a-zA-Z0-9_/]*)', content, re.I)
            print("Login terms:", set(logins[:10]))
    except Exception as e:
        print("Failed:", e)
