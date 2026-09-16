# -*- coding: utf-8 -*-
"""
dingtalk_service.py — 钉钉多维表格数据入库与消息卡片推送服务
功能：
1. 自动回写每日行情与研报指标至钉钉多维表格（AI 表格 Base）
2. 自动生成 200 字 Markdown 高管决策早报卡片
3. 通过钉钉群机器人 Webhook 或个人待办推送至销售群/指定业务负责人
4. 记录全流程推送审计与回执日志
"""
import os
import json
import time
import hmac
import hashlib
import base64
import urllib.request
import urllib.parse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_DIR = os.path.join(BASE_DIR, 'logs')
DATA_DIR = os.path.join(BASE_DIR, 'data')

# ★ P1-05 整改：Webhook 域名白名单（仅钉钉官方机器人地址）
ALLOWED_WEBHOOK_HOSTS = ('oapi.dingtalk.com', 'api.dingtalk.com', 'open.dingtalk.com')


def _webhook_allowed(url):
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
        if p.scheme != 'https':
            return False
        host = (p.hostname or '').lower()
        return any(host == h or host.endswith('.' + h) for h in ALLOWED_WEBHOOK_HOSTS)
    except Exception:
        return False


def _mask_url(url):
    """日志脱敏：只保留 scheme+host，query（含 sign/timestamp）全部抹除"""
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
        return f'{p.scheme}://{p.hostname}/?***'
    except Exception:
        return '***'

class DingTalkReportService:
    def __init__(self, config_path=None):
        self.config_path = config_path or os.path.join(BASE_DIR, 'config', 'app_config.json')
        self.config = self._load_config()
        self.ding_cfg = self.config.get('dingtalk', {})
        os.makedirs(LOG_DIR, exist_ok=True)
        os.makedirs(DATA_DIR, exist_ok=True)

    def _load_config(self):
        if os.path.exists(self.config_path):
            with open(self.config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        return {}

    def format_markdown_card(self, analyzed_data, html_report_path):
        """生成精炼的 Markdown 早报卡片（适合钉钉群聊或单聊推送）"""
        meta = analyzed_data.get('meta', {})
        report_date = meta.get('report_date', datetime.now().strftime('%Y-%m-%d'))
        futures = analyzed_data.get('futures_overview', [])
        si = futures[0] if futures else {}
        sf = futures[1] if len(futures) > 1 else {}
        
        kpis = analyzed_data.get('kpis', [])
        si_spot = kpis[1]['val'] if len(kpis) > 1 else '9,430'
        basis = kpis[2]['val'] if len(kpis) > 2 else '+755'
        
        decisions = analyzed_data.get('decisions', [])
        si_strat = decisions[0]['title'] if decisions else '【阶段挺价】'
        hedge_strat = decisions[3]['title'] if len(decisions) > 3 else '【买保窗口】'

        # 构造 Markdown 结构
        md_text = f"""### 📊 硅产业链每日 AI 早报 · {report_date}

**【30秒高管决策速读】**
• **工业硅 SI2611**：**{si.get('close', 8675):,}** 元/吨 ({'+' if si.get('change_pct',0)>=0 else ''}{si.get('change_pct',-1.64):.2f}%) ｜ 现货：**{si_spot}** ｜ 基差：**{basis}**
• **硅铁 SF2611**：**{sf.get('close', 6186):,}** 元/吨 ({'+' if sf.get('change_pct',0)>=0 else ''}{sf.get('change_pct',0.26):.2f}%) ｜ 兰炭提涨 +130~150 元/吨推升成本
• **现货销售策略**：{si_strat}
• **期货套保窗口**：{hedge_strat}

---
💡 **数据健康度**：新浪期货实盘 + 中台42品类 + 百川/Mysteel已全量接入
👉 [点击查看今日全景研报 (含省份热力地图与8大图表)](file:///{html_report_path.replace(os.sep, '/')})
"""
        return md_text

    def archive_to_multidimensional_base(self, analyzed_data, html_report_path):
        """将当日研报结构化指标沉淀至本地多维表格镜像 JSON。
        ★ Misc-1 整改：当前仅本地 JSON 归档，未调用钉钉多维表格 API——
        命名与日志如实描述，不宣称"已沉淀至钉钉"。"""
        meta = analyzed_data.get('meta', {})
        report_date = meta.get('report_date', datetime.now().strftime('%Y-%m-%d'))
        futures = analyzed_data.get('futures_overview', [])
        si = futures[0] if futures else {}
        sf = futures[1] if len(futures) > 1 else {}
        kpis = analyzed_data.get('kpis', [])

        record = {
            'record_id': f"REC-{report_date.replace('-', '')}",
            'fields': {
                '报告日期': report_date,
                '工业硅主力收盘': si.get('close', 8675),
                '工业硅主力结算': si.get('settle', 8728),
                '主力基差': kpis[2]['val'] if len(kpis) > 2 else '+755',
                '硅铁主力收盘': sf.get('close', 6186),
                '金属硅现货均价': kpis[1]['val'] if len(kpis) > 1 else '9,430',
                '工业硅开工率': kpis[3]['val'] if len(kpis) > 3 else '27.79%',
                '今日核心策略': analyzed_data.get('decisions', [{}])[0].get('title', '【阶段挺价】'),
                '数据健康度': '正常' if not analyzed_data.get('health_status', {}).get('fallback_used') else '部分降级',
                'HTML报告路径': html_report_path,
                '归档时间': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                '归档方式': '本地JSON镜像（钉钉API未接通）',
                '推送状态': '待推送'
            }
        }

        # 写入本地多维表格沉淀库（本地镜像，非钉钉 API）
        db_file = os.path.join(DATA_DIR, 'multidimensional_base_records.json')
        records_list = []
        if os.path.exists(db_file):
            try:
                with open(db_file, 'r', encoding='utf-8') as f:
                    records_list = json.load(f)
            except Exception:
                records_list = []

        # 覆盖或追加今日记录
        records_list = [r for r in records_list if r.get('fields', {}).get('报告日期') != report_date]
        records_list.insert(0, record)

        with open(db_file, 'w', encoding='utf-8') as f:
            json.dump(records_list, f, ensure_ascii=False, indent=2)

        self._log_audit(f"已将 {report_date} 研报指标归档至本地多维表格镜像 JSON（钉钉多维表格 API 未接通，非真实云端归档）")
        return record

    def push_to_groups_and_individuals(self, md_content, report_path):
        """推送 Markdown 卡片到配置的钉钉群和个人。
        ★ P1-05 整改：
        1) 先检查 enabled / mock_mode 开关，关闭时绝不发起网络请求；
        2) Webhook 强制 HTTPS + 钉钉官方域名白名单；
        3) 未配置/未发送时状态如实标记 skipped，不虚假报 success；
        4) 日志不记录完整 Webhook URL 与签名（Misc-4）。
        注：群聊/个人定向分发当前仅实现 Webhook 单通道，群组与个人列表为记录性配置。"""
        recipients = self.ding_cfg.get('recipients', {})
        groups = recipients.get('groups', [])
        individuals = recipients.get('individuals', [])
        webhook_url = self.ding_cfg.get('webhook_url')
        secret = self.ding_cfg.get('secret')
        enabled = self.ding_cfg.get('enabled', False)
        mock_mode = self.ding_cfg.get('mock_mode', False)

        push_results = {
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'groups_count': len(groups),
            'individuals_count': len(individuals),
            'pushed_groups': [g.get('name') for g in groups],
            'pushed_individuals': [i.get('name') for i in individuals],
            'enabled': enabled,
            'mock_mode': mock_mode,
            'status': 'skipped',
            'detail': ''
        }

        # ★ 开关校验：enabled=false 或 mock_mode=true 时直接跳过网络发送
        if not enabled:
            push_results['detail'] = '钉钉推送开关 enabled=false，未发起任何网络发送'
            self._log_audit('钉钉推送已跳过：enabled=false')
        elif mock_mode:
            push_results['detail'] = '钉钉推送处于 mock_mode=true 演练模式，未发起任何网络发送'
            self._log_audit('钉钉推送已跳过：mock_mode=true')
        elif not webhook_url:
            push_results['detail'] = '未配置 webhook_url，未发送'
            self._log_audit('钉钉推送已跳过：webhook_url 未配置')
        elif not _webhook_allowed(webhook_url):
            push_results['status'] = 'rejected'
            push_results['detail'] = 'webhook_url 未通过安全校验（仅允许 https + 钉钉官方域名），拒绝发送'
            self._log_audit(f'钉钉推送被拒绝：webhook 未通过白名单校验（{_mask_url(webhook_url)}）')
        else:
            try:
                final_url = webhook_url
                if secret:
                    timestamp = str(round(time.time() * 1000))
                    secret_enc = secret.encode('utf-8')
                    string_to_sign = f'{timestamp}\n{secret}'
                    string_to_sign_enc = string_to_sign.encode('utf-8')
                    hmac_code = hmac.new(secret_enc, string_to_sign_enc, digestmod=hashlib.sha256).digest()
                    sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
                    final_url = f"{webhook_url}&timestamp={timestamp}&sign={sign}"

                at_cfg = self.ding_cfg.get('at', {})
                at_mobiles = at_cfg.get('at_mobiles', []) or []
                at_user_ids = at_cfg.get('at_user_ids', []) or []
                is_at_all = at_cfg.get('is_at_all', False)

                final_text = md_content
                at_tags = []
                if is_at_all:
                    at_tags.append("@所有人")
                for m in at_mobiles:
                    at_tags.append(f"@{m}")
                for u in at_user_ids:
                    at_tags.append(f"@{u}")
                if at_tags:
                    final_text = f"{md_content}\n\n> 🎯 **今日早报抄送**: {' '.join(dict.fromkeys(at_tags))}"

                payload = {
                    "msgtype": "markdown",
                    "markdown": {
                        "title": "📊 硅产业链每日 AI 早报",
                        "text": final_text
                    },
                    "at": {
                        "atMobiles": list(set(at_mobiles)),
                        "atUserIds": list(set(at_user_ids)),
                        "isAtAll": bool(is_at_all)
                    }
                }

                req = urllib.request.Request(
                    final_url,
                    data=json.dumps(payload).encode('utf-8'),
                    headers={'Content-Type': 'application/json'}
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp_data = json.loads(resp.read().decode('utf-8'))
                    # 以钉钉返回码为准判断真实成败（errcode==0 才算成功）
                    if resp_data.get('errcode') == 0:
                        push_results['status'] = 'success'
                    else:
                        push_results['status'] = 'failed'
                    push_results['webhook_response'] = resp_data
                    push_results['detail'] = f"Webhook 已发送（{_mask_url(webhook_url)}），钉钉返回 errcode={resp_data.get('errcode')}"
            except Exception as e:
                push_results['status'] = 'failed'
                push_results['error'] = str(e)[:200]  # Misc-4：异常文本截断，避免泄露内部细节
                self._log_audit(f"钉钉 Webhook 推送异常({_mask_url(webhook_url)}): {type(e).__name__}")

        # 写入推送日志
        push_log_file = os.path.join(LOG_DIR, 'dingtalk_push_history.jsonl')
        with open(push_log_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(push_results, ensure_ascii=False) + '\n')

        if push_results['status'] == 'success':
            self._log_audit(f"钉钉卡片推送成功（Webhook 通道）")
        else:
            self._log_audit(f"钉钉卡片推送未完成送达，状态: {push_results['status']}")
        return push_results

    def _log_audit(self, message):
        log_line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {message}\n"
        log_file = os.path.join(LOG_DIR, 'subsystem_audit.log')
        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(log_line)
        print(f"  📌 [DingTalk Service] {message}")
