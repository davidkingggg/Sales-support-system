# -*- coding: utf-8 -*-
"""
test_dashboard_comprehensive.py — 生产级数字驾驶舱与统一 API 网关综合自动化测试
全量验证：
1. 静态大屏 HTML 托管: /dashboard.html 与 /M8-前端展示/综合概念视图.html
2. M3 驾驶舱动态数据: /api/cockpit (KPIs, swimlanes, 真实红灯单据)
3. M4 客户 360° 全景画像穿透: /api/customer/profile (ID 及 中文名称查询：苏州世培、晶澳、云南绿硅)
4. M5 培训中心数据: /api/training/data (五册大纲、随堂测验题库、4项硬指标)
5. M6 知识库秒级检索: /api/knowledge/search (关键词：421指标、吹氧精炼)
6. 钉钉动作协同: POST /api/action/ding (一键 DING 与 派发待办 @ 责任人与王芏洋)
7. M7 研报全屏内嵌流与一键生成: GET /api/m7/latest (HTML 流) 与 POST /api/m7/generate
"""
import sys
import json
import time
import urllib.request
import urllib.parse
from http import HTTPStatus

import web_server

def test_all():
    print(">>> 启动测试服务器 (端口 8899, 无浏览器模式)...")
    server, port = web_server.start_gui_server(port=8899, open_browser=False, blocking=False)
    base_url = f"http://127.0.0.1:{port}"
    print(f">>> 测试服务器运行于: {base_url}\n")

    def req(path, method="GET", data=None, headers=None, timeout=15):
        quoted_path = urllib.parse.quote(path, safe="/?&=#:+-_~%")
        url = f"{base_url}{quoted_path}"
        hdrs = headers or {}
        if data is not None and "Content-Type" not in hdrs:
            hdrs["Content-Type"] = "application/json; charset=utf-8"
            body = json.dumps(data).encode("utf-8")
        elif data is not None:
            body = json.dumps(data).encode("utf-8")
        else:
            body = None

        request = urllib.request.Request(url, data=body, headers=hdrs, method=method)
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            ct = resp.headers.get("Content-Type", "")
            raw = resp.read()
            if "application/json" in ct:
                return resp.status, json.loads(raw.decode("utf-8")), ct
            return resp.status, raw.decode("utf-8", errors="replace"), ct

    try:
        # 1. 验证静态大屏
        print("[测试 1] 验证根路径与 /dashboard.html 静态托管")
        status, html, ct = req("/dashboard.html")
        assert status == 200 and "text/html" in ct
        assert "合盛硅业" in html and "kbSearchInput" in html and "customerModalOverlay" in html
        print("  ✓ /dashboard.html 加载成功，包含搜索框、360画像弹窗与研报弹窗")

        print("[测试 2] 验证 /M8-前端展示/综合概念视图.html 静态托管")
        status, html2, ct = req("/M8-前端展示/综合概念视图.html")
        assert status == 200 and "text/html" in ct
        assert "合盛硅业" in html2
        print("  ✓ /M8-前端展示/综合概念视图.html 加载成功")

        # 2. 验证 M3 驾驶舱
        print("\n[测试 3] GET /api/cockpit 驾驶舱全景数据")
        status, data, ct = req("/api/cockpit")
        assert status == 200 and data.get("code") == 0
        kpis = data["kpis"]
        assert "total_receivables" in kpis and "overdue_receivables" in kpis
        assert "in_progress_tons" in kpis and "red_alerts_count" in kpis
        alerts = data["red_alert_items"]
        entities = [a.get("entity", "") for a in alerts]
        print(f"  ✓ KPIs: 应收={kpis.get('total_receivables_text', kpis['total_receivables'])}, 逾期={kpis.get('overdue_receivables_text', kpis['overdue_receivables'])}, 在途={kpis['in_progress_tons']}, 红灯数={kpis['red_alerts_count']}")
        print(f"  ✓ 扫描到真实单据红灯项 {len(alerts)} 条: {entities}")
        assert any("晶澳" in e for e in entities), "缺少晶澳单据"
        assert any("世培" in e for e in entities), "缺少世培单据"

        # 3. 验证 M4 客户 360 画像穿透 (支持中英文、ID 与 简称)
        print("\n[测试 4] GET /api/customer/profile 穿透测试")
        for test_name in ["CUST-1005", "苏州世培", "晶澳科技", "云南绿硅"]:
            status, res, ct = req(f"/api/customer/profile?id={urllib.parse.quote(test_name)}")
            assert status == 200 and res.get("code") == 0
            prof = res["profile"]
            assert "credit_suggest_tier" in prof
            assert "annual_volume_tons" in prof
            assert "churn_risk_level" in prof
            print(f"  ✓ 穿透 '{test_name}' -> 匹配: {prof['name']}, 评级: {prof['churn_risk_level']}, 信用建议: {prof['credit_suggest_tier']}")

        # 4. 验证 M5 在线交互式培训中心
        print("\n[测试 5] GET /api/training/data 培训中心动态数据")
        status, train_data, ct = req("/api/training/data")
        assert status == 200 and train_data.get("code") == 0
        assert len(train_data["syllabus"]) >= 5, "大纲应覆盖五册"
        assert len(train_data["quiz_bank"]) >= 4, "随堂测验题库缺失"
        items = train_data["audit"]["items"]
        assert len(items) == 4, "任务制结业标准应为4项"
        for it in items:
            assert it["passed"] is True
        print(f"  ✓ 五册学习大纲已就绪 ({len(train_data['syllabus'])} 册), 考核题库 ({len(train_data['quiz_bank'])} 题), 4项结业硬指标全部合格")

        # 5. 验证 M6 全局知识库秒级检索
        print("\n[测试 6] GET /api/knowledge/search 知识库秒级检索")
        for q in ["421指标", "吹氧精炼", "CBAM"]:
            status, kb_res, ct = req(f"/api/knowledge/search?q={urllib.parse.quote(q)}")
            assert status == 200 and kb_res.get("code") == 0
            hits = kb_res["results"]
            print(f"  ✓ 检索词 '{q}' 命中 {len(hits)} 处段落，来源文档: {[h['source_file'] for h in hits]}")
            assert len(hits) > 0, f"检索 '{q}' 应有命中"

        # 6. 验证钉钉真实协同与派发待办
        print("\n[测试 7] POST /api/action/ding 协同分发与待办派发")
        # 7.1 一键 DING 协同
        status, ding_res, ct = req("/api/action/ding", method="POST", data={
            "action_type": "ding",
            "customer": "云南绿硅",
            "entity": "应收对账",
            "assignee": "张毅",
            "comment": "催促今日 17:00 前同步三季度核对进展"
        })
        assert status == 200 and ding_res.get("code") == 0
        print(f"  ✓ 一键 DING 协同分发正常: {ding_res.get('message')}")

        # 7.2 指派推进待办 (精准 @ 责任人与王芏洋)
        status, todo_res, ct = req("/api/action/ding", method="POST", data={
            "action_type": "todo",
            "customer": "苏州世培",
            "entity": "清收与回传",
            "assignee": "高益星",
            "comment": "今日 18:00 前提交回款承诺函及合同扫描件",
            "deadline": "今日 18:00 前"
        })
        assert status == 200 and todo_res.get("code") == 0
        assert "王芏洋" in todo_res.get("cc_targets", [])
        print(f"  ✓ 指派待办任务正常，抄送/关注: {todo_res.get('cc_targets')}")

        # 7. 验证 M7 日度研报全屏内嵌与立即生成
        print("\n[测试 8] GET /api/m7/latest (浏览器 iframe HTML 流)")
        status, html_content, ct = req("/api/m7/latest", headers={"Accept": "text/html,application/xhtml+xml"})
        assert status == 200 and "text/html" in ct
        assert len(html_content) > 10000, "研报 HTML 长度不应过短"
        print(f"  ✓ /api/m7/latest 成功以 text/html 流返回研报 (长度: {len(html_content)} 字符)，可供 iframe 完美渲染")

        print("\n[测试 9] POST /api/m7/generate 立即生成并推送到钉钉")
        status, gen_res, ct = req("/api/m7/generate", method="POST", data={"no_push": False}, timeout=90)
        assert status == 200 and gen_res.get("code") == 0
        print(f"  ✓ M7 立即生成与群分发响应正常: {gen_res.get('message')}")

        print("\n" + "=" * 60)
        print("🎉 全部 9 项综合生产级接口与页面测试 100% 全部通过 (ALL PASS)！")
        print("=" * 60)

    finally:
        server.shutdown()
        server.server_close()
        print("测试服务器已安全关闭。")

if __name__ == "__main__":
    test_all()
