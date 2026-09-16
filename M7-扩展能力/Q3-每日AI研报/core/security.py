# -*- coding: utf-8 -*-
"""
security.py — M7 研报子系统安全工具集（审查整改 P1-02 / P1-03 / P2-07 / P2-08）
提供：
1. esc()           —— HTML 文本转义（属性安全，quote=True）
2. clean_html()    —— 半可信富文本净化（仅保留白名单标签 b/strong/i/em/br/a[https]）
3. safe_url()      —— 外链 URL 白名单（仅 https + 授权信源域名），拒绝 javascript:/data: 等
4. safe_json_js()  —— JSON 序列化 + <script> 上下文安全转义（< > & U+2028 U+2029）
5. to_float()      —— 严格数值校验（拒绝非数字字符串静默入库）
"""
import html
import json
import re
import hashlib

# 授权信源域名白名单（外链跳转仅允许以下域名及其子域）
ALLOWED_DOMAINS = (
    'baiinfo.com', 'mysteel.com', 'cnfeol.com', 'smm.cn',
    'finance.sina.com.cn', 'sina.com.cn', 'qhkch.com',
    'gfex.com.cn', 'czce.com.cn',
)

_BLOCKED_SCHEMES = ('javascript:', 'data:', 'vbscript:', 'file:')

_TAG_RE = re.compile(r'<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9]*)[^>]*>')
_ALLOWED_TAGS = {'b', 'strong', 'i', 'em', 'br', 'span'}
_STRIP_BLOCKS_RE = re.compile(
    r'<\s*(script|style|iframe|object|embed|svg|form)[^>]*>.*?<\s*/\s*\1\s*>',
    re.DOTALL | re.IGNORECASE)


def esc(value):
    """HTML 文本转义，属性上下文安全（引号同转）。None → 空串。"""
    return html.escape(str(value if value is not None else ''), quote=True)


def safe_url(url):
    """外链白名单校验：仅允许 https + 授权信源域名；不合规返回 '#'（渲染为不可跳转占位）。"""
    if not url or not isinstance(url, str):
        return '#'
    u = url.strip()
    low = u.lower()
    if any(low.startswith(s) for s in _BLOCKED_SCHEMES):
        return '#'
    if not low.startswith('https://'):
        # http 明文一律拒绝（信源均已支持 https）
        return '#'
    try:
        host = low.split('://', 1)[1].split('/', 1)[0].split(':')[0]
    except Exception:
        return '#'
    for d in ALLOWED_DOMAINS:
        if host == d or host.endswith('.' + d):
            return u
    return '#'


def clean_html(value):
    """半可信富文本净化（P1-02）：
    - 整块删除 script/style/iframe/object/embed/svg/form；
    - 白名单标签 b/strong/i/em/br/span 保留但剥除全部属性（事件处理器/样式全部移除）；
    - <a> 仅保留 href 以 https:// 开头的链接，强制 rel=noopener noreferrer，其余降级为纯文本；
    - 其余标签剥除属性后保留其文本内容。"""
    if value is None:
        return ''
    text = _STRIP_BLOCKS_RE.sub('', str(value))

    def _tag_repl(m):
        slash, tag = m.group(1), m.group(2).lower()
        if tag in _ALLOWED_TAGS:
            return f'<{slash}{tag}>' if slash else f'<{tag}>'
        if tag == 'a':
            if slash:
                return '</a>'
            href_m = re.search(r'href\s*=\s*[\'"]([^\'"]*)[\'"]', m.group(0), re.IGNORECASE)
            href = href_m.group(1) if href_m else ''
            if href.lower().startswith('https://'):
                safe_href = html.escape(href, quote=True)
                return f'<a href="{safe_href}" target="_blank" rel="noopener noreferrer">'
            return '<a>'
        return ''

    return _TAG_RE.sub(_tag_repl, text)


def safe_json_js(obj):
    """JSON → <script> 上下文安全嵌入：
    </script> 提前闭合、HTML 注释、U+2028/U+2029 行终止符全部中和。"""
    s = json.dumps(obj, ensure_ascii=False, default=str)
    s = s.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    s = s.replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    return s


def to_float(value, default=None):
    """严格数值校验：非法输入返回 default（不抛异常、不静默写坏数据）。"""
    try:
        if value is None or value == '':
            return default
        v = float(value)
        if v != v or v in (float('inf'), float('-inf')):  # NaN / Inf
            return default
        return v
    except (TypeError, ValueError):
        return default


def stable_id(*parts):
    """跨进程稳定的哈希 ID（替代内置 hash()，P2-07）。"""
    raw = '|'.join(str(p) for p in parts if p)
    return 'NEWS-' + hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]
