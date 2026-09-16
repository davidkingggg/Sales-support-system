import urllib.request
import json
import sys

sys.stdout.reconfigure(encoding='utf-8')
base = 'https://wljlp47f.qwenwork.host'
ov = json.loads(urllib.request.urlopen(base + '/api/overview').read().decode('utf-8'))
print(f"Total categories: {len(ov.get('categories', []))}")
for c in ov.get('categories', []):
    print(f"[{c.get('module')}] {c.get('category')} | 价格:{c.get('latest',{}).get('price')} | 7日:{c.get('chg7')}% | 30日:{c.get('chg30')}% | 信号:{c.get('signal')}")

print("\n--- Alerts ---")
for a in ov.get('alerts', []):
    print(a)

print("\n--- News Sample ---")
news = json.loads(urllib.request.urlopen(base + '/api/news').read().decode('utf-8'))
for n in news.get('project', [])[:6]:
    print(n)
