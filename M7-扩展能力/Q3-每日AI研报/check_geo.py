import json
import re

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\china_geo.js', 'r', encoding='utf-8') as f:
    content = f.read()

# 查找 echarts.registerMap('china', ...)
print("Length of china_geo.js:", len(content))
# 抓取其中的 features
features = re.findall(r'"properties":\s*\{"id":\s*"[^"]*",\s*"name":\s*"([^"]+)"', content)
if not features:
    features = re.findall(r'"name":\s*"([^"]+)"', content)
print("Detected feature names:", features[:35])
