# -*- coding: utf-8 -*-
import urllib.request
import urllib.parse
import http.cookiejar

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

# 尝试访问 login.php
headers = {'User-Agent': 'Mozilla/5.0'}
for p in ['/login.php', '/ajax/user_login.php', '/ajax/login.php', '/api/login']:
    url = 'https://x.qhkch.com' + p
    try:
        req = urllib.request.Request(url, headers=headers)
        with opener.open(req, timeout=5) as resp:
            print(f"{p} -> {resp.getcode()}, len {len(resp.read())}")
    except Exception as e:
        print(f"{p} -> {e}")
