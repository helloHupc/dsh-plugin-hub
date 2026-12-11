#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
SEO 静态构建:从 data/plugins.json 生成可爬取的 site/index.html + robots.txt + sitemap.xml。

问题:前端是 JS 渲染,百度等爬虫不执行 JS,看不到插件内容。
解决:把 Top 100 插件卡片与首屏统计/风向标静态嵌入 HTML(爬虫可读;浏览器里 JS 初始化后无缝接管)。
另注入:title/description/keywords、canonical、OG 分享标签、JSON-LD 结构化数据。

用法:
    python3 scripts/build_site.py                 # SITE_URL 默认 dsh-plugin-hub.cn
    SITE_URL=https://xxx python3 scripts/build_site.py
    python3 scripts/build_site.py --url https://xxx
"""
import argparse
import html
import json
import os
from collections import Counter
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE_DIR = os.path.join(ROOT, "site")
DATA_FILE = os.path.join(ROOT, "data", "plugins.json")
TEMPLATE = os.path.join(SITE_DIR, "index.template.html")
TOP_N = 100  # 静态嵌入的插件数

# 分类 id → 中文名(与 aggregate.py 一致)
CAT_ZH = {
    "ui": "UI 增强", "theme": "主题与外观", "model": "模型与接入",
    "memory": "记忆与上下文", "tools": "工具与能力", "skill": "技能包",
    "workflow": "工作流与自动化", "notify": "通知与集成", "dev": "开发与运行时",
    "market": "插件市场与管理", "vision": "多模态与视觉", "mobile": "手机与移动端",
    "tui": "桌面与终端", "cost": "成本与用量", "security": "安全与权限",
    "fun": "娱乐", "uncategorized": "未分类",
}
DEFAULT_URL = "https://dsh-plugin-hub.cn"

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


def esc(s):
    return html.escape(str(s), quote=True)


def fmt_stars(n):
    if n is None:
        return "–"
    if n >= 10000:
        return f"{n / 1000:.1f}k"
    return f"{n:,}"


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


def split_id(p):
    pid = p.get("id", "")
    if "/" in pid:
        owner, name = pid.split("/", 1)
    else:
        owner, name = p.get("owner", ""), p.get("name", pid)
    return owner, name


def card(p):
    cat = CAT_ZH.get(p["category"], p["category"])
    owner, name = split_id(p)
    href = p.get("url") or f"https://github.com/{p['id']}"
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
    foot_left = (
        f'<div class="cmd-chip"><code>dsh plugin add {esc(npm)}</code></div>'
        if npm
        else f'<a class="repo-link" href="{esc(href)}" target="_blank" rel="noopener">查看仓库 ↗</a>'
    )
    src_badge = f'<span class="src-count">{len(srcs)} 源</span>' if srcs else ""
    return (
        f'<article class="card" data-cat="{esc(p["category"])}">'
        f'<div class="card-top">'
        f'<a class="name-link" href="{esc(href)}" target="_blank" rel="noopener" title="{esc(p["id"])}">'
        f'<span class="owner-slug">{esc(owner)}/</span><span class="repo-name">{esc(name)}</span>'
        f'</a>'
        f'<span class="star" title="{p.get("stars") or 0:,} Stars">★ {fmt_stars(p.get("stars"))}</span>'
        f'</div>'
        f'<div class="meta">'
        f'<span class="cat cat-{esc(p["category"])}">{esc(cat)}</span>'
        f'{"".join(badges)}{lang_html}{pushed}'
        f'</div>'
        f'<p class="desc">{desc}</p>'
        f'<div class="card-foot">{foot_left}<div class="foot-right">{src_badge}</div></div>'
        f'</article>'
    )


def spotlight_card(p, idx):
    cat = CAT_ZH.get(p["category"], p["category"])
    owner, name = split_id(p)
    href = p.get("url") or f"https://github.com/{p['id']}"
    desc = esc((p.get("description") or "暂无描述")[:96])
    badge = '<span class="badge official">官方</span>' if p.get("official") else f'<span class="spot-rank">#{idx + 1}</span>'
    return (
        f'<article class="spot-card">'
        f'<div class="spot-top">{badge}<span class="cat cat-{esc(p["category"])}">{esc(cat)}</span>'
        f'<span class="star">★ {fmt_stars(p.get("stars"))}</span></div>'
        f'<a class="spot-name" href="{esc(href)}" target="_blank" rel="noopener">'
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
        return "每小时同步"
    try:
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return dt.strftime("%m-%d %H:%M UTC")
    except ValueError:
        return iso[:16]


def build(data, url):
    url = url.rstrip("/")
    generated = data["meta"]["generated_at"]
    total = data["meta"]["total"]
    all_plugins = data["plugins"]

    npm_count = sum(1 for p in all_plugins if p.get("npm"))
    multi_count = sum(1 for p in all_plugins if len(p.get("sources") or []) >= 2)
    raw_counts = data["meta"].get("raw_counts") or {}
    live_sources = data["meta"].get("live_sources") or []
    sources_label = f"{len(raw_counts)} 源 ({len(live_sources)} 实时)"

    # 静态卡片:按 star 排序取 Top N
    plugins = sorted(
        all_plugins,
        key=lambda p: (p.get("stars") is None, -(p.get("stars") or 0), p["name"]),
    )[:TOP_N]
    cards = "".join(card(p) for p in plugins)
    spot_cards = "".join(spotlight_card(p, i) for i, p in enumerate(plugins[:4]))
    cat_bar = build_cat_bar(all_plugins)
    updated_short = fmt_updated_short(generated)

    title = "DSH 插件聚合站 - DeepSeek Harness 插件大全 · 实时聚合检索"
    desc = (f"聚合全网 {total:,} 个 DeepSeek Harness (dsh) 插件:自动分类、按 Star/更新时间排序、支持搜索。"
            "多数据源每小时刷新,发现最新 AI Agent 插件。")
    keywords = "dsh插件,DeepSeek Harness 插件,dsh plugin,DeepSeek 插件,AI Agent 插件,插件市场"

    item_list = [
        {"@type": "ListItem", "position": i + 1, "name": p["id"], "url": p.get("url") or f"https://github.com/{p['id']}"}
        for i, p in enumerate(plugins)
    ]
    jsonld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "WebSite", "name": "DSH 插件聚合站", "url": url + "/",
             "description": desc, "inLanguage": "zh-CN"},
            {"@type": "ItemList", "name": f"热门 DSH 插件 Top {TOP_N}",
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
    )
    with open(os.path.join(SITE_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(out)

    date_only = generated[:10]
    with open(os.path.join(SITE_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {url}/sitemap.xml\n")
    with open(os.path.join(SITE_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f'  <url><loc>{url}/</loc><lastmod>{date_only}</lastmod>'
            f'<changefreq>hourly</changefreq><priority>1.0</priority></url>\n'
            "</urlset>\n"
        )
    print(f"== 构建完成: {TOP_N} 静态卡片, canonical={url}/, total={total}")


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
