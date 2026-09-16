# -*- coding: utf-8 -*-
import urllib.request
import re

for u in ['https://cdn.qhkch.com/dist-js/dotindex.js?v=c6663736', 'https://cdn.qhkch.com/dist-js/varietyFrame2.js?v=c6663736-20260726']:
    req = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req) as resp:
        txt = resp.read().decode('utf-8', errors='ignore')
        m = re.findall(r'[\'"]([^\'"]*login[^\'"]*)[\'"]', txt, re.IGNORECASE)
        print(u, 'Login matches:', set(m[:20]))

        # 查找 post 请求
        posts = re.findall(r'\$\.post\s*\(\s*[\'"]([^\'"]+)[\'"]', txt)
        print(u, 'Post endpoints:', set(posts))

        # 查找 ajax 请求
        ajaxs = re.findall(r'\$\.ajax\s*\(\s*\{[^}]*url\s*:\s*[\'"]([^\'"]+)[\'"]', txt)
        print(u, 'Ajax endpoints:', set(ajaxs))
