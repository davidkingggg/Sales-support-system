# -*- coding: utf-8 -*-
"""
run_report.py — M7 每日 AI 研报自动化执行调度主程序（旧版·已隔离）
[已废弃/隔离] 本文件属于旧版流水线（legacy），正式入口为项目根 main.py。
旧版与新版的采集源、默认值、模板与校验规则不一致（审查 P2-02），
仅作历史参考保留，请勿用于生产调度。
功能：
1. 调度 collector.py 抓取多源最新行情与资讯（含超时重试与降级兜底）
2. 调度 engine.py 计算指标、三态标注与产销套保策略
3. 调度 renderer.py 渲染精美 V5 模板 HTML 研报
4. 归档历史报告并更新 latest_report.html
5. 运行自动化自检，确保输出稳定无报错
"""
import os
import sys
import json
import re
from datetime import datetime

# 保证 UTF-8 输出
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # legacy/ → 项目根
sys.path.insert(0, BASE_DIR)

from collector import MarketDataCollector
from engine import ReportAnalysisEngine
from renderer import ReportHtmlRenderer

def validate_html(html_content):
    """自动校验生成的 HTML 报告完整性"""
    checks = {
        'has_title': bool(re.search(r'<title>.*?</title>', html_content)),
        'has_kpis': 'class="kpis"' in html_content,
        'has_echarts_script': 'echarts.min.js' in html_content,
        'has_c1_chart': 'id="c1"' in html_content,
        'has_c3_chart': 'id="c3"' in html_content,
        'has_maps': 'mapSi' in html_content and 'mapOp' in html_content and 'mapSf' in html_content,
        'has_decisions': 'class="strat' in html_content
    }
    all_passed = all(checks.values())
    return all_passed, checks

def run_pipeline(target_date=None):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 开始执行 M7 每日 AI 研报自动化生成流水线...")

    # 1. 采集数据
    print("▶ 步骤 1/4: 采集与融合多源行情数据...")
    collector = MarketDataCollector()
    raw_data = collector.collect_all()
    if target_date:
        raw_data['meta']['report_date'] = target_date
    print(f"  ✓ 采集完成，健康状态: {raw_data.get('health_status', {})}")

    # 2. 分析与计算
    print("▶ 步骤 2/4: 执行技术指标计算与规则决策推导...")
    engine = ReportAnalysisEngine(raw_data)
    analyzed_data = engine.compute_all()
    print("  ✓ 指标运算完成，已注入确定性三态与产销套保建议")

    # 3. 模板渲染
    print("▶ 步骤 3/4: 渲染 V5 标准 HTML 研报模板...")
    renderer = ReportHtmlRenderer()
    html_output = renderer.render(analyzed_data)
    print(f"  ✓ 渲染完成，HTML 长度: {len(html_output):,} 字符")

    # 4. 校验与归档
    print("▶ 步骤 4/4: 自动自检校验并归档报告...")
    valid, check_details = validate_html(html_output)
    if not valid:
        print(f"  ⚠ 校验警告，部分检查未通过: {check_details}")
    else:
        print("  ✓ 自动校验通过，DOM 结构与 ECharts 图表节点完备")

    report_date = analyzed_data['meta'].get('report_date', datetime.now().strftime('%Y-%m-%d'))
    date_clean = report_date.replace('-', '')
    
    reports_dir = os.path.join(BASE_DIR, 'reports')
    os.makedirs(reports_dir, exist_ok=True)

    archived_file = os.path.join(reports_dir, f'每日AI研报_{date_clean}.html')
    latest_file = os.path.join(reports_dir, 'daily_report_latest.html')
    parent_latest = os.path.join(os.path.dirname(BASE_DIR), f'工业硅日度监测_{date_clean}.html')

    with open(archived_file, 'w', encoding='utf-8') as f:
        f.write(html_output)

    with open(latest_file, 'w', encoding='utf-8') as f:
        f.write(html_output)

    with open(parent_latest, 'w', encoding='utf-8') as f:
        f.write(html_output)

    print(f"\n==========================================")
    print(f"🎉 每日 AI 研报生成成功！")
    print(f"📄 归档路径: {archived_file}")
    print(f"🔗 最新镜像: {latest_file}")
    print(f"==========================================\n")
    return archived_file

if __name__ == '__main__':
    run_pipeline()
