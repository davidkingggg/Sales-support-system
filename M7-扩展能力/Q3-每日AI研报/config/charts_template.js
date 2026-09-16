// ECharts 核心图表与交互地图全套脚本模板 (V5.2 极致交互与真实信源频率版)

var d1 = __D1__;
var d2 = __D2__;
var d3 = __D3__;
var d4 = __D4__;
var d6 = __D6__;
var d7 = __D7__;
var d8_basis = __D8_BASIS__;
var d9 = __D9__;
var d10 = __D10__;
var d_up_si = __D_UP_SI__;
var d_up_sf = __D_UP_SF__;

// 1. 通用双轴线柱图 (主力收盘 + 持仓量)
function lineBar(id, dates, close, oi, closeName, colors) {
  var el = document.getElementById(id);
  if (!el) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 62, right: 62, top: 34, bottom: 46 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10, rotate: 42 } },
    yAxis: [
      { type: 'value', name: closeName, scale: true, splitLine: { show: true } },
      { type: 'value', name: '持仓(手)', scale: true }
    ],
    series: [
      { name: closeName, type: 'line', data: close, showSymbol: false, lineStyle: { width: 1.8, color: colors[0] }, itemStyle: { color: colors[0] } },
      { name: '持仓量', type: 'bar', yAxisIndex: 1, data: oi, barWidth: '55%', itemStyle: { color: colors[1], opacity: 0.55 } }
    ]
  });
}
lineBar('c1', d1.dates, d1.close, d1.oi, 'SI2611收盘', ['#1f5eff', '#9db4f0']);
lineBar('c7', d7.dates, d7.close, d7.oi, 'SF2611收盘', ['#6b3fa0', '#c3a8e0']);

// 2. 月度均价与波动区间 (工业硅 c2 & 硅铁 c9)
function monthRangeChart(id, months, avg, max, min, colors) {
  var el = document.getElementById(id);
  if (!el) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 62, right: 24, top: 34, bottom: 36 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: months },
    yAxis: { type: 'value', name: '元/吨', scale: true },
    series: [
      { name: '月均价', type: 'bar', data: avg, barWidth: '46%', itemStyle: { color: colors[0] } },
      { name: '月最高', type: 'line', data: max, showSymbol: false, lineStyle: { width: 1.2, color: '#c62828' } },
      { name: '月最低', type: 'line', data: min, showSymbol: false, lineStyle: { width: 1.2, color: '#1e8e3e' } }
    ]
  });
}
monthRangeChart('c2', d2.months, d2.avg, d2.max, d2.min, ['#5b8def']);
monthRangeChart('c9', d9.months, d9.avg, d9.max, d9.min, ['#8e61c9']);

// 3. 现货、主力结算与基差走势 (工业硅 c3 & 硅铁 c8)
function basisChart(id, dates, spot, settle, basis, spotName, settleName, colors) {
  var el = document.getElementById(id);
  if (!el) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 62, right: 62, top: 34, bottom: 46 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10, rotate: 42 } },
    yAxis: [
      { type: 'value', name: '元/吨', scale: true },
      { type: 'value', name: '基差(元/吨)', scale: true }
    ],
    series: [
      { name: spotName, type: 'line', data: spot, showSymbol: false, lineStyle: { width: 1.8, color: colors[0] }, itemStyle: { color: colors[0] } },
      { name: settleName, type: 'line', data: settle, showSymbol: false, lineStyle: { width: 1.8, color: colors[1] }, itemStyle: { color: colors[1] } },
      { name: '基差(右轴)', type: 'line', yAxisIndex: 1, data: basis, showSymbol: false, lineStyle: { width: 1.4, type: 'dashed', color: '#8a6d1a' }, itemStyle: { color: '#8a6d1a' } }
    ]
  });
}
basisChart('c3', d3.dates, d3.spot, d3.settle, d3.basis, '现货基准价', '主力结算', ['#c62828', '#1f5eff']);
basisChart('c8', d8_basis.dates, d8_basis.spot, d8_basis.settle, d8_basis.basis, '宁夏75#现货', 'SF2611结算', ['#c62828', '#6b3fa0']);

// 4. 交易所仓单柱状图 (工业硅 c4 & 硅铁 c10)
function warehouseReceiptChart(id, dates, vals, color, name) {
  var el = document.getElementById(id);
  if (!el) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 70, right: 24, top: 34, bottom: 36 },
    tooltip: { trigger: 'axis' },
    xAxis: { type: 'category', data: dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', name: '仓单(手)', scale: true },
    series: [
      { name: name, type: 'bar', data: vals, barWidth: '55%', itemStyle: { color: color } }
    ]
  });
}
warehouseReceiptChart('c4', d4.dates, d4.vals, '#8a6d1a', '广期所仓单');
warehouseReceiptChart('c10', d10.dates, d10.vals, '#6b3fa0', '郑商所仓单');

// ★ 5. 工业硅上游三大原燃料走势对比（按信源真实调价与周度频次采样）
(function(){
  var el = document.getElementById('c_up_si');
  if (!el || !d_up_si) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 56, right: 56, top: 34, bottom: 36 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: d_up_si.dates, axisLabel: { fontSize: 10 } },
    yAxis: [
      { type: 'value', name: '兰炭/石油焦(元/吨)', scale: true },
      { type: 'value', name: '石墨电极(元/吨)', scale: true }
    ],
    series: [
      { name: '兰炭·神木小料(Mysteel周度)', type: 'line', data: d_up_si.lantan, showSymbol: true, symbolSize: 5, lineStyle: { width: 2, color: '#e08e0b' }, itemStyle: { color: '#e08e0b' } },
      { name: '石油焦市场均价(百川周度)', type: 'line', data: d_up_si.shiyoujiao, showSymbol: true, symbolSize: 5, lineStyle: { width: 2, color: '#1e8e3e' }, itemStyle: { color: '#1e8e3e' } },
      { name: '石墨电极主流(百川调价·右轴)', type: 'line', yAxisIndex: 1, data: d_up_si.shimodianji, showSymbol: true, symbolSize: 5, lineStyle: { width: 2, color: '#6b3fa0' }, itemStyle: { color: '#6b3fa0' } }
    ]
  });
})();

// ★ 6. 硅铁上游兰炭采购对比走势（按调价通告真实频次采样）
(function(){
  var el = document.getElementById('c_up_sf');
  if (!el || !d_up_sf) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 62, right: 24, top: 34, bottom: 36 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: d_up_sf.dates, axisLabel: { fontSize: 10 } },
    yAxis: { type: 'value', name: '元/吨', scale: true },
    series: [
      { name: '神木兰炭小料(出厂价)', type: 'line', data: d_up_sf.shenmu, showSymbol: true, symbolSize: 5, lineStyle: { width: 2, color: '#e08e0b' }, itemStyle: { color: '#e08e0b' } },
      { name: '内蒙电石中料采购价(到厂)', type: 'line', data: d_up_sf.dianshi, showSymbol: true, symbolSize: 5, lineStyle: { width: 2, color: '#c62828' }, itemStyle: { color: '#c62828' } }
    ]
  });
})();

// 7. 下游归一化联动 (c6)
(function(){
  var el = document.getElementById('c6');
  if (!el) return;
  var ch = echarts.init(el);
  ch.setOption({
    grid: { left: 56, right: 24, top: 34, bottom: 46 },
    tooltip: { trigger: 'axis' },
    legend: { top: 0 },
    xAxis: { type: 'category', data: d6.dates, axisLabel: { fontSize: 10, rotate: 42 } },
    yAxis: { type: 'value', name: '归一化(基期=100)', min: function(v){return Math.floor(v.min-0.5);}, max: function(v){return Math.ceil(v.max+0.5);} },
    series: [
      { name: '工业硅SI2611', type: 'line', data: d6.si, showSymbol: false, lineStyle: { width: 1.8, color: '#1f5eff' }, itemStyle: { color: '#1f5eff' } },
      { name: '多晶硅PS2611', type: 'line', data: d6.ps, showSymbol: false, lineStyle: { width: 1.6, color: '#e08e0b' }, itemStyle: { color: '#e08e0b' } },
      { name: '沪铝AL2610(铝合金·换月)', type: 'line', data: d6.al, showSymbol: false, lineStyle: { width: 1.6, color: '#1e8e3e' }, itemStyle: { color: '#1e8e3e' } }
    ]
  });
})();

// ★ 8. 地图渲染核心（名称模糊自适应，彻底消除表面文本，高清富 Tooltip 浮窗）
function mkMap(id, data, title, unit, colors, minVal, maxVal, type) {
  var el = document.getElementById(id);
  if (!el) return;
  var ch = echarts.init(el);

  var siDetails = {
    "新疆": "【553#通氧基准】9,050 元/吨 ｜ 其他参考: 441# 9,200 · 421# 9,500",
    "云南": "【553#基准】8,900~9,100 (均9,000) ｜ 其他参考: 441# 9,400 · 421# 9,550 · 3303# 9,850",
    "四川": "【553#基准】9,100 元/吨 ｜ 其他参考: 441# 9,450 · 421# 9,500 · 3303# 9,700",
    "内蒙": "【553#通氧基准】9,050 元/吨 ｜ 其他参考: 421# 9,400 · 3303# 10,000",
    "重庆": "【553#基准】9,100 元/吨",
    "浙江": "【553#华东港口】9,250 元/吨",
    "江苏": "【553#华东港口】9,250 元/吨",
    "上海": "【553#华东港口】9,250 元/吨"
  };

  var sfDetails = {
    "宁夏": "75# 6,100 (+150) ｜ 72# 5,750",
    "甘肃": "75# 6,100 (+100) ｜ 72# 5,750",
    "青海": "75# 6,100 (+100) ｜ 72# 5,750",
    "内蒙": "75# 6,000 (+0) ｜ 72# 5,750",
    "陕西": "75# 6,100 (+100) ｜ 72# 5,720",
    "山西": "75# 6,150 (+100) ｜ 72# 5,770"
  };

  var opDetails = {
    "新疆": "开工率 53.42% (环比 -0.46pct · 第一大主产区)",
    "云南": "开工率 20.11% (持平 · 丰水期开工受抑)",
    "四川": "开工率 20.31% (环比 -3.13pct · 减炉收缩)",
    "内蒙": "开工率 26.98% (环比 -3.13pct)",
    "甘肃": "开工率 16.67%",
    "宁夏": "开工率 100.00% (满负荷运行)",
    "青海": "开工率 35.50%"
  };

  function matchDetail(dictObj, name) {
    for (var k in dictObj) {
      if (name.indexOf(k) !== -1) return dictObj[k];
    }
    return "";
  }

  ch.setOption({
    title: { text: title, left: 'center', textStyle: { fontSize: 13, color: '#17306b', fontWeight: 600 } },
    tooltip: {
      trigger: 'item',
      backgroundColor: 'rgba(255, 255, 255, 0.96)',
      borderColor: '#c9d8fb',
      borderWidth: 1,
      padding: [8, 12],
      textStyle: { color: '#1a2332' },
      formatter: function(params) {
        if (!params.value || isNaN(params.value)) {
          return '<div style="font-weight:600;font-size:13px">' + params.name + '</div><div style="color:#888;font-size:11.5px;margin-top:2px">非重点监测产区 / 当日无独立报价</div>';
        }
        var valStr = Number(params.value).toLocaleString() + ' ' + unit;
        var subText = "";
        if (type === 'si_spot') subText = matchDetail(siDetails, params.name);
        else if (type === 'sf_spot') subText = matchDetail(sfDetails, params.name);
        else if (type === 'op_rate') subText = matchDetail(opDetails, params.name);

        return '<div style="font-weight:700;font-size:14px;color:#17306b">' + params.name + ' · ' + title + '</div>' +
               '<div style="font-size:16px;color:#c62828;font-weight:700;margin:3px 0">' + valStr + '</div>' +
               (subText ? '<div style="font-size:12px;color:#4a5f80;border-top:1px dashed #e3e8f0;padding-top:4px;margin-top:4px">' + subText + '</div>' : '');
      }
    },
    visualMap: {
      min: minVal,
      max: maxVal,
      text: [unit + '高', unit + '低'],
      inRange: { color: colors },
      left: 10,
      bottom: 10,
      itemHeight: 70,
      textStyle: { fontSize: 10 }
    },
    series: [
      {
        type: 'map',
        map: 'china',
        roam: false,
        zoom: 1.15,
        center: [104.5, 36.5],
        itemStyle: {
          areaColor: '#f1f5f9',
          borderColor: '#cbd5e1',
          borderWidth: 0.8
        },
        label: {
          show: false // ★ 彻底隐藏表面文本，消除乱码重叠
        },
        emphasis: {
          label: { show: false },
          itemStyle: {
            areaColor: '#f59e0b',
            shadowBlur: 8,
            shadowColor: 'rgba(0,0,0,0.2)'
          }
        },
        data: data
      }
    ]
  });
}

mkMap('mapSi', __MAP_SI__, '工业硅 553# 分产区现货价格', '元/吨', ['#dbeafe', '#2563eb', '#1e3a8a'], 8900, 9300, 'si_spot');
mkMap('mapOp', __MAP_OP__, '工业硅分产区开工率', '%', ['#fee2e2', '#ef4444', '#7f1d1d'], 15, 100, 'op_rate');
mkMap('mapSf', __MAP_SF__, '硅铁75#分产区现货价格', '元/吨', ['#ede9fe', '#7c3aed', '#3b0764'], 5900, 6200, 'sf_spot');
