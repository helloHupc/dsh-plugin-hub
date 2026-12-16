#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SEO 静态构建:
从 data/plugins.json 生成可爬取的:
  1. site/index.html        (首页 + Top 100 静态卡片 + 分类导航)
  2. site/cat/<id>/index.html       (16 个分类静态聚合页)
  3. site/p/<owner>/<name>/index.html (Top 300 热门插件静态详情页)
  4. site/robots.txt + site/sitemap.xml (全量收录所有静态页)

用法:
    python3 scripts/build_site.py                 # SITE_URL 默认 dsh-plugin-hub.cn
    SITE_URL=https://xxx python3 scripts/build_site.py
    python3 scripts/build_site.py --url https://xxx
"""
import argparse
import html
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE_DIR = os.path.join(ROOT, "site")
DATA_FILE = os.path.join(ROOT, "data", "plugins.json")
PARTNERS_FILE = os.path.join(HERE, "partners.json")
TEMPLATE = os.path.join(SITE_DIR, "index.template.html")

TOP_HOME = 100     # 首页静态嵌入的插件数
TOP_DETAIL = 300   # 生成独立静态详情页的热门插件数
TOP_PER_CAT = 60   # 每个分类页展示的 Top 插件数

DEFAULT_URL = "https://dsh-plugin-hub.cn"
SAFE_SEG_RE = re.compile(r"^[A-Za-z0-9._-]+$")

# 分类 id → 中文名(与 aggregate.py 一致)
CAT_ZH = {
    "ui": "UI 增强", "theme": "主题与外观", "model": "模型与接入",
    "memory": "记忆与上下文", "tools": "工具与能力", "skill": "技能包",
    "workflow": "工作流与自动化", "notify": "通知与集成", "dev": "开发与运行时",
    "market": "插件市场与管理", "vision": "多模态与视觉", "mobile": "手机与移动端",
    "tui": "桌面与终端", "cost": "成本与用量", "security": "安全与权限",
    "fun": "娱乐", "uncategorized": "未分类",
}

CAT_DESC = {
    "ui": "聚焦 DeepSeek Harness 界面布局、侧边栏、仪表盘、消息面板与交互体验增强类插件。",
    "theme": "自定义 DSH 皮肤、深浅主题配色、动态壁纸、交互动效与音效的外观类插件。",
    "model": "接入 DeepSeek、OpenAI、Claude、Gemini、本地 Ollama 及多模型路由与 API 代理的接入插件。",
    "memory": "提供跨会话长期记忆、上下文压缩、历史归档与知识库检索能力的记忆类插件。",
    "tools": "集成 MCP Server、浏览器自动化、文件检索、Shell 执行、文档解析与 Git 能力的工具插件。",
    "skill": "开箱即用的 Agent 技能包、领域提示词（SKILL.md）与工程规范扩展插件。",
    "workflow": "支持多 Agent 协作编排、定时任务、自动化流水线与深度研究工作流的插件。",
    "notify": "打通飞书、微信、Telegram、Discord、Slack、邮件与 Webhook 消息集成的通知插件。",
    "dev": "面向插件开发者与工程团队的调试器、SDK、Hooks 桥接、测试与运行时插件。",
    "market": "插件市场、依赖与版本管理、一键安装与生态索引类管理插件。",
    "vision": "涵盖图像识别、OCR、截屏理解、语音合成（TTS）与语音转写（ASR）的多模态插件。",
    "mobile": "移动端 PWA、手机遥控电脑与远程访问本机 DeepSeek Harness 的移动协作插件。",
    "tui": "桌面客户端、终端 TUI 界面、快捷启动器与系统托盘工具类插件。",
    "cost": "Token 用量监控、账户余额追踪、账单统计与模型省钱路由优化插件。",
    "security": "命令执行审批、权限门控、沙箱隔离、密钥保护与插件安全审计插件。",
    "fun": "桌面宠物、Live2D 形象、小游戏与趣味彩蛋类娱乐插件。",
}

SOURCE_LABELS = {
    "github_topic": "GitHub Topics",
    "dshworks": "dshworks",
    "dsh_radar": "dsh-plugin-radar",
    "market_pro": "DSH Market Pro",
    "kejixiaoliang": "kejixiaoliang",
    "zasenjc": "ZASENJC",
    "awesome_readme": "awesome-dsh",
    "0xsline_readme": "0xsline",
}

LANG_COLORS = {
    "TypeScript": "#3178c6",
    "JavaScript": "#f1e05a",
    "Python": "#3572A5",
    "Rust": "#dea584",
    "Go": "#00ADD8",
    "Shell": "#89e051",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Swift": "#F05138",
    "Kotlin": "#A97BFF",
    "C++": "#f34b7d",
    "Java": "#b07219",
}

VERIFICATION_META = """<meta name="baidu-site-verification" content="codeva-uS8UCJJwRm" />
<meta name="google-site-verification" content="rjsWkDCCfkHJ7blo-HeNfz07xRwx4usHz4uf4jKtF1s" />
<meta name="msvalidate.01" content="9329E6C3C11BB6C1C1928BD2CB4238ED" />"""

SUBPAGE_SCRIPT = """<script>
(function(){
  const MOON='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';
  const SUN='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>';
  const btn=document.getElementById('theme-btn');
  function apply(t){document.documentElement.dataset.theme=t;if(btn){btn.innerHTML=t==='dark'?SUN:MOON;}}
  apply(document.documentElement.dataset.theme||'dark');
  if(btn)btn.addEventListener('click',()=>{const n=document.documentElement.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('dsh-theme',n)}catch(e){}apply(n);});
  let tt=null;
  function toast(msg){const el=document.getElementById('toast');if(!el)return;el.textContent=msg;el.classList.add('show');clearTimeout(tt);tt=setTimeout(()=>el.classList.remove('show'),2000);}
  document.addEventListener('click',(e)=>{
    const tr=e.target.closest('a[data-track]');
    if(tr){try{navigator.sendBeacon('/api/t?p='+encodeURIComponent(tr.dataset.track)+'&r='+encodeURIComponent(location.href));}catch(err){}}
    const cl=e.target.closest('[data-infra-close]');
    if(cl){const st=document.getElementById('infra-strip');if(st)st.hidden=true;return;}
    const c=e.target.closest('[data-copy]');
    if(!c)return;
    const text=c.dataset.copy;
    if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(text).then(()=>toast('已复制：'+text)).catch(()=>toast('请手动复制'));}
    else{const ta=document.createElement('textarea');ta.value=text;ta.style.position='fixed';ta.style.opacity='0';document.body.appendChild(ta);ta.select();try{document.execCommand('copy');toast('已复制：'+text);}catch(err){}ta.remove();}
  });
})();
addEventListener("load",()=>{try{navigator.sendBeacon("/api/t?p="+encodeURIComponent(location.pathname)+"&r="+encodeURIComponent(document.referrer||""))}catch(e){}});
</script>"""

INFRA_ICONS = {
    "server": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="20" height="8" x="2" y="2" rx="2" ry="2"/><rect width="20" height="8" x="2" y="14" rx="2" ry="2"/><line x1="6" x2="6.01" y1="6" y2="6"/><line x1="6" x2="6.01" y1="18" y2="18"/></svg>',
    "shield": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="m9 12 2 2 4-4"/></svg>',
    "sparkles": '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/></svg>',
}


def load_partners():
    if not os.path.exists(PARTNERS_FILE):
        return {"enabled": False, "items": []}
    with open(PARTNERS_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("enabled") or not cfg.get("items"):
        return {"enabled": False, "items": []}
    return cfg


def render_infra_strip(partners):
    if not partners.get("enabled") or not partners.get("items"):
        return ""
    note = (partners.get("note") or "").strip()
    note_html = f'<span class="infra-note">{esc(note)}</span>' if note else ""
    cards = []
    for it in partners["items"]:
        accent = it.get("accent")
        accent_cls = f" infra-card-{accent}" if accent in ("mint", "violet", "amber") else ""
        icon_svg = INFRA_ICONS.get(it.get("icon"), INFRA_ICONS["server"])
        track_attr = f' data-track="{esc(it["track"])}"' if it.get("track") else ""
        cards.append(
            f'<a class="infra-card{accent_cls}" href="{esc(it["url"])}" target="_blank" rel="noopener sponsored"{track_attr}>'
            f'<span class="infra-icon">{icon_svg}</span>'
            f'<div class="infra-body">'
            f'<div class="infra-top-line"><span class="infra-badge">{esc(it.get("badge", "推荐"))}</span>'
            f'<span class="infra-brand">{esc(it.get("brand", ""))}</span></div>'
            f'<div class="infra-title">{esc(it["title"])}</div>'
            f'<p class="infra-desc">{esc(it.get("desc", ""))}</p>'
            f'</div>'
            f'<span class="infra-cta">{esc(it.get("cta", "查看详情"))} ↗</span>'
            f'</a>'
        )
    return (
        '<section class="infra-strip" id="infra-strip" aria-label="云服务与加速推荐">'
        '<div class="infra-head">'
        '<div class="infra-head-left">'
        '<span class="infra-label">生态与云服务推荐</span>'
        f'{note_html}'
        '</div>'
        '<button type="button" class="infra-close" data-infra-close="1" title="暂时收起" aria-label="暂时收起">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6 6 18"/><path d="m6 6 12 12"/></svg>'
        '</button>'
        '</div>'
        f'<div class="infra-grid">{"".join(cards)}</div>'
        '</section>'
    )


def render_infra_sidebar(partners):
    if not partners.get("enabled") or not partners.get("items"):
        return ""
    note = (partners.get("note") or "").strip()
    note_suffix = f' · <span style="font-weight:400;color:var(--muted)">{esc(note)}</span>' if note else ""
    cards = []
    for it in partners["items"]:
        accent = it.get("accent")
        accent_cls = f" infra-card-{accent}" if accent in ("mint", "violet", "amber") else ""
        track_attr = f' data-track="{esc(it["track"])}"' if it.get("track") else ""
        cards.append(
            f'<a class="infra-card{accent_cls}" href="{esc(it["url"])}" target="_blank" rel="noopener sponsored"{track_attr}>'
            f'<div class="infra-sidebar-head">'
            f'<div class="infra-top-line" style="margin-bottom:0"><span class="infra-badge">{esc(it.get("badge", "推荐"))}</span>'
            f'<span class="infra-brand">{esc(it.get("brand", ""))}</span></div>'
            f'<span class="infra-cta">{esc(it.get("cta", "查看"))} ↗</span>'
            f'</div>'
            f'<div class="infra-title">{esc(it["title"])}</div>'
            f'<p class="infra-desc">{esc(it.get("desc", ""))}</p>'
            f'</a>'
        )
    return (
        '<div class="infra-sidebar">'
        f'<div class="modal-block-title" style="margin-bottom:0">生态与云服务推荐{note_suffix}</div>'
        f'{"".join(cards)}'
        '</div>'
    )


def esc(s):
    return html.escape(str(s), quote=True)


def fmt_stars(n):
    if n is None:
        return "–"
    if n >= 10000:
        return f"{n / 1000:.1f}k"
    return f"{n:,}"


def split_id(p):
    pid = p.get("id", "")
    if "/" in pid:
        owner, name = pid.split("/", 1)
    else:
        owner, name = p.get("owner", ""), p.get("name", pid)
    return owner, name


def safe_detail_relpath(p):
    """返回安全的相对详情页路径 p/<owner>/<name>/，不合法则返回 None。"""
    owner, name = split_id(p)
    if not owner or not name:
        return None
    if owner in (".", "..") or name in (".", ".."):
        return None
    if not SAFE_SEG_RE.match(owner) or not SAFE_SEG_RE.match(name):
        return None
    return f"p/{owner}/{name}/"


def rel_pushed(pushed_at):
    if not pushed_at:
        return ""
    try:
        pa = pushed_at.replace("Z", "+00:00")
        dt = datetime.fromisoformat(pa)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        d = (datetime.now(timezone.utc) - dt).days
        if d <= 0:
            return '<span class="push push-fresh">今天更新</span>'
        if d < 30:
            return f'<span class="push">{d} 天前</span>'
        if d < 365:
            return f'<span class="push">{d // 30} 个月前</span>'
        return f'<span class="push">{d // 365} 年前</span>'
    except ValueError:
        return ""


def card(p, detail_set=None, root_prefix=""):
    cat = CAT_ZH.get(p["category"], p["category"])
    owner, name = split_id(p)
    gh_href = p.get("url") or f"https://github.com/{p['id']}"
    dpath = safe_detail_relpath(p) if detail_set and p["id"] in detail_set else None
    title_href = f"{root_prefix}{dpath}" if dpath else gh_href
    title_target = "" if dpath else ' target="_blank" rel="noopener"'
    pushed = rel_pushed(p.get("pushed_at"))
    desc = esc((p.get("description") or "暂无描述")[:140])
    badges = []
    if p.get("official"):
        badges.append('<span class="badge official">官方</span>')
    if p.get("archived"):
        badges.append('<span class="badge arch">已归档</span>')
    lang = p.get("language")
    lang_html = ""
    if lang:
        color = LANG_COLORS.get(lang, "#8ea2c2")
        lang_html = f'<span class="lang"><i class="lang-dot" style="background:{color}"></i>{esc(lang)}</span>'
    npm = p.get("npm")
    srcs = p.get("sources") or []
    if npm:
        cmd = f"dsh plugin add {npm}"
        foot_left = (
            f'<div class="cmd-chip"><code title="{esc(cmd)}">{esc(cmd)}</code>'
            f'<button type="button" class="copy-btn" data-copy="{esc(cmd)}">复制</button></div>'
        )
    else:
        foot_left = f'<a class="repo-link" href="{esc(gh_href)}" target="_blank" rel="noopener">GitHub ↗</a>'
    detail_link = f'<a class="detail-btn" href="{esc(root_prefix + dpath)}" style="text-decoration:none">详情</a>' if dpath else ""
    src_badge = f'<span class="src-count">{len(srcs)} 源</span>' if srcs else ""
    return (
        f'<article class="card" data-cat="{esc(p["category"])}">'
        f'<div class="card-top">'
        f'<a class="name-link" href="{esc(title_href)}"{title_target} title="{esc(p["id"])}">'
        f'<span class="owner-slug">{esc(owner)}/</span><span class="repo-name">{esc(name)}</span>'
        f'</a>'
        f'<span class="star" title="{p.get("stars") or 0:,} Stars">★ {fmt_stars(p.get("stars"))}</span>'
        f'</div>'
        f'<div class="meta">'
        f'<span class="cat cat-{esc(p["category"])}">{esc(cat)}</span>'
        f'{"".join(badges)}{lang_html}{pushed}'
        f'</div>'
        f'<p class="desc">{desc}</p>'
        f'<div class="card-foot">{foot_left}<div class="foot-right">{src_badge}{detail_link}</div></div>'
        f'</article>'
    )


def spotlight_card(p, idx, detail_set=None):
    cat = CAT_ZH.get(p["category"], p["category"])
    owner, name = split_id(p)
    dpath = safe_detail_relpath(p) if detail_set and p["id"] in detail_set else None
    href = dpath or (p.get("url") or f"https://github.com/{p['id']}")
    target = "" if dpath else ' target="_blank" rel="noopener"'
    desc = esc((p.get("description") or "暂无描述")[:96])
    badge = '<span class="badge official">官方</span>' if p.get("official") else f'<span class="spot-rank">#{idx + 1}</span>'
    return (
        f'<article class="spot-card">'
        f'<div class="spot-top">{badge}<span class="cat cat-{esc(p["category"])}">{esc(cat)}</span>'
        f'<span class="star">★ {fmt_stars(p.get("stars"))}</span></div>'
        f'<a class="spot-name" href="{esc(href)}"{target}>'
        f'<span class="owner-slug">{esc(owner)}/</span>{esc(name)}</a>'
        f'<p class="spot-desc">{desc}</p>'
        f'</article>'
    )


def build_cat_bar(plugins):
    counts = Counter(p["category"] for p in plugins if p.get("category") != "uncategorized")
    top = counts.most_common(6)
    total = sum(v for _, v in top) or 1
    segs = []
    for cid, cnt in top:
        pct = max(4.0, cnt / total * 100.0)
        zh = CAT_ZH.get(cid, cid)
        segs.append(
            f'<button type="button" class="dist-seg seg-{esc(cid)}" data-cat="{esc(cid)}" '
            f'style="width:{pct:.2f}%" title="{esc(zh)}: {cnt:,} 个"></button>'
        )
    return "".join(segs)


def fmt_updated_short(iso):
    if not iso:
        return "定时同步"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%m-%d %H:%M UTC")
    except ValueError:
        return iso[:16]


def subpage_shell(*, title, desc, keywords, canonical, url, root_prefix, jsonld, body_html, updated_short):
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="keywords" content="{esc(keywords)}">
<link rel="canonical" href="{esc(canonical)}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="DSH 插件聚合站">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(url)}/logo.png">
<meta property="og:locale" content="zh_CN">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<script type="application/ld+json">{jsonld}</script>
{VERIFICATION_META}
<link rel="icon" href="{root_prefix}favicon.png">
<script>try{{document.documentElement.dataset.theme=localStorage.getItem('dsh-theme')||'dark'}}catch(e){{}}</script>
<link rel="stylesheet" href="{root_prefix}style.css">
</head>
<body>
<div class="bg-canvas" aria-hidden="true">
  <div class="bg-glow bg-glow-a"></div>
  <div class="bg-glow bg-glow-b"></div>
  <div class="bg-grid"></div>
</div>
<nav class="navbar">
  <div class="wrap nav-inner">
    <a class="brand" href="{root_prefix}" aria-label="返回 DSH 插件聚合站首页">
      <span class="logo-wrap"><img class="logo" src="{root_prefix}logo.png" alt="DeepSeek"></span>
      <span class="brand-text">
        <span class="brand-name">DSH 插件聚合站</span>
        <span class="brand-sub">DeepSeek Harness 生态索引</span>
      </span>
    </a>
    <div class="nav-actions">
      <span class="sync-pill"><span class="pulse-dot" aria-hidden="true"></span><span>同步于 {esc(updated_short)}</span></span>
      <button id="theme-btn" class="icon-btn" type="button" title="切换浅色/深色外观" aria-label="切换浅色/深色外观"></button>
      <a class="nav-github" href="https://github.com/helloHupc/dsh-plugin-hub" target="_blank" rel="noopener">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"/></svg>
        <span>GitHub</span>
      </a>
    </div>
  </div>
</nav>
<main class="wrap subpage-wrap">
{body_html}
</main>
<footer class="site-footer">
  <div class="wrap footer-inner">
    <div class="security-banner">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
      <p><strong>安全提示：</strong>安装第三方插件即以你的权限在本机执行第三方代码。本聚合站仅做索引与分类，不做代码安全审计；安装前请务必审阅源码。</p>
    </div>
  </div>
</footer>
<div class="toast" id="toast" role="status" aria-live="polite"></div>
{SUBPAGE_SCRIPT}
</body>
</html>
"""


def build_category_pages(all_plugins, cat_order, cat_counts, detail_set, url, updated_short, date_only, infra_strip_html):
    cat_root = os.path.join(SITE_DIR, "cat")
    if os.path.exists(cat_root):
        shutil.rmtree(cat_root)
    os.makedirs(cat_root, exist_ok=True)

    sitemap_entries = []
    by_cat = {}
    for p in all_plugins:
        by_cat.setdefault(p.get("category") or "uncategorized", []).append(p)

    for cid in cat_order:
        items = by_cat.get(cid, [])
        if not items:
            continue
        items_sorted = sorted(
            items,
            key=lambda p: (not p.get("official"), p.get("stars") is None, -(p.get("stars") or 0), p["name"]),
        )
        top_items = items_sorted[:TOP_PER_CAT]
        zh = CAT_ZH.get(cid, cid)
        cat_desc = CAT_DESC.get(cid, f"收录全网 DeepSeek Harness {zh}相关社区插件。")
        npm_cnt = sum(1 for p in items if p.get("npm"))
        langs = Counter(p.get("language") for p in items if p.get("language")).most_common(3)
        lang_str = " / ".join(k for k, _ in langs) if langs else "多语言"

        canonical = f"{url}/cat/{cid}/"
        title = f"DSH {zh}插件大全（{len(items):,} 个） - DeepSeek Harness 插件聚合站"
        desc = f"精选全网 {len(items):,} 个 DeepSeek Harness (dsh) {zh}插件，其中 {npm_cnt:,} 个支持一键 npm 安装。{cat_desc}"
        keywords = f"dsh {zh}插件,DeepSeek Harness {zh},dsh plugin {cid},DeepSeek 插件大全"

        jsonld = json.dumps({
            "@context": "https://schema.org",
            "@graph": [
                {
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "首页", "item": f"{url}/"},
                        {"@type": "ListItem", "position": 2, "name": zh, "item": canonical},
                    ],
                },
                {
                    "@type": "ItemList",
                    "name": f"DSH {zh}热门插件 Top {len(top_items)}",
                    "numberOfItems": len(items),
                    "itemListElement": [
                        {
                            "@type": "ListItem",
                            "position": i + 1,
                            "name": p["id"],
                            "url": f"{url}/{safe_detail_relpath(p)}" if p["id"] in detail_set and safe_detail_relpath(p) else (p.get("url") or f"https://github.com/{p['id']}"),
                        }
                        for i, p in enumerate(top_items)
                    ],
                },
            ],
        }, ensure_ascii=False)

        nav_strip = "".join(
            f'<a href="../{esc(c)}/" class="{"on" if c == cid else ""}">{esc(CAT_ZH.get(c, c))}<i>{cat_counts[c]:,}</i></a>'
            for c in cat_order
        )
        cards_html = "".join(card(p, detail_set=detail_set, root_prefix="../../") for p in top_items)

        body_html = f"""
<nav class="breadcrumb" aria-label="面包屑导航">
  <a href="../../">首页</a><span>/</span><span aria-current="page">{esc(zh)}</span>
</nav>
<header class="sub-hero">
  <div class="sub-hero-top">
    <div>
      <span class="cat cat-{esc(cid)}" style="display:inline-block;margin-bottom:10px">{esc(zh)}</span>
      <h1>DeepSeek Harness {esc(zh)}插件</h1>
    </div>
  </div>
  <p class="sub-hero-desc">{esc(cat_desc)} 本页展示按 Star 热度排序的 Top {len(top_items)} 个代表插件，点击下方按钮可在首页全量检索全部 {len(items):,} 个插件。</p>
  <div class="sub-metrics">
    <div class="sub-metric"><span>分类收录总数</span><b>{len(items):,}</b></div>
    <div class="sub-metric"><span>支持一键安装</span><b style="color:var(--mint)">{npm_cnt:,}</b></div>
    <div class="sub-metric"><span>常见开发语言</span><b>{esc(lang_str)}</b></div>
  </div>
  <div class="sub-actions">
    <a class="btn-primary" href="../../?cat={esc(cid)}">在首页全量检索全部 {len(items):,} 个插件 →</a>
    <a class="btn-secondary" href="../../">返回全站首页</a>
  </div>
</header>
<nav class="cat-nav-strip" aria-label="切换其他分类">{nav_strip}</nav>
{infra_strip_html}
<section class="grid">{cards_html}</section>
"""

        out_dir = os.path.join(cat_root, cid)
        os.makedirs(out_dir, exist_ok=True)
        html_str = subpage_shell(
            title=title, desc=desc, keywords=keywords, canonical=canonical,
            url=url, root_prefix="../../", jsonld=jsonld, body_html=body_html,
            updated_short=updated_short,
        )
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(html_str)
        sitemap_entries.append((canonical, date_only, "daily", "0.85"))

    return sitemap_entries


def build_plugin_detail_pages(top_plugins, by_cat_detail, detail_set, url, updated_short, date_only, infra_sidebar_html):
    p_root = os.path.join(SITE_DIR, "p")
    if os.path.exists(p_root):
        shutil.rmtree(p_root)
    os.makedirs(p_root, exist_ok=True)

    sitemap_entries = []
    built_count = 0

    for p in top_plugins:
        rel_path = safe_detail_relpath(p)
        if not rel_path:
            continue
        owner, name = split_id(p)
        cid = p.get("category") or "uncategorized"
        cat_zh = CAT_ZH.get(cid, cid)
        gh_url = p.get("url") or f"https://github.com/{p['id']}"
        canonical = f"{url}/{rel_path}"
        full_desc = (p.get("description") or "").strip() or "该插件暂未在 GitHub 提供简介，可点击下方按钮前往原仓库查看完整 README 与使用文档。"
        npm = p.get("npm")
        npm_cmd = f"dsh plugin add {npm}" if npm else None
        clone_cmd = f"git clone https://github.com/{p['id']}.git"
        stars = p.get("stars")
        lang = p.get("language") or "未标注"
        lic = p.get("license") or "详见仓库"
        pushed_date = (p.get("pushed_at") or "")[:10] or date_only
        created_date = (p.get("created_at") or "")[:10] or "–"
        srcs = p.get("sources") or []

        title = f"{p['id']} - DeepSeek Harness 插件安装与介绍 | DSH 插件聚合站"
        short_desc = full_desc[:120]
        install_hint = f"支持一键安装：{npm_cmd}。" if npm_cmd else "支持通过 GitHub 仓库源码安装。"
        desc = f"{p['id']}（★ {stars:,}）是 DeepSeek Harness {cat_zh}插件：{short_desc} {install_hint}" if stars is not None else f"{p['id']} 是 DeepSeek Harness {cat_zh}插件：{short_desc} {install_hint}"
        keywords = f"{p['id']},{name},dsh插件,DeepSeek Harness {cat_zh},dsh plugin,{npm or name}"

        app_ld = {
            "@type": "SoftwareApplication",
            "name": p["id"],
            "applicationCategory": f"DeveloperApplication / {cat_zh}",
            "operatingSystem": "Cross-platform",
            "url": canonical,
            "codeRepository": gh_url,
            "description": full_desc[:300],
            "dateModified": pushed_date,
        }
        if lic and lic != "详见仓库":
            app_ld["license"] = lic
        crumb_items = [{"@type": "ListItem", "position": 1, "name": "首页", "item": f"{url}/"}]
        if cid != "uncategorized":
            crumb_items.append({"@type": "ListItem", "position": 2, "name": cat_zh, "item": f"{url}/cat/{cid}/"})
            crumb_items.append({"@type": "ListItem", "position": 3, "name": p["id"], "item": canonical})
        else:
            crumb_items.append({"@type": "ListItem", "position": 2, "name": p["id"], "item": canonical})

        jsonld = json.dumps({
            "@context": "https://schema.org",
            "@graph": [
                {"@type": "BreadcrumbList", "itemListElement": crumb_items},
                app_ld,
            ],
        }, ensure_ascii=False)

        badges = []
        if p.get("official"):
            badges.append('<span class="badge official">官方</span>')
        if p.get("archived"):
            badges.append('<span class="badge arch">已归档</span>')

        all_cats = []
        for c in [cid] + list(p.get("categories") or []):
            if c and c not in all_cats and c != "uncategorized":
                all_cats.append(c)
        cats_links = "".join(
            f'<a class="cat cat-{esc(c)}" href="../../../cat/{esc(c)}/" style="text-decoration:none">{esc(CAT_ZH.get(c, c))}</a>'
            for c in all_cats
        ) or f'<span class="cat cat-uncategorized">未分类</span>'

        topics = []
        for t in list(p.get("topics") or []) + [x for x in (p.get("tags") or []) if not x.startswith("cat:")]:
            if t and t not in topics:
                topics.append(t)
        topics_html = "".join(
            f'<a class="tag" href="../../../?q={esc(t)}" style="text-decoration:none">#{esc(t)}</a>'
            for t in topics[:20]
        )

        srcs_html = "".join(
            f'<span class="src-chip"><span class="src-chip-dot"></span>{esc(SOURCE_LABELS.get(s, s))}</span>'
            for s in srcs
        )

        # 同类推荐
        rel_candidates = [x for x in by_cat_detail.get(cid, []) if x["id"] != p["id"]][:6]
        related_html = ""
        if rel_candidates:
            rel_cards = "".join(card(x, detail_set=detail_set, root_prefix="../../../") for x in rel_candidates)
            related_html = f"""
<section class="related-section">
  <h2>同类热门 {esc(cat_zh)}插件推荐</h2>
  <div class="grid">{rel_cards}</div>
</section>"""

        cat_crumb = (
            f'<a href="../../../cat/{esc(cid)}/">{esc(cat_zh)}</a><span>/</span>'
            if cid != "uncategorized" else ""
        )

        npm_block = ""
        if npm_cmd:
            npm_block = f"""
    <div>
      <div class="modal-block-title">方式一：DSH CLI 一键安装（推荐）</div>
      <div class="modal-cmd-row">
        <code>{esc(npm_cmd)}</code>
        <button type="button" class="copy-btn" data-copy="{esc(npm_cmd)}">复制</button>
      </div>
    </div>"""

        body_html = f"""
<nav class="breadcrumb" aria-label="面包屑导航">
  <a href="../../../">首页</a><span>/</span>{cat_crumb}<span aria-current="page">{esc(p["id"])}</span>
</nav>

<header class="sub-hero">
  <div class="sub-hero-top">
    <div>
      <div class="meta" style="margin-bottom:10px">
        <a class="cat cat-{esc(cid)}" href="../../../{"cat/" + esc(cid) + "/" if cid != "uncategorized" else ""}" style="text-decoration:none">{esc(cat_zh)}</a>
        {"".join(badges)}
      </div>
      <h1><span class="owner-slug">{esc(owner)}/</span>{esc(name)}</h1>
    </div>
    <span class="star" style="font-size:15px;padding:5px 12px">★ {f"{stars:,}" if stars is not None else "–"}</span>
  </div>
  <p class="sub-hero-desc">{esc(full_desc)}</p>
  <div class="sub-metrics">
    <div class="sub-metric"><span>GitHub Stars</span><b style="color:var(--star)">{f"{stars:,}" if stars is not None else "–"}</b></div>
    <div class="sub-metric"><span>开发语言</span><b>{esc(lang)}</b></div>
    <div class="sub-metric"><span>开源协议</span><b>{esc(lic)}</b></div>
    <div class="sub-metric"><span>最近推送</span><b>{esc(pushed_date)}</b></div>
    <div class="sub-metric"><span>收录数据源</span><b style="color:var(--mint)">{len(srcs)} 个</b></div>
  </div>
  <div class="sub-actions">
    <a class="btn-primary" href="{esc(gh_url)}" target="_blank" rel="noopener">前往 GitHub 原仓库 ↗</a>
    {f'<a class="btn-secondary" href="../../../cat/{esc(cid)}/">查看更多{esc(cat_zh)}插件</a>' if cid != "uncategorized" else ''}
    <a class="btn-secondary" href="../../../">返回全量检索</a>
  </div>
</header>

<section class="detail-grid">
  <div class="detail-panel">
    <h2>安装与使用方式</h2>
    {npm_block}
    <div>
      <div class="modal-block-title">{"方式二：克隆 GitHub 仓库源码" if npm_cmd else "克隆 GitHub 仓库源码"}</div>
      <div class="modal-cmd-row">
        <code>{esc(clone_cmd)}</code>
        <button type="button" class="copy-btn" data-copy="{esc(clone_cmd)}">复制</button>
      </div>
    </div>
    <ol class="install-steps">
      <li>确认本机已安装并初始化 DeepSeek Harness（<code>dsh</code>）。</li>
      <li>安装前建议点击上方链接审阅 GitHub 仓库源码与 README 中的权限说明。</li>
      <li>{"在终端执行上方 <code>dsh plugin add</code> 命令即可自动拉取并注册插件。" if npm_cmd else "克隆后按原仓库 README 指引放入本地 DSH 插件/技能目录即可生效。"}</li>
    </ol>
  </div>

  <aside class="detail-panel">
    <h2>元信息与生态索引</h2>
    <div>
      <div class="modal-block-title">所属分类</div>
      <div class="meta">{cats_links}</div>
    </div>
    {f'<div><div class="modal-block-title">主题标签（点击全站搜索）</div><div class="tags">{topics_html}</div></div>' if topics_html else ''}
    <div>
      <div class="modal-block-title">交叉收录来源（共 {len(srcs)} 个）</div>
      <div class="source-list">{srcs_html}</div>
    </div>
    <div style="font-size:12px;color:var(--muted)">仓库创建：{esc(created_date)} · 最近活跃：{esc(pushed_date)}</div>
    {infra_sidebar_html}
  </aside>
</section>

{related_html}
"""

        out_dir = os.path.join(p_root, owner, name)
        os.makedirs(out_dir, exist_ok=True)
        html_str = subpage_shell(
            title=title, desc=desc, keywords=keywords, canonical=canonical,
            url=url, root_prefix="../../../", jsonld=jsonld, body_html=body_html,
            updated_short=updated_short,
        )
        with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
            f.write(html_str)
        sitemap_entries.append((canonical, pushed_date, "weekly", "0.7"))
        built_count += 1

    return sitemap_entries, built_count


def build(data, url):
    url = url.rstrip("/")
    generated = data["meta"]["generated_at"]
    date_only = generated[:10]
    total = data["meta"]["total"]
    all_plugins = data["plugins"]

    npm_count = sum(1 for p in all_plugins if p.get("npm"))
    multi_count = sum(1 for p in all_plugins if len(p.get("sources") or []) >= 2)
    raw_counts = data["meta"].get("raw_counts") or {}
    live_sources = data["meta"].get("live_sources") or []
    sources_label = f"{len(raw_counts)} 源 ({len(live_sources)} 实时)"
    updated_short = fmt_updated_short(generated)

    # 全量按 官方 + star 排序
    ranked = sorted(
        all_plugins,
        key=lambda p: (not p.get("official"), p.get("stars") is None, -(p.get("stars") or 0), p["name"]),
    )
    top_detail = ranked[:TOP_DETAIL]
    detail_set = {p["id"] for p in top_detail if safe_detail_relpath(p)}

    # 分类统计与顺序（不含 uncategorized 作为独立 SEO 分类页）
    cat_counts = Counter(p.get("category") or "uncategorized" for p in all_plugins)
    cat_order = [
        cid for cid, _ in cat_counts.most_common()
        if cid != "uncategorized" and cid in CAT_ZH
    ]

    # 按分类预存 Top 详情页候选用于“同类推荐”
    by_cat_detail = {}
    for p in ranked:
        if p["id"] in detail_set:
            by_cat_detail.setdefault(p.get("category") or "uncategorized", []).append(p)

    partners = load_partners()
    infra_strip_html = render_infra_strip(partners)
    infra_sidebar_html = render_infra_sidebar(partners)

    # 1. 生成 16 个分类静态页
    cat_sitemap = build_category_pages(
        all_plugins, cat_order, cat_counts, detail_set, url, updated_short, date_only, infra_strip_html
    )

    # 2. 生成 Top 300 热门插件静态详情页
    detail_sitemap, detail_built = build_plugin_detail_pages(
        top_detail, by_cat_detail, detail_set, url, updated_short, date_only, infra_sidebar_html
    )

    # 3. 生成首页 index.html
    home_plugins = ranked[:TOP_HOME]
    cards = "".join(card(p, detail_set=detail_set, root_prefix="") for p in home_plugins)
    spot_cards = "".join(spotlight_card(p, i, detail_set=detail_set) for i, p in enumerate(home_plugins[:4]))
    cat_bar = build_cat_bar(all_plugins)
    cat_links = "".join(
        f'<a href="cat/{esc(cid)}/">{esc(CAT_ZH[cid])}<i>{cat_counts[cid]:,}</i></a>'
        for cid in cat_order
    )

    title = "DSH 插件聚合站 - DeepSeek Harness 插件大全 · 实时聚合检索"
    desc = (f"聚合全网 {total:,} 个 DeepSeek Harness (dsh) 插件:自动分类、按 Star/更新时间排序、支持搜索与一键安装。"
            "8 大社区数据源定时刷新,发现最新 AI Agent 插件。")
    keywords = "dsh插件,DeepSeek Harness 插件,dsh plugin,DeepSeek 插件,AI Agent 插件,插件市场"

    item_list = [
        {
            "@type": "ListItem",
            "position": i + 1,
            "name": p["id"],
            "url": f"{url}/{safe_detail_relpath(p)}" if p["id"] in detail_set and safe_detail_relpath(p) else (p.get("url") or f"https://github.com/{p['id']}"),
        }
        for i, p in enumerate(home_plugins)
    ]
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "name": "DSH 插件聚合站", "url": url + "/",
             "description": desc, "inLanguage": "zh-CN"},
            {"@type": "ItemList", "name": f"热门 DSH 插件 Top {TOP_HOME}",
             "itemListElement": item_list},
        ],
    }, ensure_ascii=False)

    meta = f"""<title>{title}</title>
<meta name="description" content="{desc}">
<meta name="keywords" content="{keywords}">
<link rel="canonical" href="{url}/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="DSH 插件聚合站">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}/">
<meta property="og:image" content="{url}/logo.png">
<meta property="og:locale" content="zh_CN">
<meta name="twitter:card" content="summary">
<meta name="twitter:title" content="{title}">
<meta name="twitter:description" content="{desc}">
<script type="application/ld+json">{jsonld}</script>"""

    tpl = open(TEMPLATE, encoding="utf-8").read()
    out = (
        tpl.replace("{{SEO_META}}", meta)
        .replace("{{STAT_TOTAL}}", f"{total:,}")
        .replace("{{STAT_NPM}}", f"{npm_count:,}")
        .replace("{{STAT_MULTISRC}}", f"{multi_count:,}")
        .replace("{{STAT_SOURCES}}", esc(sources_label))
        .replace("{{STAT_UPDATED}}", esc(updated_short))
        .replace("{{STATIC_CAT_BAR}}", cat_bar)
        .replace("{{STATIC_SPOTLIGHT}}", spot_cards)
        .replace("{{STATIC_CARDS}}", cards)
        .replace("{{STATIC_CAT_LINKS}}", cat_links)
        .replace("{{STATIC_PARTNERS}}", infra_strip_html)
    )
    with open(os.path.join(SITE_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(out)

    # 4. 生成 robots.txt + 全量 sitemap.xml
    with open(os.path.join(SITE_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nDisallow: /api/\nSitemap: {url}/sitemap.xml\n")

    all_urls = [(f"{url}/", date_only, "hourly", "1.0")] + cat_sitemap + detail_sitemap
    sm_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for loc, lastmod, freq, prio in all_urls:
        sm_lines.append(
            f"  <url><loc>{esc(loc)}</loc><lastmod>{esc(lastmod)}</lastmod>"
            f"<changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        )
    sm_lines.append("</urlset>\n")
    with open(os.path.join(SITE_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(sm_lines))

    print(
        f"== 构建完成: 首页 {TOP_HOME} 静态卡片 + {len(cat_sitemap)} 分类页 + "
        f"{detail_built} 详情页, sitemap={len(all_urls)} URL, total={total}"
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=None)
    args = ap.parse_args()
    url = args.url or os.environ.get("SITE_URL") or DEFAULT_URL
    with open(DATA_FILE, encoding="utf-8") as f:
        data = json.load(f)
    build(data, url)


if __name__ == "__main__":
    main()
