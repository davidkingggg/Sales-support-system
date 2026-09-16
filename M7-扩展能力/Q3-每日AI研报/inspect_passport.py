# -*- coding: utf-8 -*-
import urllib.request
import re

url = 'https://passport.qhkch.com/login'
req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        print("Status:", resp.getcode())
        html = resp.read().decode('utf-8', errors='ignore')
        print("HTML len:", len(html))
        # 查找 input
        for inp in re.findall(r'<input[^>]+>', html):
            print("  Input:", inp)
        # 查找 form
        for f in re.findall(r'<form[^>]*>', html):
            print("  Form:", f)
        # 查找包含 login 的 api
        apis = re.findall(r'[\'"]([^\'"]*login[^\'"]*)[\'"]', html)
        print("  Login APIs:", set(apis[:10]))
except Exception as e:
    print("Failed:", e)
