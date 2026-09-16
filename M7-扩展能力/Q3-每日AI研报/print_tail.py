# -*- coding: utf-8 -*-
with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\china_geo.js', 'r', encoding='utf-8') as f:
    text = f.read()

print("File len:", len(text))
print("End 200 chars:")
print(repr(text[-200:]))
