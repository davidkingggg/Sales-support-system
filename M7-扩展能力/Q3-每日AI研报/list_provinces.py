# -*- coding: utf-8 -*-
import json
import sys
sys.stdout.reconfigure(encoding='utf-8')

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\china_geo.js', 'r', encoding='utf-8') as f:
    text = f.read()

# 去掉开头的 var CHINA_GEO=
json_str = text.split("var CHINA_GEO=", 1)[1].rsplit(";", 1)[0].strip()
geo = json.loads(json_str)

print("Total features:", len(geo['features']))
province_names = [f['properties']['name'] for f in geo['features']]
print("Province full names:")
for i, name in enumerate(province_names):
    print(f"{i+1}: {name}")
