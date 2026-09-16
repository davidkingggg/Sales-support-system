# -*- coding: utf-8 -*-
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\china_geo.js', 'r', encoding='utf-8') as f:
    text = f.read()

prefix = "var CHINA_GEO="
suffix = ";echarts.registerMap('china',CHINA_GEO);"

s = text[len(prefix):-len(suffix)].strip()
if s.endswith(';'):
    s = s[:-1]
geo = json.loads(s)
for i, feat in enumerate(geo['features']):
    print(f"{i+1}: {feat['properties']['name']}")
