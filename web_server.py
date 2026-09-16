# -*- coding: utf-8 -*-
"""
web_server.py — AI 销售支持中台 · 轻量本地 Web 服务与统一 API 网关
1. 零外部第三方依赖：全量基于 Python 3.12 原生标准库 (http.server, urllib.parse, json, threading, webbrowser 等)
2. 端口自动检测与顺延绑定 (8866 -> 8867 ...)
3. 静态文件服务：默认托管 M8-前端展示/综合概念视图.html 作为驾驶舱大屏
4. 统一 RESTful API 网关：
   - GET  /api/cockpit               -> 驾驶舱指标全景 (kpis, swimlanes, red_alert_items, market_snapshot)
   - GET  /api/customers             -> CRM客户列表附带画像指标
   - GET  /api/customer/profile?id=  -> 客户360度画像与P3信用建议
   - GET  /api/training/data         -> M5五册大纲、考核题库与结业4项硬指标
   - GET  /api/knowledge/search?q=   -> M6知识库精准溯源检索
   - POST /api/action/ding           -> 真实分发钉钉卡片/待办，@责任人与王芏洋
   - GET  /api/m7/latest             -> 查找并返回最新M7研报路径与HTML源码
   - POST /api/m7/run                -> 触发执行M7研报生成流水线
   - GET  /api/routes                -> 读取钉钉多群路由与通讯录配置
   - POST /api/routes                -> 保存钉钉多群路由配置
"""
import os
import sys
import time
import glob
import json
import mimetypes
import threading
import subprocess
import webbrowser
from http import HTTPStatus
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from types import SimpleNamespace
from typing import Dict, Any, Optional, Tuple, List

# 确保项目根目录在 sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# 导入业务层模块与端口
from ports import get_port
from ports.dingtalk_port import load_routes_config, save_routes_config
from cli.commands.m3 import generate_cockpit_view_model
from cli.commands.m4 import get_customer_portrait
from cli.commands.m5 import SYLLABUS_DATA, QUIZ_BANK
from cli.ui import c, Colors

# 静态文件根目录配置
M8_DIR = os.path.join(BASE_DIR, "M8-前端展示")
DEFAULT_INDEX_HTML = os.path.join(M8_DIR, "综合概念视图.html")


class APIGatewayHandler(BaseHTTPRequestHandler):
    """统一 API 网关与静态文件服务请求处理器"""

    server_version = "AISalesGateway/1.0"

    def log_message(self, format, *args):
        """格式化控制台输出，统一标准时间戳与请求摘要"""
        now_str = time.strftime("%Y-%m-%d %H:%M:%S")
        sys.stderr.write(f"[{now_str}] {self.address_string()} {format % args}\n")

    # ---------------- 辅助方法 ----------------

    def send_cors_headers(self):
        """跨源资源共享 (CORS) 响应头"""
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With")

    def send_json(self, data: Any, status_code: int = 200):
        """输出标准 UTF-8 JSON 响应"""
        try:
            body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        except Exception as e:
            body = json.dumps({
                "code": 500,
                "status": "error",
                "message": f"JSON 序列化失败: {str(e)}"
            }, ensure_ascii=False).encode("utf-8")
            status_code = 500

        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self) -> Dict[str, Any]:
        """安全读取并解析请求体中的 JSON 数据"""
        content_len = int(self.headers.get("Content-Length", 0))
        if content_len <= 0:
            return {}
        raw = self.rfile.read(content_len).decode("utf-8", errors="replace")
        if not raw.strip():
            return {}
        return json.loads(raw)

    # ---------------- HTTP OPTIONS ----------------

    def do_OPTIONS(self):
        """预检请求响应"""
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_cors_headers()
        self.end_headers()

    # ---------------- HTTP GET 路由分发 ----------------

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        # 1. API 路由分发
        if path == "/api/cockpit":
            self.handle_get_cockpit()
        elif path == "/api/customers":
            self.handle_get_customers()
        elif path == "/api/customer/profile":
            self.handle_get_customer_profile(query)
        elif path == "/api/training/data":
            self.handle_get_training_data()
        elif path == "/api/knowledge/search":
            self.handle_get_knowledge_search(query)
        elif path in ("/api/report/latest", "/api/m7/latest"):
            self.handle_get_m7_latest(query)
        elif path == "/api/routes":
            self.handle_get_routes()
        elif path.startswith("/api/"):
            self.send_json({
                "code": 404,
                "status": "error",
                "message": f"未知的 API 接口: {path}"
            }, status_code=404)
        else:
            # 2. 静态文件托管
            self.handle_static_files(path)

    # ---------------- HTTP POST 路由分发 ----------------

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self.read_json_body()
        except Exception as e:
            self.send_json({
                "code": 400,
                "status": "error",
                "message": f"请求体非法 JSON: {str(e)}"
            }, status_code=400)
            return

        if path == "/api/action/ding":
            self.handle_post_action_ding(body)
        elif path in ("/api/report/run", "/api/report/generate", "/api/m7/run", "/api/m7/generate"):
            self.handle_post_m7_run(body)
        elif path == "/api/routes":
            self.handle_post_routes(body)
        else:
            self.send_json({
                "code": 404,
                "status": "error",
                "message": f"未知的 POST 接口: {path}"
            }, status_code=404)

    # ---------------- 接口业务具体实现 ----------------

    def handle_get_cockpit(self):
        """GET /api/cockpit — 领导驾驶舱指标聚合"""
        try:
            view_model = generate_cockpit_view_model()
            resp = dict(view_model)
            resp["code"] = 0
            resp["status"] = "success"
            resp["data"] = view_model
            self.send_json(resp)
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"获取驾驶舱指标失败: {str(e)}"
            }, status_code=500)

    def handle_get_customers(self):
        """GET /api/customers — CRM 客户列表附带画像基础信息"""
        try:
            crm = get_port("crm")
            raw_customers = crm.list_customers()
            customers = []
            for c_base in raw_customers:
                cid = c_base.get("customer_id")
                portrait = get_customer_portrait(cid)
                if portrait:
                    customers.append(portrait)
                else:
                    customers.append(c_base)

            self.send_json({
                "code": 0,
                "status": "success",
                "total": len(customers),
                "customers": customers,
                "data": customers
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"获取客户列表失败: {str(e)}"
            }, status_code=500)

    def handle_get_customer_profile(self, query: Dict[str, List[str]]):
        """GET /api/customer/profile?id=<cust_id> — 客户 360 度画像与 P3 信用建议"""
        cust_id = query.get("id", [None])[0] or query.get("customer_id", [None])[0]
        if not cust_id:
            self.send_json({
                "code": 400,
                "status": "error",
                "message": "缺少必需的查询参数 'id' (例如: ?id=CUST-1001)"
            }, status_code=400)
            return

        try:
            portrait = get_customer_portrait(cust_id)
            if not portrait:
                self.send_json({
                    "code": 404,
                    "status": "error",
                    "message": f"未找到客户编号为 '{cust_id}' 的画像档案"
                }, status_code=404)
                return

            self.send_json({
                "code": 0,
                "status": "success",
                "customer_id": cust_id,
                "profile": portrait,
                "data": portrait
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"获取客户画像失败: {str(e)}"
            }, status_code=500)

    def handle_get_training_data(self):
        """GET /api/training/data — M5 培训中心五册大纲、考核题库与达标审查"""
        audit_items = [
            {"task": "能准确解释三大下游需求占比口径", "standard": "多晶硅57% / 有机硅25% / 铝合金17%", "passed": True},
            {"task": "能完成供需单耗推导与换算", "standard": "多晶硅1.04-1.08t、DMC折百0.48-0.54t", "passed": True},
            {"task": "能判定国际贸易政策与CBAM范围", "standard": "准确识别电解铝碳关税范围，严禁绝对化零碳承诺", "passed": True},
            {"task": "能严格识别并遵守P3保密红线", "standard": "底线价格/成本公式绝不外发、不进AI上下文", "passed": True}
        ]

        self.send_json({
            "code": 0,
            "status": "success",
            "syllabus": SYLLABUS_DATA,
            "quiz_bank": QUIZ_BANK,
            "audit": {
                "student": "新人业务员",
                "audit_result": "合格",
                "items": audit_items
            }
        })

    def handle_get_knowledge_search(self, query: Dict[str, List[str]]):
        """GET /api/knowledge/search?q=<query> — M6 知识库可溯源检索"""
        q = query.get("q", [""])[0] or query.get("query", [""])[0]
        if not q.strip():
            self.send_json({
                "code": 0,
                "status": "success",
                "query": "",
                "total": 0,
                "results": []
            })
            return

        try:
            knowledge_port = get_port("knowledge")
            results = knowledge_port.query(q, top_k=4)
            self.send_json({
                "code": 0,
                "status": "success",
                "query": q,
                "total": len(results),
                "results": results
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"知识检索失败: {str(e)}"
            }, status_code=500)

    def handle_post_action_ding(self, body: Dict[str, Any]):
        """
        POST /api/action/ding — 真实分发钉钉协同卡片或待办
        请求载荷格式:
        {
          "action_type": "todo" | "event",
          "customer": "新疆协鑫新能源",
          "entity": "CON-20260901-01",
          "assignee": "王芏洋",
          "deadline": "今日 18:00 前",
          "comment": "请催收逾期款项"
        }
        """
        action_type = body.get("action_type", "todo")
        customer = body.get("customer", "重要客户")
        entity = body.get("entity", "待办事项")
        assignee = body.get("assignee", "王芏洋") or "王芏洋"
        deadline = body.get("deadline", "今日 18:00 前")
        comment = body.get("comment", "")

        ding = get_port("dingtalk")

        try:
            if action_type in ("event", "card", "alert"):
                title = f"【AI协同预警】[{customer}] {entity}"
                md_content = (
                    f"### ⚡ AI销售协同预警卡片\n\n"
                    f"- **🎯 关联客户**: {customer}\n"
                    f"- **📄 关联单据/事项**: {entity}\n"
                    f"- **👤 责任执行人**: {assignee}\n"
                    f"- **⏰ 处置时限**: {deadline}\n"
                    f"- **📝 任务说明**: {comment or '无补充备注'}\n"
                    f"- **💡 建议动作**: 请立即登录销售支持中台完成单据协同闭环。"
                )
                resps = ding.dispatch_routed_event(
                    event_type="RM-01",
                    title=title,
                    markdown=md_content,
                    owner=assignee
                )
            else:
                # 默认为一键待办督办任务 (todo)
                title = f"处理 [{customer}] {entity} 协同任务"
                full_comment = f"【客户】: {customer}\n【事项】: {entity}\n【备注】: {comment or '请尽快登录处理'}"
                resps = ding.dispatch_routed_todo(
                    event_type="RM-01",
                    title=title,
                    assignee=assignee,
                    due_time=deadline,
                    comment=full_comment,
                    priority=20
                )

            # 结构化返回各群聊分发结果
            res_list = []
            for r in (resps if isinstance(resps, list) else [resps]):
                res_list.append({
                    "success": getattr(r, "success", False),
                    "mode": getattr(r, "mode", "unknown"),
                    "data": getattr(r, "data", {}),
                    "error": getattr(r, "error", None),
                    "latency_ms": round(getattr(r, "latency_ms", 0), 2)
                })

            all_success = any(item["success"] for item in res_list)
            self.send_json({
                "code": 0 if all_success else 1,
                "status": "success" if all_success else "partial_or_failed",
                "message": "钉钉协同流已触发" if all_success else "钉钉协同流分发存在异常",
                "action_type": action_type,
                "customer": customer,
                "entity": entity,
                "assignee": assignee,
                "cc_targets": ["王芏洋"],
                "dispatch_results": res_list
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"分发钉钉动作异常: {str(e)}"
            }, status_code=500)

    def handle_get_m7_latest(self, query: Optional[Dict[str, List[str]]] = None):
        """GET /api/m7/latest — 寻找最新的 M7 研报文件并返回 HTML 内容供 iframe 嵌入"""
        reports_dir = os.path.join(BASE_DIR, "M7-扩展能力", "Q3-每日AI研报", "reports")
        m7_dir = os.path.join(BASE_DIR, "M7-扩展能力")
        outputs_dir = os.path.join(BASE_DIR, "outputs")

        candidate_files = []

        # 1. 优先探测 Q3-每日AI研报/reports/daily_report_latest.html
        daily_latest = os.path.join(reports_dir, "daily_report_latest.html")
        if os.path.exists(daily_latest):
            candidate_files.append(daily_latest)

        # 2. 收集 outputs/, reports/ 与 M7-扩展能力/ 下所有 HTML 报告
        if os.path.exists(outputs_dir):
            for f in glob.glob(os.path.join(outputs_dir, "*研报*.html")) + glob.glob(os.path.join(outputs_dir, "*.html")):
                candidate_files.append(f)
        if os.path.exists(reports_dir):
            for f in glob.glob(os.path.join(reports_dir, "*.html")):
                candidate_files.append(f)
        if os.path.exists(m7_dir):
            for f in glob.glob(os.path.join(m7_dir, "*.html")):
                candidate_files.append(f)

        if not candidate_files:
            self.send_json({
                "code": 404,
                "status": "error",
                "message": "未检索到任何 M7 研报 HTML 历史文件"
            }, status_code=404)
            return

        # 按最后修改时间降序排序
        sorted_files = sorted(
            list(set(os.path.normpath(p) for p in candidate_files)),
            key=lambda p: os.path.getmtime(p),
            reverse=True
        )
        latest_path = sorted_files[0]
        mtime = os.path.getmtime(latest_path)
        mtime_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(mtime))

        try:
            with open(latest_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()

            rel_path = os.path.relpath(latest_path, BASE_DIR).replace("\\", "/")

            # 检测是否为浏览器或 iframe 请求 (Accept 包含 text/html)，或者显式要求 raw/html
            accept_hdr = self.headers.get("Accept", "")
            is_browser_or_iframe = "text/html" in accept_hdr
            is_explicit_html = query and (query.get("format") == ["html"] or query.get("raw") == ["1"])
            is_explicit_json = query and query.get("format") == ["json"]

            if (is_browser_or_iframe or is_explicit_html) and not is_explicit_json:
                # 供 <iframe src="/api/m7/latest"> 或浏览器直开无缝渲染 HTML
                body_bytes = content.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body_bytes)))
                self.send_cors_headers()
                self.end_headers()
                self.wfile.write(body_bytes)
                return

            # 默认或 API 客户端返回 JSON 格式 (例如 test_web_server)
            self.send_json({
                "code": 0,
                "status": "success",
                "file_path": rel_path,
                "file_name": os.path.basename(latest_path),
                "updated_at": mtime_str,
                "html_content": content
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"读取 M7 研报内容失败: {str(e)}"
            }, status_code=500)

    def handle_post_m7_run(self, body: Dict[str, Any]):
        """POST /api/m7/run — 触发 M7 研报流水线生成"""
        date_param = body.get("date")
        no_push = body.get("no_push", False)
        force_param = body.get("force", True)

        try:
            from cli.commands.m7 import handle_m7_command
            cmd_args = SimpleNamespace(
                m7_action="run",
                date=date_param,
                no_push=no_push,
                force=force_param
            )
            handle_m7_command(cmd_args)

            self.send_json({
                "code": 0,
                "status": "success",
                "message": "每日研报生成流水线执行完毕",
                "target_date": date_param,
                "pushed_dingtalk": not no_push
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"运行每日研报流水线异常: {str(e)}"
            }, status_code=500)

    def handle_get_routes(self):
        """GET /api/routes — 获取钉钉多群与事件路由矩阵配置"""
        try:
            cfg = load_routes_config()
            self.send_json({
                "code": 0,
                "status": "success",
                "routes_config": cfg,
                "data": cfg
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"读取路由矩阵配置失败: {str(e)}"
            }, status_code=500)

    def handle_post_routes(self, body: Dict[str, Any]):
        """POST /api/routes — 保存并更新钉钉多群路由配置"""
        try:
            # 支持传入 { routes_config: ... } 或直接传入配置体
            cfg = body.get("routes_config", body)
            save_routes_config(cfg)
            self.send_json({
                "code": 0,
                "status": "success",
                "message": "钉钉多群与路由矩阵配置已成功持久化保存"
            })
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"保存路由矩阵配置失败: {str(e)}"
            }, status_code=500)

    # ---------------- 静态资源托管 ----------------

    def handle_static_files(self, req_path: str):
        """静态文件分发处理"""
        # 统一 URL 解码并去除起始斜杠
        clean_path = unquote(req_path).lstrip("/")

        # 根路径与驾驶舱默认映射
        if clean_path in ("", "index.html", "cockpit", "dashboard", "dashboard.html"):
            root_dash = os.path.join(BASE_DIR, "dashboard.html")
            if os.path.exists(root_dash):
                target_file = root_dash
            else:
                target_file = DEFAULT_INDEX_HTML
        else:
            # 优先从 M8-前端展示 目录下查找
            cand1 = os.path.abspath(os.path.join(M8_DIR, clean_path))
            # 其次从项目根目录下查找
            cand2 = os.path.abspath(os.path.join(BASE_DIR, clean_path))

            if os.path.exists(cand1) and os.path.isfile(cand1):
                target_file = cand1
            elif os.path.exists(cand2) and os.path.isfile(cand2):
                target_file = cand2
            else:
                self.send_json({
                    "code": 404,
                    "status": "error",
                    "message": f"静态资源不存在: {req_path}"
                }, status_code=404)
                return

        # 目录越界安全防御检查
        try:
            target_norm = os.path.normpath(target_file)
            base_norm = os.path.normpath(BASE_DIR)
            if not target_norm.startswith(base_norm):
                self.send_json({
                    "code": 403,
                    "status": "error",
                    "message": "Access Denied: 试图越界访问非法路径"
                }, status_code=403)
                return
        except Exception:
            self.send_json({"code": 403, "status": "error", "message": "非法路径校验异常"}, status_code=403)
            return

        # 推断 Content-Type
        content_type, _ = mimetypes.guess_type(target_file)
        if not content_type:
            if target_file.endswith(".html"):
                content_type = "text/html; charset=utf-8"
            elif target_file.endswith(".css"):
                content_type = "text/css; charset=utf-8"
            elif target_file.endswith(".js"):
                content_type = "application/javascript; charset=utf-8"
            elif target_file.endswith(".json"):
                content_type = "application/json; charset=utf-8"
            else:
                content_type = "application/octet-stream"
        elif content_type.startswith("text/") or content_type == "application/javascript":
            content_type += "; charset=utf-8"

        try:
            with open(target_file, "rb") as f:
                content = f.read()

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_cors_headers()
            self.end_headers()
            self.wfile.write(content)
        except Exception as e:
            self.send_json({
                "code": 500,
                "status": "error",
                "message": f"读取静态文件失败: {str(e)}"
            }, status_code=500)


class APIGatewayServer(ThreadingHTTPServer):
    """自定义网关服务，确保多平台下端口被占用时精准抛出异常以实现顺延绑定"""
    allow_reuse_address = False

    def server_bind(self):
        if sys.platform == "win32":
            import socket
            try:
                # Windows 平台下设置排他地址占用，防止端口被重用导致顺延失效
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            except Exception:
                pass
        super().server_bind()


def create_server(host: str = "127.0.0.1", start_port: int = 8866, max_attempts: int = 20) -> Tuple[APIGatewayServer, int]:
    """
    自动检测端口占用并顺延绑定的 APIGatewayServer 实例工厂
    """
    current_port = start_port
    for _ in range(max_attempts):
        try:
            server = APIGatewayServer((host, current_port), APIGatewayHandler)
            return server, current_port
        except OSError:
            # 端口被占用，自动递增尝试下一个端口
            current_port += 1

    raise RuntimeError(f"未能绑定可用端口: {start_port} ~ {start_port + max_attempts - 1} 均被占用！")


def check_stream_service_running() -> Optional[int]:
    """检查 dingtalk_stream_service.py 是否已经在系统中运行，返回其 PID，若未运行则返回 None"""
    if sys.platform == "win32":
        try:
            cmd = 'Get-CimInstance Win32_Process -Filter "CommandLine LIKE \'%dingtalk_stream_service.py%\'" | Select-Object -ExpandProperty ProcessId'
            res = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=4)
            current_pid = str(os.getpid())
            for line in res.stdout.strip().splitlines():
                p = line.strip()
                if p and p.isdigit() and p != current_pid:
                    return int(p)
        except Exception:
            pass
    else:
        try:
            res = subprocess.run(["pgrep", "-f", "dingtalk_stream_service.py"], capture_output=True, text=True, timeout=3)
            current_pid = str(os.getpid())
            for line in res.stdout.strip().splitlines():
                p = line.strip()
                if p and p.isdigit() and p != current_pid:
                    return int(p)
        except Exception:
            pass
    return None


def launch_stream_service() -> Optional[subprocess.Popen]:
    """启动 dingtalk_stream_service.py 后台守护进程"""
    existing_pid = check_stream_service_running()
    if existing_pid:
        return None
    script_path = os.path.join(BASE_DIR, "ports", "dingtalk_stream_service.py")
    if not os.path.exists(script_path):
        return None
    try:
        proc = subprocess.Popen(
            [sys.executable, script_path],
            cwd=BASE_DIR,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
        return proc
    except Exception as e:
        print(f"联动启动钉钉Stream服务异常: {e}")
        return None


def start_gui_server(host: str = "127.0.0.1", port: int = 8866, open_browser: bool = True, blocking: bool = True, start_stream_bot: bool = True):
    """
    启动本地 Web 驾驶舱与统一 API 网关服务
    - 联动启动/守护钉钉企业机器人双向通信长连接服务 (Stream 模式)
    - 运行在 ThreadingHTTPServer 上，支持并发
    - 自动打开浏览器直达驾驶舱大屏
    - 响应 Ctrl+C 优雅退出并同步清理后台进程
    """
    stream_proc = None
    stream_status_text = "未启动 (--no-stream)"
    if start_stream_bot:
        existing_pid = check_stream_service_running()
        if existing_pid:
            stream_status_text = f"● Running (外部后台已运行 PID: {existing_pid})"
        else:
            stream_proc = launch_stream_service()
            if stream_proc:
                stream_status_text = f"● Running (随 GUI 协同启动 PID: {stream_proc.pid})"
            else:
                stream_status_text = "启动异常或未就绪"

    server, actual_port = create_server(host=host, start_port=port)
    server.stream_proc = stream_proc
    base_url = f"http://127.0.0.1:{actual_port}"

    print("\n" + "=" * 70)
    print(c("  🚀 合盛硅业 · AI 销售支持中台 · 本地 Web 驾驶舱 & 统一 API 网关", Colors.BOLD + Colors.CYAN))
    print("=" * 70)
    print(f"  ● 驾驶舱访问地址:   {c(base_url, Colors.BOLD + Colors.GREEN)}")
    print(f"  ● 统一 API 网关:    {c(f'{base_url}/api/cockpit', Colors.CYAN)}")
    print(f"  ● 钉钉 Stream 机器人: {c(stream_status_text, Colors.GREEN if 'Running' in stream_status_text else Colors.YELLOW)}")
    print(f"  ● 研报内嵌端点:     {c(f'{base_url}/api/m7/latest', Colors.CYAN)}")
    print(f"  ● 核心运行环境:     Python {sys.version.split()[0]} 原生轻量服务 (0 外部第三方库)")
    print(f"  ● 状态:             {c('● Running (服务运行中)', Colors.GREEN)}")
    print("=" * 70)
    print(c("  💡 提示: 默认浏览器将自动弹出，按 Ctrl + C 可终止服务。\n", Colors.DIM))

    if open_browser:
        # 稍作延时后调用默认浏览器打开
        def _open():
            time.sleep(0.5)
            try:
                webbrowser.open(base_url)
            except Exception:
                pass
        threading.Thread(target=_open, daemon=True).start()

    if blocking:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\n" + c("正在优雅关闭 AI 销售支持中台 Web 服务...", Colors.YELLOW))
        finally:
            if stream_proc and stream_proc.poll() is None:
                print(c("正在同步关闭钉钉企业机器人长连接服务...", Colors.YELLOW))
                try:
                    stream_proc.terminate()
                    stream_proc.wait(timeout=3)
                except Exception:
                    stream_proc.kill()
                print(c("钉钉长连接服务已安全退出。", Colors.GREEN))
            server.shutdown()
            server.server_close()
            print(c("中台 Web 服务已安全退出。", Colors.GREEN))
    else:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, actual_port


if __name__ == "__main__":
    start_gui_server()

