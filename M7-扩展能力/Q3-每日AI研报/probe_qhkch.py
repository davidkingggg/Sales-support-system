# -*- coding: utf-8 -*-
import urllib.request
import urllib.parse
import json
import http.cookiejar
import re

cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://x.qhkch.com/',
    'Accept': 'application/json, text/plain, */*'
}

# 1. 尝试探测登录相关脚本或接口
req = urllib.request.Request('https://x.qhkch.com/login', headers=headers)
try:
    with opener.open(req, timeout=8) as resp:
        html = resp.read().decode('utf-8', errors='ignore')
        print("Login page status:", resp.getcode())
        # 查找包含 login 相关的 api 字符串
        apis = re.findall(r'[\'"](/api/[^\'"]+)[\'"]', html)
        print("Found APIs:", apis[:15])
        # 查找 js 文件
        scripts = re.findall(r'src=[\'"]([^\'"]+\.js)[\'"]', html)
        print("Found scripts:", scripts[:10])
except Exception as e:
    print("Fetch login page failed:", e)
