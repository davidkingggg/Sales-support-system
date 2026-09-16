# -*- coding: utf-8 -*-
"""
generate_excel_outline.py — 生成 M7 智能研报子系统全景流程脑图与研报大纲 Excel 表格
"""
import os
import sys
import openpyxl

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_EXCEL = os.path.join(BASE_DIR, 'M7智能研报子系统_全景流程与研报大纲.xlsx')

wb = openpyxl.Workbook()

# 定义全局样式
font_title = Font(name="微软雅黑", size=14, bold=True, color="FFFFFF")
font_header = Font(name="微软雅黑", size=11, bold=True, color="FFFFFF")
font_sub_header = Font(name="微软雅黑", size=10, bold=True, color="1F4E79")
font_data = Font(name="微软雅黑", size=10, color="1A2332")
font_bold_data = Font(name="微软雅黑", size=10, bold=True, color="1A2332")
font_success = Font(name="微软雅黑", size=10, bold=True, color="276A3C")
font_note = Font(name="微软雅黑", size=9, italic=True, color="64748B")

fill_header = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
fill_sub_header = PatternFill(start_color="D9E1F2", end_color="D9E1F2", fill_type="solid")
fill_zebra = PatternFill(start_color="F9FAFC", end_color="F9FAFC", fill_type="solid")
fill_success = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
fill_alert = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

thin_border_side = Side(style='thin', color='D9D9D9')
border_cell = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)
border_top_thick = Border(top=Side(style='medium', color='1F4E79'), bottom=thin_border_side, left=thin_border_side, right=thin_border_side)

align_center = Alignment(horizontal='center', vertical='center', wrap_text=True)
align_left = Alignment(horizontal='left', vertical='center', wrap_text=True)
align_right = Alignment(horizontal='right', vertical='center', wrap_text=True)

def style_range(ws, min_col, min_row, max_col, max_row, font=None, fill=None, border=None, alignment=None):
    for row in ws.iter_rows(min_row=min_row, min_col=min_col, max_row=max_row, max_col=max_col):
        for cell in row:
            if font: cell.font = font
            if fill: cell.fill = fill
            if border: cell.border = border
            if alignment: cell.alignment = alignment

# ==========================================
# Sheet 1: 【流程架构与分层大纲】
# ==========================================
ws1 = wb.active
ws1.title = "全景流程架构大纲"
ws1.views.sheetView[0].showGridLines = True

ws1.append(["M7 智能研报子系统 · 全景流程分层大纲 (V2.3 工业级落地版)"])
ws1.merge_cells("A1:G1")
ws1["A1"].font = font_title
ws1["A1"].fill = PatternFill(start_color="17306B", end_color="17306B", fill_type="solid")
ws1["A1"].alignment = align_center
ws1.row_dimensions[1].height = 36

headers1 = ["一级层级 (Layer)", "二级模块 (Module)", "三级功能点 / 具体数据流", "负责核心代码 / 配置文件", "核心技术规范与业务铁律", "数据时效与频率要求", "实施状态"]
ws1.append(headers1)
ws1.row_dimensions[2].height = 28
style_range(ws1, 1, 2, 7, 2, font=font_header, fill=fill_header, border=border_cell, alignment=align_center)

data1 = [
    # 第一层
    ["一、授权信源池", "1.1 百川盈孚", "金属硅现货(441/421/553/3303)、有机硅DMC及30+中间体、上游碳素(石墨电极/石油焦/针状焦)", "config/credentials.json\ncore/collector.py", "【取池内不取外】严禁爬取池外杂乱源；使用授权账号对接", "现货日频/周度调价", "已落地 [x]"],
    ["一、授权信源池", "1.2 我的钢铁网", "硅铁六大产区现货(75#/72#)、工业硅全国开工率(周频)、硅铁利用率与产量(月频)、兰炭神木小料与电石采购价", "config/credentials.json\ncore/collector.py", "覆盖供应端806台矿热炉与煤焦关键指标", "开工率周频/煤焦调价", "已落地 [x]"],
    ["一、授权信源池", "1.3 上海有色网", "1#电解铜现货与升贴水、ADC12铝合金全区域报价、锂电铜箔加工费(会员)", "config/credentials.json", "下游铜铝共振行情核心交叉验证源", "日频/会员更新", "已落地 [x]"],
    ["一、授权信源池", "1.4 铁合金在线", "铁合金深度现货走势、主要钢厂9月钢招首轮询盘与定价追踪", "config/credentials.json", "跟踪华东沙钢/河钢定价博弈", "钢招窗口期", "已落地 [x]"],
    ["一、授权信源池", "1.5 奇货可查", "广期所工业硅与郑商所硅铁日度成交龙虎榜、买卖方机构持仓Top 5、多空主力席位资金流向", "core/qhkch_collector.py\nconfig/credentials.json", "自动爬取并提取买方多头第一机构、卖方空头第一机构、净持仓动向", "日频/交易所结算后", "已落地 [x]"],
    ["一、授权信源池", "1.6 新浪期货公开盘口", "SI2611、SF2611、AL2611、CU2609、PS2611主力实时盘口量价数据", "core/collector.py", "标准场内公开数据，实时抓取即查即用，不存本地日K库", "实时盘口/收盘价", "已落地 [x]"],
    ["一、授权信源池", "1.7 信源管理红线", "【彻底剔除市场中台信源】平台中台仅作为主系统载体，全量数据严格来自上述5大专业池", "每日研报输出工作流.md", "【红线规则】所有报价与资讯必须标明百川/Mysteel/SMM等正规出处", "全时段生效", "已落地 [x]"],

    # 第二层
    ["二、时效过滤与本地库", "2.1 时间窗口过滤器", "严格筛选时间窗口数据，过滤历史陈旧脏数据", "core/collector.py", "【取新不取旧】周二至五取昨收至今日早间最新；周一取周末全量", "每日出报前触发", "已落地 [x]"],
    ["二、时效过滤与本地库", "2.2 本地 SQLite 现货表", "tb_spot_prices：持久化金属硅分规格产区价、硅铁产区价、有机硅出厂价", "core/database.py\ndata/market_database.db", "【非标先入库后出报】必须严格落地本地库核验后再跑脚本", "出报前持久化更新", "已落地 [x]"],
    ["二、时效过滤与本地库", "2.3 行业与开工率指标表", "tb_industry_indicators：存储全国及分省开工率(si_op_rate_prov)、兰炭/焦/电极成本", "core/database.py", "支持按省份查询开工率；支持神木与内蒙电石采购双口径", "周频/调价通告", "已落地 [x]"],
    ["二、时效过滤与本地库", "2.4 权威资讯库表", "tb_industry_news：存储昨日至今日早间权威要闻，含跳转原文URL", "core/database.py", "带原文跳转超链接，支持点击直达信源官方网页", "按出报日动态抓取", "已落地 [x]"],
    ["二、时效过滤与本地库", "2.5 数据库管理控制台", "db_manager.py CLI工具：--status(查看概览), --dump(查看明细), --init(初始化)", "db_manager.py", "支持运维人员随时对账、校准和快速数据自检", "按需随时执行", "已落地 [x]"],

    # 第三层
    ["三、核心计算引擎", "3.1 期现动态基差核算", "工业硅主力基差(+720升水)、硅铁主力基差(+134)：现货均价减期货结算价", "core/engine.py", "自动结合公开期货结算价与本地库现货推导升贴水结构", "出报时动态计算", "已落地 [x]"],
    ["三、核心计算引擎", "3.2 地图省份全称映射", "get_si_regional_map_data()、get_si_op_rate_map_data()、get_sf_spot_map_data()", "core/database.py\ncore/engine.py", "自动聚合产区均价，100%匹配GeoJSON法定全称，消除灰白与NaN", "动态绑定数据库", "已落地 [x]"],
    ["三、核心计算引擎", "3.3 原料真实频次采样", "兰炭/石墨电极/石油焦走势重构为周度及调价节点采样(10期)", "config/series_data.json\ncore/engine.py", "【拒绝虚假连续日频】真实呈现大宗现货阶段性跳涨阶梯特征", "真实调价周期", "已落地 [x]"],
    ["三、核心计算引擎", "3.4 生产成本水位模型", "工业硅现金成本8400、完全成本9000~9600、现货9430与盘面现价8710对比", "core/engine.py", "量化测算盘面跌破完全成本下沿的安全边际(约290元/吨)", "动态对比", "已落地 [x]"],
    ["三、核心计算引擎", "3.5 确定性三态策略推导", "基于阈值规则表生成产销挺价、随行就市与买入套保策略；标注事实/推断/存疑", "core/engine.py", "明确策略生效逻辑与失效触发阈值(如跌破9300或反弹破9600)", "规则引擎自动化", "已落地 [x]"],

    # 第四层
    ["四、模板渲染引擎", "4.1 高管30秒速读看板", "置顶红黄绿三态卡片，展示现货挺价、硅铁随行与期货套保核心窗口", "core/renderer.py", "【决策优先】打开页面3秒掌握核心产销建议与套保空间", "置顶高优先级呈现", "已落地 [x]"],
    ["四、模板渲染引擎", "4.2 成本与盘面水位计", "生产成本区间标尺，直观展示现金/完全成本/现货均价与现价位置", "core/renderer.py", "视觉化呈现盘面处于深度贴水与安全边际买入区间", "动态指针定位", "已落地 [x]"],
    ["四、模板渲染引擎", "4.3 现货版面重构", "4行核心牌号精简看板(441/421/553/3303)，17项明细放入折叠框默认收起", "core/renderer.py", "彻底解决大篇幅表格挤占地图宽度的问题，清爽紧凑", "默认折叠，按需展开", "已落地 [x]"],
    ["四、模板渲染引擎", "4.4 高清热力地图交互", "彻底关闭地图表面静态文字(杜绝NaN)；悬浮展示富Tooltip省份牌号区间浮窗", "config/charts_template.js\ncore/renderer.py", "工业硅均价地图(蓝渐变)+开工率地图(红黑渐变)+硅铁地图(紫渐变)", "鼠标悬浮交互", "已落地 [x]"],
    ["四、模板渲染引擎", "4.5 硅铁4大深度图表", "收盘持仓130日、期现基差60日、月度区间8月、郑商所仓单走势", "config/charts_template.js\ncore/renderer.py", "【100%对齐工业硅】图表结构对称同构，基差仓单全景覆盖", "2x2响应式网格", "已落地 [x]"],
    ["四、模板渲染引擎", "4.6 上下游各品种专属资讯", "上游(兰炭/电极/焦)与下游(多晶硅/DMC/ADC12/沪铝/钢招/镁)专属资讯条目+URL", "core/renderer.py", "【品种专属直达】每个具体品种配独立资讯与信源官方链接", "带点击直达链接", "已落地 [x]"],

    # 第五层
    ["五、归档与分发", "5.1 HTML 全景研报生成", "生成 reports/每日AI研报_YYYYMMDD.html 及 daily_report_latest.html", "core/renderer.py\nmain.py", "自包含完整JS与矢量地图，支持离线查看、移动端自适应与打印", "每日生成落盘", "已落地 [x]"],
    ["五、归档与分发", "5.2 钉钉多维表格沉淀", "沉淀指标记录至钉钉多维表格(AI表格 Base)，本地镜像multidimensional_base_records.json", "core/dingtalk_service.py", "生成唯一REC编号，结构化沉淀收盘/现货/基差/开工率与报告URL", "自动沉淀归档", "已落地 [x]"],
    ["五、归档与分发", "5.3 钉钉群聊与卡片推送", "自动生成200字Markdown高管决策早报卡片并推送到指定群聊与个人负责人", "core/dingtalk_service.py\nconfig/app_config.json", "精准推送至销售决策群、营销二部群、销售负责人与套保负责人", "每日 07:45 自动推送", "已落地 [x]"],
    ["五、归档与分发", "5.4 定时守护与一键执行", "scheduler.py每日07:45定时触发；main.py CLI入口；run_report.bat Windows快捷批处理", "scheduler.py\nmain.py\nrun_report.bat", "支持一键手工补发与无人值守定时后台运行两种模式", "常驻守护/一键调用", "已落地 [x]"]
]

for row_idx, r in enumerate(data1, start=3):
    ws1.append(r)
    ws1.row_dimensions[row_idx].height = 24
    # 样式
    style_range(ws1, 1, row_idx, 7, row_idx, font=font_data, border=border_cell, alignment=align_left)
    ws1.cell(row=row_idx, column=1).alignment = align_center
    ws1.cell(row=row_idx, column=2).alignment = align_left
    ws1.cell(row=row_idx, column=4).alignment = align_left
    ws1.cell(row=row_idx, column=6).alignment = align_center
    ws1.cell(row=row_idx, column=7).alignment = align_center
    ws1.cell(row=row_idx, column=7).font = font_success
    ws1.cell(row=row_idx, column=7).fill = fill_success
    
    if "红线" in r[1]:
        ws1.cell(row=row_idx, column=2).fill = fill_alert
        ws1.cell(row=row_idx, column=5).fill = fill_alert

# 合并一级层级单元格
current_val = None
start_row = 3
for r in range(3, len(data1) + 4):
    val = ws1.cell(row=r, column=1).value
    if val != current_val:
        if current_val is not None and r - 1 > start_row:
            ws1.merge_cells(start_row=start_row, start_column=1, end_row=r-1, end_column=1)
            ws1.cell(row=start_row, column=1).font = font_bold_data
            ws1.cell(row=start_row, column=1).fill = fill_sub_header
        start_row = r
        current_val = val

# ==========================================
# Sheet 2: 【研报版面与章节大纲】
# ==========================================
ws2 = wb.create_sheet(title="研报版面与章节大纲")
ws2.views.sheetView[0].showGridLines = True

ws2.append(["硅产业链每日 AI 研报 (V5.3) · 完整版面与章节结构大纲"])
ws2.merge_cells("A1:F1")
ws2["A1"].font = font_title
ws2["A1"].fill = PatternFill(start_color="17306B", end_color="17306B", fill_type="solid")
ws2["A1"].alignment = align_center
ws2.row_dimensions[1].height = 36

headers2 = ["章节编号", "章节名称 (Section)", "版面核心组件 / 展示形式", "包含指标、规格与覆盖品种", "专属解读与外部原文链接", "权威信源平台"]
ws2.append(headers2)
ws2.row_dimensions[2].height = 28
style_range(ws2, 1, 2, 6, 2, font=font_header, fill=fill_header, border=border_cell, alignment=align_center)

data2 = [
    ["置顶看板", "★ 30秒高管决策速读", "红黄绿高亮三列网格卡片", "①工业硅现货挺价 ②硅铁产销随行 ③买入套保窗口开启", "提炼30秒决策摘要，标明安全边际与失效条件", "系统计算引擎推导"],
    ["第〇节", "〇 数据健康度", "状态通告黄底警示条", "付费墙状态(SMM会员)、风控触发、DMC双口径分歧(92元差)", "已接入5大专业池账户校验，信源严格闭环说明", "百川/Mysteel/SMM"],
    ["核心KPI", "核心量价速览卡片栏", "8个高对比度KPI指标方块", "SI主力收盘、现货均价、主力基差、开工率、SF主力、宁夏75#、硅铁利用率、ADC12铝", "展示7日/月环比涨跌幅、升贴水结构、历史极值对比", "公开期货/百川/Mysteel/SMM"],
    ["第一节", "一 每日市场总览", "全景标准行情表格 + 今日快讯", "SI2611、SF2611、PS2611、AL2611量价持仓比与月涨跌幅", "6条今日最新要闻快讯（带点击直达原文超链接）", "新浪期货/百川/Mysteel/SMM"],
    ["第二节", "二 工业硅深度分析", "生产成本与盘面价格水位计", "现金成本8400、完全成本9000~9600、现价8710、现货9430", "直观展示盘面跌破完全成本下沿的安全边际(290元)", "通用成本模型估算"],
    ["2.1", "2.1 期货价格、主力龙虎榜与基差", "广期所主力4大深度图表 + 奇货可查成交龙虎榜卡片", "①收盘持仓130日 ②期现基差60日 ③月度区间8月 ④仓单走势；【奇货可查龙虎榜】买方Top5(中信4.39万手+3284) vs 卖方Top5(国泰4.45万手-5699)", "空头主力国泰君安获利减仓离场，多头盟主中信期货逆势加仓托底", "新浪期货/广期所/奇货可查"],
    ["2.2", "2.2 现货价格与产区地图", "4行精简看板 + 默认折叠17项明细 + 交互热力地图", "441#(9350)、421#(9488)、553#(9079)、3303#(9850)各产区均价；新疆/云南/四川/内蒙/重庆/华东", "百川日评(新疆大厂减产落地)；地图悬浮富Tooltip展示该省详细牌号", "百川盈孚 (Baiinfo)"],
    ["2.3", "2.3 供应：矿热炉开工率", "工业硅分产区开工率地图 + 结构分析", "全国806台矿热炉开工率27.79%；新疆53.42%、云南20.11%、四川20.31%、内蒙26.98%、宁夏100%", "揭示西南丰水期不丰产逆向选择，新疆大厂主导边际定价", "我的钢铁网 (Mysteel)"],
    ["2.4", "2.4 上游原燃料成本走势", "5大原燃料卡片 + 真实频次曲线 + 各品种专属资讯", "神木小料(968.8)、电石采购中料(1100)、针状焦(9825)、石油焦(3292)、石墨电极(17181)", "【专属资讯】兰炭跳涨、电极挺价、石油焦探涨、针状焦平稳4条独立资讯+URL", "我的钢铁网/百川盈孚"],
    ["2.5", "2.5 下游相关需求联动", "5大下游卡片 + 60日联动曲线 + 各品种专属资讯", "多晶硅致密料(34500)、有机硅DMC(13658)、铝合金ADC12(24100)、沪铝AL2611(24055)", "【专属资讯】多晶硅自律挺价、DMC封单待会、铝合金韧性3条独立资讯+URL", "百川盈孚/上海有色网"],
    ["2.6", "2.6 工业硅汇总分析", "确定性三态供需格局 + 产销套保建议", "现货【阶段性挺价+顺势出货】；期货套保【买入套保窗口开启】", "明确失效条件：441#跌破9300或仓单停滞；套保反弹至9600上方失效", "规则决策引擎"],
    ["第三节", "三 硅铁深度分析 (同构)", "同构4大深度图表 (2x2 网格)", "①主力收盘持仓(130日) ②期现基差(60日) ③月均价与区间(8个月) ④郑商所仓单(周度)", "【与工业硅100%对齐】彻底解决单线无基差问题，全面反映期现联动", "新浪期货/郑商所/Mysteel"],
    ["3.2", "3.2 现货价格与产区地图", "产区价格表格 + 硅铁75#产区热力地图", "宁夏(6100)、甘肃(6100)、青海(6100)、内蒙(6000)、陕西(6100)、山西(6150)；75B/75A指数", "Mysteel日评(兰炭推升现货走强)；地图悬浮展示75#与72#价格", "我的钢铁网 (Mysteel)"],
    ["3.3", "3.3 供应：产能利用率与产量", "8月产能利用率与产量公报", "综合产能利用率60.26%(环比-0.78pct)；产量500,110吨(环比-1.28%)；1-8月累计371.8万吨", "Mysteel月度调研事实数据解读", "我的钢铁网 (Mysteel)"],
    ["3.4", "3.4 硅铁上游成本走势", "成本卡片 + 兰炭调价走势图 + 成本专属资讯", "神木小料出厂价 vs 内蒙古电石企业采购中料到厂价(1100元，跳涨130元)", "【专属资讯】兰炭全线提涨130-150元拉动成本上移150-180元、主产区电价浮动+URL", "我的钢铁网/百川盈孚"],
    ["3.5", "3.5 硅铁下游需求与钢招", "下游脱氧与金属镁卡片 + 钢招专属资讯", "炼钢脱氧(~75%需求)、金属镁(~15%需求)、SF2611联动", "【专属资讯】9月华东主流钢厂硅铁首轮询盘(6100-6200元)、镁锭平稳运行+URL", "我的钢铁网 (Mysteel)"],
    ["3.6", "3.6 硅铁汇总分析", "成本推涨共振供需格局 + 产销套保建议", "现货【随行就市，成本支撑不出低价】；套保【利润修复后再评估卖保】", "关注9月钢招定价：若≥6200则现货中枢上移；若低于6000策略失效", "规则决策引擎"],
    ["第四节", "四 有机硅外贸视角", "DMC出厂表 + FOB折算表 + 30品类折叠表", "DMC山东/华东等五区域均价(13650)；DMC/生胶/107胶/硅油/白炭黑FOB折算参考；30项基础行情", "百川日评(行业自律会议前厂家封单观望)；FOB美元折算参考", "百川盈孚 (Baiinfo)"],
    ["第五节", "五 深加工品种分析", "深加工4大卡片 + 石墨电极深度评述", "石墨电极主流均价(17181，+1.78%)、电解铜均价(110420)、锂电铜箔加工费、活性炭", "百川碳素评述：石油焦提涨夯实底部，企业挺价意愿强", "百川盈孚/上海有色网"],
    ["第六节", "六 产销与套保建议总表", "全品种结构化决策建议清单", "工业硅441#、有机硅DMC、硅铁75#、期货买入备货套保窗口提示", "逐一列出决策依据、具体建议行动、明确失效条件与跟踪指标", "规则决策引擎"]
]

for row_idx, r in enumerate(data2, start=3):
    ws2.append(r)
    ws2.row_dimensions[row_idx].height = 24
    style_range(ws2, 1, row_idx, 6, row_idx, font=font_data, border=border_cell, alignment=align_left)
    ws2.cell(row=row_idx, column=1).alignment = align_center
    ws2.cell(row=row_idx, column=1).font = font_bold_data
    ws2.cell(row=row_idx, column=2).font = font_bold_data
    ws2.cell(row=row_idx, column=6).alignment = align_center

# ==========================================
# Sheet 3: 【数据源与本地数据库映射表】
# ==========================================
ws3 = wb.create_sheet(title="数据源与本地库映射表")
ws3.views.sheetView[0].showGridLines = True

ws3.append(["硅产业链 5 大专业源与本地 SQLite 数据库字段映射表"])
ws3.merge_cells("A1:G1")
ws3["A1"].font = font_title
ws3["A1"].fill = PatternFill(start_color="17306B", end_color="17306B", fill_type="solid")
ws3["A1"].alignment = align_center
ws3.row_dimensions[1].height = 36

headers3 = ["数据类别", "品种 / 核心指标名称", "授权信源平台 (账号)", "更新频次与发布规律", "本地数据库表名 (SQLite)", "关键字段 (Fields)", "地图/报表映射规则"]
ws3.append(headers3)
ws3.row_dimensions[2].height = 28
style_range(ws3, 1, 2, 7, 2, font=font_header, fill=fill_header, border=border_cell, alignment=align_center)

data3 = [
    ["非标现货", "金属硅分规格产区报价 (441/421/553/3303)", "百川盈孚 (xjjsgy)", "工作日每日 17:00~18:00", "tb_spot_prices", "spec, region, low_price, high_price, avg_price", "按产区加权均价映射至新疆/云南/四川/内蒙/重庆/华东"],
    ["非标现货", "硅铁六大产区现货报价 (75#/72#)", "我的钢铁网 (13732137816)", "工作日每日 16:30~17:30", "tb_spot_prices", "variety='硅铁', spec='75#', region, avg_price, change_val", "映射至宁夏/甘肃/青海/内蒙古/陕西/山西法定全称"],
    ["非标现货", "有机硅 DMC 五区域出厂价", "百川盈孚 (xjjsgy)", "工作日每日 17:00", "tb_spot_prices", "variety='有机硅DMC', region, low_price, high_price, avg_price", "展示五区域均价并折算FOB美元参考价"],
    ["非标现货", "1# 电解铜现货均价与升贴水", "上海有色网 (15809939868)", "工作日每日 11:30", "tb_spot_prices", "variety='电解铜', avg_price, change_val", "铜铝共振行情联动分析"],
    ["非标现货", "ADC12 铝合金全区域报价", "上海有色网 (15809939868)", "工作日每日 11:30", "tb_spot_prices", "variety='ADC12', avg_price, change_val", "工业硅铝合金第一大下游刚需测算"],
    ["产业指标", "全国806台矿热炉开工率", "我的钢铁网 (13732137816)", "周度发布 (周四/五)", "tb_industry_indicators", "indicator_key='si_op_rate', value=27.79, unit='%'", "反映历史极低开工位与减产收缩"],
    ["产业指标", "工业硅分省矿热炉开工率", "我的钢铁网 (13732137816)", "周度发布", "tb_industry_indicators", "indicator_key='si_op_rate_prov', region, value", "映射至新疆维吾尔自治区(53.42%)、云南(20.11%)等全称"],
    ["产业指标", "硅铁综合产能利用率与产量", "我的钢铁网 (13732137816)", "月度发布 (月初公布上月)", "tb_industry_indicators", "indicator_key='sf_util_rate', value=60.26, unit='%'", "产量50万吨，同比+2.41%"],
    ["产业指标", "兰炭·神木小料出厂均价", "我的钢铁网 (13732137816)", "调价节点与周度采样", "tb_industry_indicators", "indicator_key='lantan_shenmu', value=968.8, unit='元/吨'", "硅铁与工业硅还原剂成本托底指标"],
    ["产业指标", "内蒙古电石企业兰炭采购中料", "我的钢铁网 (13732137816)", "调价通告 (9/2执行到厂价)", "tb_industry_indicators", "indicator_key='lantan_dianshi', value=1100, unit='元/吨'", "跳涨130元，推动硅铁现货普涨100-150元"],
    ["产业指标", "石墨电极主流规格均价", "百川盈孚 (xjjsgy)", "旬度及调价通告采样", "tb_industry_indicators", "indicator_key='shimodianji', value=17181, unit='元/吨'", "日涨+1.78%，电极企业挺价"],
    ["产业指标", "石油焦市场均价", "百川盈孚 (xjjsgy)", "周度均价采样", "tb_industry_indicators", "indicator_key='shiyoujiao', value=3292, unit='元/吨'", "夯实碳素电极价格底部"],
    ["产业指标", "针状焦熟焦均价", "百川盈孚 (xjjsgy)", "旬度采样", "tb_industry_indicators", "indicator_key='zhenzhuangjiao', value=9825, unit='元/吨'", "负极与高级碳素需求平稳"],
    ["权威资讯", "昨日至今日早间行业重点要闻", "百川/Mysteel/SMM (各授权号)", "每日出报前过滤抓取", "tb_industry_news", "title, url, source, published_date, summary", "带原文跳转超链接，供管理层点击溯源"],
    ["公开期货", "SI/SF/AL/CU/PS 主力连续日K与实时盘口", "新浪期货官方公开接口", "开盘交易时段实时更新", "不存本地库 (即查即用)", "symbol, close, settle, change_pct, volume, open_interest", "计算动态基差、60日联动与绘制130日量价K线"]
]

for row_idx, r in enumerate(data3, start=3):
    ws3.append(r)
    ws3.row_dimensions[row_idx].height = 24
    style_range(ws3, 1, row_idx, 7, row_idx, font=font_data, border=border_cell, alignment=align_left)
    ws3.cell(row=row_idx, column=1).alignment = align_center
    ws3.cell(row=row_idx, column=1).font = font_bold_data
    ws3.cell(row=row_idx, column=3).alignment = align_center
    ws3.cell(row=row_idx, column=5).alignment = align_center

# ==========================================
# Sheet 4: 【日常运维与执行指令清单】
# ==========================================
ws4 = wb.create_sheet(title="日常运维与执行指令")
ws4.views.sheetView[0].showGridLines = True

ws4.append(["M7 智能研报子系统 · 日常运维与标准执行指令清单"])
ws4.merge_cells("A1:F1")
ws4["A1"].font = font_title
ws4["A1"].fill = PatternFill(start_color="17306B", end_color="17306B", fill_type="solid")
ws4["A1"].alignment = align_center
ws4.row_dimensions[1].height = 36

headers4 = ["操作序号", "业务操作场景", "执行指令 (Windows PowerShell / CMD)", "主要功能与产出物", "推荐执行时间 / 触发频次", "检查验收标准"]
ws4.append(headers4)
ws4.row_dimensions[2].height = 28
style_range(ws4, 1, 2, 6, 2, font=font_header, fill=fill_header, border=border_cell, alignment=align_center)

data4 = [
    ["1", "一键生成并推送今日研报", "python main.py --run-now\n(或双击 run_report.bat)", "全链路运行：抓取公开期货+更新本地现货库+指标推导+生成V5.3 HTML+沉淀多维表格+推送钉钉卡片", "每日早晨 07:45 或随时手工补报", "终端输出全链路执行成功，生成 reports/daily_report_latest.html"],
    ["2", "仅生成报告但不推送钉钉", "python main.py --run-now --no-push", "生成并归档 HTML 报告并回写本地多维表格，不打扰群聊（用于预演排版）", "日常调试或测试版面调整时", "HTML正常生成，无钉钉网络调用"],
    ["3", "指定历史日期重新跑报", "python main.py --date 2026-09-01", "针对指定日期执行完整指标计算与归档生成，支持历史研报重构", "补录历史研报或复盘时", "生成指定日期的 HTML 归档报告"],
    ["4", "测试 5 大信源账户连通性", "python test_account_connect.py", "测试百川盈孚、我的钢铁网、上海有色网、铁合金在线、奇货可查网络状态与授权匹配", "系统部署上线前 / 排查网络异常时", "控制台输出全部专业信源 HTTP 200 OK"],
    ["5", "查看本地非标数据库概览", "python db_manager.py --status", "输出当前本地 SQLite 数据库中现货报价数、品类数、最新开工率与资讯条数", "日常巡检数据完整度时", "显示 139+ 报价、14+ 关键指标、50+ 资讯"],
    ["6", "查看今日已入库现货明细", "python db_manager.py --dump", "打印今日入库的金属硅分规格价、硅铁产区价、开工率、兰炭神木小料与电石采购价", "核验外部数据入库是否准确时", "清晰打印当日各产区各规格报价与最新资讯"],
    ["7", "重新初始化并灌入基线数据", "python db_manager.py --init", "重建本地 SQLite 数据表结构并重新写入基线数据（不影响审计归档）", "数据库重置或新增字段时", "输出成功初始化并灌入记录条数"],
    ["8", "启动后台定时守护调度器", "python main.py --daemon\n(或 python scheduler.py)", "启动后台轻量守护线程，每日 07:45 准时自动触发全链路出报与分发", "部署为长期常驻后台服务时", "终端常驻并每分钟巡检排程时间"]
]

for row_idx, r in enumerate(data4, start=3):
    ws4.append(r)
    ws4.row_dimensions[row_idx].height = 28
    style_range(ws4, 1, row_idx, 6, row_idx, font=font_data, border=border_cell, alignment=align_left)
    ws4.cell(row=row_idx, column=1).alignment = align_center
    ws4.cell(row=row_idx, column=1).font = font_bold_data
    ws4.cell(row=row_idx, column=2).font = font_bold_data
    ws4.cell(row=row_idx, column=5).alignment = align_center

# 自动调整所有 Sheet 的列宽
for sheet in wb.worksheets:
    for col in sheet.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            # 忽略首行大标题的超长跨列
            if cell.row == 1:
                continue
            val_str = str(cell.value or '')
            # 按照中文字符大致宽度计算
            line_lens = [sum(2 if ord(c) > 127 else 1 for c in line) for line in val_str.split('\n')]
            if line_lens:
                max_len = max(max_len, max(line_lens))
        sheet.column_dimensions[col_letter].width = min(max(max_len + 4, 12), 48)

try:
    wb.save(OUTPUT_EXCEL)
    print(f"✓ Excel 流程脑图与研报大纲已成功生成并保存至: {OUTPUT_EXCEL}")
except PermissionError:
    alt_file = os.path.join(BASE_DIR, 'M7智能研报子系统_全景流程与研报大纲_最新版.xlsx')
    wb.save(alt_file)
    print(f"✓ 原文件被 Excel 软件打开占用，已安全保存至新文件: {alt_file}")
