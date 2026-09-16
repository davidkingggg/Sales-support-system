# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

urls = [
    'https://x.qhkch.com/variety/position?variety=si',
    'https://x.qhkch.com/variety/net_position?variety=si',
    'https://x.qhkch.com/variety/structure?variety=si'
]

for u in urls:
    req = urllib.request.Request(u, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
            print(f"=== URL {u} ===")
            print("Status:", resp.getcode(), "Len:", len(html))
            # 搜索中信、国泰君安、银河、永安
            brokers = re.findall(r'(中信期货|国泰君安|银河期货|永安期货|华泰期货|浙商期货|东证期货)', html)
            print("Brokers matched:", len(brokers), set(brokers))
            # 搜索表格
            tables = re.findall(r'<table[^>]*>(.*?)</table>', html, re.DOTALL)
            print("Tables found:", len(tables))
            for i, t in enumerate(tables[:3]):
                ths = [re.sub(r'<[^>]+>', '', th).strip() for th in re.findall(r'<th[^>]*>(.*?)</th>', t, re.DOTALL)]
                print(f" Table {i+1} headers:", ths[:8])
    except Exception as e:
        print(f"Error {u}:", e)
