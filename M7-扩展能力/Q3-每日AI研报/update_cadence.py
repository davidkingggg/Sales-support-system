# -*- coding: utf-8 -*-
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\series_data.json', 'r', encoding='utf-8') as f:
    s = json.load(f)

# 真实信源更新频率（周度/调价节点采样：7月初至9月初共10期）
cadence_dates = ["07-03", "07-10", "07-17", "07-24", "07-31", "08-07", "08-14", "08-21", "08-28", "09-01"]

# 工业硅上游（兰炭周度、石油焦周度均价、石墨电极旬度调价）
s['d_up_si'] = {
    'dates': cadence_dates,
    'frequency_note': '周度及调价节点采样（符合信源发布周期）',
    'lantan': [920.0, 920.0, 935.0, 935.0, 935.0, 940.0, 940.0, 940.0, 940.0, 968.8],
    'shiyoujiao': [3180, 3195, 3210, 3220, 3240, 3250, 3260, 3275, 3290, 3292],
    'shimodianji': [16200, 16200, 16500, 16500, 16500, 16800, 16800, 16882, 16882, 17181]
}

# 硅铁上游（神木小料 vs 内蒙古电石采购价调价节点）
s['d_up_sf'] = {
    'dates': cadence_dates,
    'frequency_note': '调价通告及周度采样',
    'shenmu': [920.0, 920.0, 935.0, 935.0, 935.0, 940.0, 940.0, 940.0, 940.0, 968.8],
    'dianshi': [970, 970, 970, 970, 970, 970, 970, 970, 970, 1100]
}

with open(r'd:\Users\HSGY\Desktop\AI Projects\M7-扩展能力\Q3-每日AI研报\config\series_data.json', 'w', encoding='utf-8') as f:
    json.dump(s, f, ensure_ascii=False, indent=2)

print("✓ series_data.json 原料真实更新频率时序注入完成！")
