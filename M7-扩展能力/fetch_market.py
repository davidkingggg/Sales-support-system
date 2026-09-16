import urllib.request, urllib.parse, json

base = "https://wljlp47f.qwenwork.host"

def get(path):
    with urllib.request.urlopen(base + path, timeout=30) as r:
        return json.load(r)

out = {}

ov = get("/api/overview")
cats = [c for c in ov.get("categories", []) if c.get("module") == "工业硅"]
out["industrial_si"] = cats
cats2 = [c for c in ov.get("categories", []) if c.get("module") == "有机硅" and c.get("major") in ("DMC",)]
out["dmc"] = cats2

ser = get("/api/series?category=" + urllib.parse.quote("工业硅期货主力"))
s = ser.get("series", [])
out["fut_count"] = len(s)
out["fut_last30"] = s[-30:]

news = get("/api/news")
proj = news.get("project", [])[:6]
out["news"] = proj

print(json.dumps(out, ensure_ascii=False))
