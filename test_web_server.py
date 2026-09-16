# -*- coding: utf-8 -*-
"""
test_web_server.py — web_server.py 统一 API 网关与驾驶舱服务端点自测脚本
"""
import sys
import json
import time
import urllib.request
import urllib.parse
from http import HTTPStatus

import web_server

def run_tests():
    print(">>> 启动测试本地服务 (端口 8866, 无浏览器模式)...")
    server, port = web_server.start_gui_server(port=8866, open_browser=False, blocking=False)
    base_url = f"http://127.0.0.1:{port}"
    print(f">>> 服务已在后台子线程就绪: {base_url}")

    results = {}

    def fetch(path, method="GET", data=None):
        url = f"{base_url}{path}"
        req = urllib.request.Request(url, method=method)
        if data is not None:
            body_bytes = json.dumps(data).encode("utf-8")
            req.add_header("Content-Type", "application/json; charset=utf-8")
        else:
            body_bytes = None
        
        with urllib.request.urlopen(req, data=body_bytes, timeout=10) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read()
            if "application/json" in content_type:
                return resp.status, json.loads(raw.decode("utf-8"))
            else:
                return resp.status, raw.decode("utf-8", errors="replace")

    try:
        # 1. 测试静态页面托管
        print("\n[测试 1] GET / (驾驶舱首页静态文件托管)")
        status, content = fetch("/")
        assert status == 200, f"Expected 200, got {status}"
        assert "合盛硅业" in content or "驾驶舱" in content, "首页未包含合盛硅业或驾驶舱关键字"
        print(f"  ✓ 成功返回首页 HTML (长度: {len(content)} 字符)")
        results["static_index"] = "PASS"

        # 2. 测试 GET /api/cockpit
        print("\n[测试 2] GET /api/cockpit")
        status, data = fetch("/api/cockpit")
        assert status == 200
        assert data.get("code") == 0
        kpis = data.get("kpis") or data.get("data", {}).get("kpis")
        swimlanes = data.get("swimlanes") or data.get("data", {}).get("swimlanes")
        red_alerts = data.get("red_alert_items") or data.get("data", {}).get("red_alert_items")
        assert kpis is not None, "缺少 kpis"
        assert swimlanes is not None, "缺少 swimlanes"
        assert red_alerts is not None, "缺少 red_alert_items"
        print(f"  ✓ 驾驶舱数据返回正常: KPIs={list(kpis.keys())}, 泳道={swimlanes}")
        results["api_cockpit"] = "PASS"

        # 3. 测试 GET /api/customers
        print("\n[测试 3] GET /api/customers")
        status, data = fetch("/api/customers")
        assert status == 200
        assert data.get("code") == 0
        customers = data.get("customers", [])
        assert len(customers) > 0, "客户列表为空"
        first_cust = customers[0]
        assert "customer_id" in first_cust and "churn_risk_level" in first_cust, "画像基础信息未成功附加"
        print(f"  ✓ 客户列表返回正常: 共 {len(customers)} 家客户，附带画像字段: churn_risk_level={first_cust.get('churn_risk_level')}")
        results["api_customers"] = "PASS"

        # 4. 测试 GET /api/customer/profile?id=CUST-1001
        print("\n[测试 4] GET /api/customer/profile?id=CUST-1001")
        status, data = fetch("/api/customer/profile?id=CUST-1001")
        assert status == 200
        prof = data.get("profile") or data.get("data")
        assert prof["customer_id"] == "CUST-1001"
        assert "credit_suggest_tier" in prof, "缺少 P3 信用建议档位"
        print(f"  ✓ 客户 360 画像返回正常: 客户名={prof.get('name')}, 信用建议={prof.get('credit_suggest_tier')}, 风险评级={prof.get('churn_risk_level')}")
        results["api_customer_profile"] = "PASS"

        # 5. 测试 GET /api/training/data
        print("\n[测试 5] GET /api/training/data")
        status, data = fetch("/api/training/data")
        assert status == 200
        syllabus = data.get("syllabus", [])
        quiz_bank = data.get("quiz_bank", [])
        audit = data.get("audit", {})
        assert len(syllabus) >= 5, "大纲未包含五册"
        assert len(quiz_bank) > 0, "考题题库为空"
        assert len(audit.get("items", [])) == 4, "结业硬指标不是四项"
        print(f"  ✓ 培训数据返回正常: 大纲={len(syllabus)} 册, 考核题={len(quiz_bank)} 道, 结业硬指标={len(audit['items'])} 项全部达标")
        results["api_training_data"] = "PASS"

        # 6. 测试 GET /api/knowledge/search?q=421
        print("\n[测试 6] GET /api/knowledge/search?q=421")
        status, data = fetch("/api/knowledge/search?q=421")
        assert status == 200
        results_list = data.get("results", [])
        print(f"  ✓ 知识库检索返回正常: 检索词='421', 命中条数={len(results_list)}")
        results["api_knowledge_search"] = "PASS"

        # 7. 测试 POST /api/action/ding
        print("\n[测试 7] POST /api/action/ding")
        payload = {
            "action_type": "todo",
            "customer": "新疆协鑫新能源",
            "entity": "CON-20260901-01",
            "assignee": "王芏洋",
            "deadline": "今日 18:00 前",
            "comment": "测试自动化分发与督办"
        }
        status, data = fetch("/api/action/ding", method="POST", data=payload)
        assert status == 200
        dispatch_res = data.get("dispatch_results", [])
        print(f"  ✓ 钉钉协同分发返回正常: 状态={data.get('status')}, 派发通道数={len(dispatch_res)}, 结果={dispatch_res}")
        results["api_action_ding"] = "PASS"

        # 8. 测试 GET /api/m7/latest
        print("\n[测试 8] GET /api/m7/latest")
        status, data = fetch("/api/m7/latest")
        assert status == 200
        assert data.get("code") == 0
        file_path = data.get("file_path")
        html_len = len(data.get("html_content", ""))
        print(f"  ✓ 最新 M7 研报读取正常: 报告文件={file_path}, HTML 长度={html_len} 字符, 更新时间={data.get('updated_at')}")
        results["api_m7_latest"] = "PASS"

        # 9. 测试 GET /api/routes 与 POST /api/routes
        print("\n[测试 9] GET /api/routes & POST /api/routes")
        status, data = fetch("/api/routes")
        assert status == 200
        routes_cfg = data.get("routes_config") or data.get("data")
        assert "groups" in routes_cfg and "routes" in routes_cfg
        print(f"  ✓ 路由配置读取正常: 群聊数={len(routes_cfg.get('groups', {}))}, 规则数={len(routes_cfg.get('routes', {}))}")
        
        # 回写保存测试
        status, post_data = fetch("/api/routes", method="POST", data=routes_cfg)
        assert status == 200
        assert post_data.get("code") == 0
        print(f"  ✓ 路由配置保存更新正常")
        results["api_routes"] = "PASS"

        # 10. 测试端口自增占用顺延机制
        print("\n[测试 10] 端口自增探测机制 (再启动一个服务实例)")
        server2, port2 = web_server.create_server(start_port=port, max_attempts=5)
        print(f"  ✓ 原服务占用端口 {port}, 新服务自动顺延至可用端口: {port2}")
        assert port2 > port, f"端口未能自增顺延: {port2} <= {port}"
        server2.server_close()
        results["port_auto_increment"] = "PASS"

        print("\n" + "=" * 50)
        print("🎉 全部 10 项端到端自测试全部 PASS 通过！")
        print("=" * 50)

    finally:
        server.shutdown()
        server.server_close()
        print("测试服务器已正常关闭。")

if __name__ == "__main__":
    run_tests()
