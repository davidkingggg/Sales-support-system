# -*- coding: utf-8 -*-
"""
cli/commands/ports.py — 端口检测与接入管理子命令
供千问办公或管理员诊断、切换系统 7 大外部连接端口状态。
"""
import sys
from ports import list_all_ports, check_all_ports, get_port, set_port_mode
from cli.ui import print_header, print_table, print_json, print_success, print_error, print_info, c, Colors

def handle_ports_command(args):
    action = getattr(args, "port_action", "list")

    if action == "list":
        ports = list_all_ports()
        if getattr(args, "json", False):
            print_json(ports)
            return

        print_header("外部集成端口列表", "销售支持系统对外接入槽位状态")
        headers = ["端口标识", "系统名称", "方案状态", "当前模式", "目标端点 / 协议"]
        rows = []
        for p in ports:
            status_color = Colors.GREEN if p["status"] == "已接通" else (Colors.CYAN if p["status"] == "已就绪" else Colors.YELLOW)
            mode_color = Colors.BLUE if p["mode"] == "mock" else Colors.GREEN
            rows.append([
                c(p["key"], Colors.BOLD),
                p["name"],
                c(p["status"], status_color),
                c(p["mode"].upper(), mode_color),
                p["endpoint"]
            ])
        print_table(headers, rows)
        print_info("提示: 千问办公可使用 'switch' 命令或在 'ports/ports_config.yaml' 中修改 mode 为 live。")

    elif action == "test":
        target = getattr(args, "name", None)
        is_json = getattr(args, "json", False)

        if target:
            port = get_port(target)
            res = port.health_check().to_dict()
            if is_json:
                print_json({target: res})
            else:
                print_header(f"端口健康检查: {target}", f"目标: {port.name}")
                if res["success"]:
                    print_success(f"健康检查通过 (耗时: {res['latency_ms']}ms, 模式: {res['mode']})")
                    print_info(f"详细信息: {res['data']}")
                else:
                    print_error(f"健康检查未通过: {res['error']}")
        else:
            # 全部测试
            all_res = check_all_ports()
            if is_json:
                print_json(all_res)
                return

            print_header("全端口健康体检报告", "7大核心外部通道连通性与Mock状态探测")
            headers = ["端口标识", "连通状态", "模式", "响应时延", "诊断详情"]
            rows = []
            for k, v in all_res.items():
                status_str = c("正常 (OK)", Colors.GREEN) if v["success"] else c("异常 (FAIL)", Colors.RED)
                mode_str = c(v.get("mode", "").upper(), Colors.BLUE if v.get("mode") == "mock" else Colors.GREEN)
                latency = f"{v.get('latency_ms', 0):.1f} ms"
                detail = ""
                if v["success"]:
                    data = v.get("data") or {}
                    detail = data.get("records_loaded") or data.get("info") or data.get("status") or "连通正常"
                else:
                    detail = v.get("error") or "未知错误"
                rows.append([c(k, Colors.BOLD), status_str, mode_str, latency, detail])

            print_table(headers, rows)

    elif action == "switch":
        name = getattr(args, "name", None)
        mode = getattr(args, "mode", None)
        if not name or not mode:
            print_error("缺少参数: 请提供 --name 和 --mode (mock|live)")
            sys.exit(1)
        ok = set_port_mode(name, mode)
        if ok:
            print_success(f"成功将端口 [{name}] 运行模式切换为: {mode.upper()}")
        else:
            print_error(f"切换失败，未找到指定端口: {name}")
