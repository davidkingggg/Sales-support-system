# -*- coding: utf-8 -*-
import json
import re
import sys

sys.stdout.reconfigure(encoding='utf-8')

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\china_geo.js', 'r', encoding='utf-8') as f:
    text = f.read()

# 截取 echarts.registerMap('china', ...) 中的 json
match = re.search(r'echarts\.registerMap\(\s*[\'"]china[\'"]\s*,\s*(\{.*\})\s*\);?', text, re.DOTALL)
if match:
    geo_json_str = match.group(1)
    geo_json = json.loads(geo_json_str)
    print("Found geojson, type:", geo_json.get("type"))
    names = [feat["properties"]["name"] for feat in geo_json.get("features", [])]
    print("Names in geojson:")
    for n in names:
        print(repr(n), n)
else:
    print("registerMap regex not matched!")
