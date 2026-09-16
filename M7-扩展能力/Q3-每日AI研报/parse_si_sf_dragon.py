# -*- coding: utf-8 -*-
import urllib.request
import re
import sys
sys.stdout.reconfigure(encoding='utf-8')

headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

def parse_dragon_tiger(variety_code):
    url = f'https://x.qhkch.com/variety/position?variety={variety_code}'
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=10) as resp:
        html = resp.read().decode('utf-8', errors='ignore')

    tables = re.findall(r'<table[^>]*>(.*?)</table>', html, re.DOTALL)
    print(f"\n=================== {variety_code.upper()} 龙虎榜 ===================")
    for i, t in enumerate(tables[:2]):
        ths = [re.sub(r'<[^>]+>', '', th).strip() for th in re.findall(r'<th[^>]*>(.*?)</th>', t, re.DOTALL)]
        trs = re.findall(r'<tr[^>]*>(.*?)</tr>', t, re.DOTALL)
        print(f"\n--- {'多头榜' if i==0 else '空头榜'} (Table {i+1}) ---")
        print("Header:", ths)
        for r_idx, tr in enumerate(trs[1:11], start=1):
            tds = [re.sub(r'<[^>]+>', '', td).strip() for td in re.findall(r'<td[^>]*>(.*?)</td>', tr, re.DOTALL)]
            print(f"  #{r_idx}: {tds}")

parse_dragon_tiger('si')
parse_dragon_tiger('sf')
