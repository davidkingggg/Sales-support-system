# -*- coding: utf-8 -*-
"""
server.py — AI 销售协同中台 · 统一 HTTP 与 API 生产服务入口
直接调用并复用 web_server.py 完整功能，支持：
1. GET  /api/cockpit           - M3 领导驾驶舱全景数据 (KPI/15节点/风险红灯区/行情)
2. POST /api/action/ding       - 钉钉协同 DING / 待办派发 (真实下发 Webhook 并精准 @ 责任人与王芏洋)
3. GET  /api/customer/profile   - M4 客户 360° 全景画像穿透 (支持客户ID与中文名称)
4. GET  /api/training/data      - M5 培训中心五册大纲、随堂测验题库与任务制审计清单
5. GET  /api/knowledge/search   - M6 工业硅销售知识库秒级检索与出处溯源
6. GET  /api/m7/latest         - M7 每日 AI 日度研报最新 HTML 嵌入流 (支持 iframe 直显)
7. POST /api/m7/generate       - M7 日度研报立即生成与钉钉群分发
8. 静态资源托管 (dashboard.html, M8-前端展示/综合概念视图.html, outputs/)
"""
import sys
import web_server

if __name__ == "__main__":
    port = 8866
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    web_server.start_gui_server(port=port, open_browser=False, blocking=True)
