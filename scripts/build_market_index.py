#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
构建 DeepSeek Harness 官方「插件 → 发现」标准索引文件（Plugin Market Index Format 1）。

输出两份完全一致的标准索引：
  1. site/index.json  → 随 EdgeOne 发布至 https://dsh-plugin-hub.cn/index.json（国内访问最快，推荐）
  2. index.json       → 位于仓库根目录，支持在 DSH 发现页直接填 https://github.com/helloHupc/dsh-plugin-hub

数据来源与构建策略：
  - 基础元数据（分类、最新 Star、多源状态、官方标记等）：读取 data/plugins.json
  - 已核验版本基座（含精确 SemVer / 40 位 Git commit SHA / npm 周下载量）：融合 bruc3van/awesome-dsh-plugin-pro 的 dsh-market-index.json
  - 增量 npm 版本补全：对 data/plugins.json 中其余高星且含 npm 包名的插件，并发查询 npm registry（24h 缓存于 data/npm_versions_cache.json）获取真实最新 SemVer 版本
  - 发布前执行严格 Format 1 校验（对齐 @deepseek-ai/dsh-plugin-market-index），确保 DSH 客户端一次添加通过且一键安装可用

用法：
    python3 scripts/build_market_index.py
    python3 scripts/build_market_index.py --offline    # 跳过网络请求，仅用本地缓存
"""
import argparse
import concurrent.futures
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA_FILE = os.path.join(ROOT, "data", "plugins.json")
CACHE_FILE = os.path.join(ROOT, "data", "npm_versions_cache.json")
MARKET_PRO_CACHE = os.path.join(ROOT, "data", "raw", "market_pro_index.json")
OUT_SITE = os.path.join(ROOT, "site", "index.json")
OUT_ROOT = os.path.join(ROOT, "index.json")

MARKET_PRO_URL = "https://raw.githubusercontent.com/bruc3van/awesome-dsh-plugin-pro/main/data/dsh-market-index.json"
NPM_REGISTRY = "https://registry.npmjs.org"
UA = "Mozilla/5.0 (dsh-plugin-hub market-index-builder; +https://dsh-plugin-hub.cn)"

MAX_NPM_ENRICH = 400       # 额外从 npm registry 查真实版本的高星插件上限
NPM_CACHE_TTL = 24 * 3600  # 24 小时缓存有效期
MAX_WORKERS = 12

# ---- 对齐 @deepseek-ai/dsh-plugin-market-index 的正则与常量 ----
PACKAGE_NAME_RE = re.compile(r"^(?:@[a-z0-9][a-z0-9._~-]*/)?[a-z0-9][a-z0-9._~-]*$")
NUMERIC = r"(?:0|[1-9]\d*)"
PRERELEASE = rf"(?:{NUMERIC}|\d*[a-zA-Z-][0-9a-zA-Z-]*)"
SEMVER_RE = re.compile(
    rf"^{NUMERIC}\.{NUMERIC}\.{NUMERIC}(?:-{PRERELEASE}(?:\.{PRERELEASE})*)?(?:\+[0-9a-zA-Z-]+(?:\.[0-9a-zA-Z-]+)*)?$"
)
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
PATH_SEG_RE = re.compile(r"^[A-Za-z0-9._@+-]+$")
LANG_ID_RE = re.compile(r"^[a-z]{2,8}(?:-[a-z0-9]{1,8})*$")
GH_REPO_RE = re.compile(r"github\.com/([^/]+)/([^/#?]+)")
MAX_PUBLISH_TS = 10**11

CATEGORIES_DECL = {
    "ui":            {"title": {"en": "UI Enhancements", "zh": "UI 增强"}},
    "theme":         {"title": {"en": "Themes & Appearance", "zh": "主题与外观"}},
    "model":         {"title": {"en": "Models & Providers", "zh": "模型与接入"}},
    "memory":        {"title": {"en": "Memory & Context", "zh": "记忆与上下文"}},
    "tools":         {"title": {"en": "Tools & Capabilities", "zh": "工具与能力"}},
    "skill":         {"title": {"en": "Skills & Prompts", "zh": "技能包"}},
    "workflow":      {"title": {"en": "Workflow & Automation", "zh": "工作流与自动化"}},
    "notify":        {"title": {"en": "Notifications & Integrations", "zh": "通知与集成"}},
    "dev":           {"title": {"en": "Development & Runtime", "zh": "开发与运行时"}},
    "market":        {"title": {"en": "Plugin Markets & Managers", "zh": "插件市场与管理"}},
    "vision":        {"title": {"en": "Multimodal & Vision", "zh": "多模态与视觉"}},
    "mobile":        {"title": {"en": "Mobile & PWA", "zh": "手机与移动端"}},
    "tui":           {"title": {"en": "Desktop & TUI", "zh": "桌面与终端"}},
    "cost":          {"title": {"en": "Cost & Usage", "zh": "成本与用量"}},
    "security":      {"title": {"en": "Security & Permissions", "zh": "安全与权限"}},
    "fun":           {"title": {"en": "Just for Fun", "zh": "娱乐"}},
    "uncategorized": {"title": {"en": "Other", "zh": "其他"}},
}

LABELS_DECL = {
    "official":     {"title": {"en": "Official", "zh": "官方"}},
    "npm":          {"title": {"en": "npm Package", "zh": "npm 包"}},
    "git":          {"title": {"en": "Git Source", "zh": "Git 源码包"}},
    "multi-source": {"title": {"en": "Multi-Source Verified", "zh": "多源收录"}},
    "updated-week": {"title": {"en": "Updated Recently", "zh": "近 7 天更新"}},
}

SORT_KEYS_DECL = {
    "github_stars":         {"title": {"en": "GitHub Stars", "zh": "Star 热度"}, "order": "desc"},
    "npm_weekly_downloads": {"title": {"en": "Weekly Downloads", "zh": "周下载量"}, "order": "desc"},
}

MARKET_PRO_CAT_MAP = {
    "ecosystem-resources": "market",
    "utilities": "tools",
    "media-vision": "vision",
    "web-browser": "tools",
    "multi-agents": "workflow",
    "ui-experience": "ui",
    "agents-workflows": "workflow",
    "integrations-sharing": "notify",
    "knowledge-research": "memory",
    "developer-tools": "dev",
}


def make_ssl_context():
    try:
        import certifi  # noqa: PLC0415
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        return None


SSL_CTX = make_ssl_context()


def http_get_json(url, accept="application/json", timeout=20):
    headers = {"User-Agent": UA, "Accept": accept}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except ssl.SSLError:
        ctx = ssl._create_unverified_context()
        with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))


def parse_iso_ts(iso):
    if not iso or not isinstance(iso, str):
        return None
    try:
        s = iso.strip()
        if len(s) == 10:
            s += "T00:00:00+00:00"
        else:
            s = s.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        ts = int(dt.timestamp())
        return ts if 0 <= ts < MAX_PUBLISH_TS else None
    except ValueError:
        return None


def valid_pkg_name(name):
    return isinstance(name, str) and 0 < len(name) <= 214 and bool(PACKAGE_NAME_RE.match(name))


def clean_path(p):
    if not p or not isinstance(p, str):
        return None
    p = p.strip().strip("/")
    if not p:
        return None
    segs = p.split("/")
    for seg in segs:
        if seg in ("", ".", "..") or not PATH_SEG_RE.match(seg):
            return None
    return "/".join(segs)


def clean_http_url(url, allow_query=False):
    if not url or not isinstance(url, str):
        return None
    u = url.strip()
    try:
        parsed = urllib.parse.urlsplit(u)
    except ValueError:
        return None
    if parsed.scheme not in ("https", "http") or not parsed.netloc:
        return None
    if parsed.username or parsed.password:
        return None
    if not allow_query and (parsed.query or parsed.fragment or "?" in u or "#" in u):
        return None
    return u


def clean_git_url(url):
    u = clean_http_url(url, allow_query=False)
    if not u or not u.startswith("https://"):
        return None
    parsed = urllib.parse.urlsplit(u)
    path = parsed.path or ""
    segs = [s for s in path.split("/") if s]
    if len(segs) < 2:
        return None
    if re.search(r"\.(?:tgz|tar\.gz)$", path, re.I):
        return None
    return u


def clean_localized(val):
    if isinstance(val, str):
        s = val.strip()
        return s if s else None
    if isinstance(val, dict):
        out = {}
        for k, v in val.items():
            if isinstance(k, str) and LANG_ID_RE.match(k) and isinstance(v, str) and v.strip():
                out[k] = v.strip()
        if "en" not in out:
            if out:
                # 仅有中文时补齐 en，满足 Format 1 强制含 en 的约束
                out["en"] = next(iter(out.values()))
            else:
                return None
        return out
    return None


def clean_versions(raw_versions):
    if not isinstance(raw_versions, list):
        return []
    seen = set()
    out = []
    for v in raw_versions:
        if not isinstance(v, dict):
            continue
        ver = v.get("version")
        if not isinstance(ver, str) or not SEMVER_RE.match(ver) or ver in seen:
            continue
        ts = v.get("publishTimestamp")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)):
            continue
        ts = int(ts)
        if ts < 0 or ts >= MAX_PUBLISH_TS:
            continue
        src = v.get("source")
        if not isinstance(src, dict):
            continue
        stype = src.get("type")
        clean_src = None
        if stype == "npm":
            clean_src = {"type": "npm"}
            reg = clean_http_url(src.get("registry"), allow_query=False)
            if reg:
                clean_src["registry"] = reg
        elif stype == "git":
            gurl = clean_git_url(src.get("url"))
            commit = src.get("commit")
            if gurl and isinstance(commit, str) and COMMIT_RE.match(commit):
                clean_src = {"type": "git", "url": gurl, "commit": commit}
                gpath = clean_path(src.get("path"))
                if gpath:
                    clean_src["path"] = gpath
        if not clean_src:
            continue
        entry = {
            "version": ver,
            "publishTimestamp": ts,
            "source": clean_src,
        }
        eng = v.get("engines")
        if isinstance(eng, dict) and isinstance(eng.get("dsh"), str) and eng["dsh"].strip():
            # 简单过滤明显非法的 semver range 字符
            dsh_rng = eng["dsh"].strip()
            if re.match(r"^[0-9A-Za-z.*^~<>=|\s+-]+$", dsh_rng):
                entry["engines"] = {"dsh": dsh_rng}
        seen.add(ver)
        out.append(entry)
    return out


def repo_key_from_url(url):
    if not url or not isinstance(url, str):
        return None
    m = GH_REPO_RE.search(url)
    if not m:
        return None
    owner, name = m.group(1), m.group(2)
    if name.endswith(".git"):
        name = name[:-4]
    return f"{owner}/{name}".lower()


def load_market_pro(offline=False):
    if not offline:
        try:
            doc = http_get_json(MARKET_PRO_URL, timeout=30)
            os.makedirs(os.path.dirname(MARKET_PRO_CACHE), exist_ok=True)
            with open(MARKET_PRO_CACHE, "w", encoding="utf-8") as f:
                json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))
            return doc
        except Exception as e:  # noqa: BLE001
            print(f"  ! 拉取 market_pro_index 失败({e}), 尝试读取本地缓存")
    if os.path.exists(MARKET_PRO_CACHE):
        with open(MARKET_PRO_CACHE, encoding="utf-8") as f:
            return json.load(f)
    return {"plugins": []}


def load_npm_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:  # noqa: BLE001
            pass
    return {}


def fetch_npm_latest(pkg):
    encoded = urllib.parse.quote(pkg, safe="@/")
    url = f"{NPM_REGISTRY}/{encoded}"
    try:
        doc = http_get_json(url, accept="application/vnd.npm.install-v1+json", timeout=12)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"missing": True, "checkedAt": int(time.time())}
        return None
    except Exception:  # noqa: BLE001
        return None

    latest = (doc.get("dist-tags") or {}).get("latest")
    if not isinstance(latest, str) or not SEMVER_RE.match(latest):
        return {"missing": True, "checkedAt": int(time.time())}

    vinfo = (doc.get("versions") or {}).get(latest) or {}
    engines = vinfo.get("engines") if isinstance(vinfo, dict) else None
    dsh_eng = engines.get("dsh") if isinstance(engines, dict) and isinstance(engines.get("dsh"), str) else None
    ts = parse_iso_ts(doc.get("modified")) or int(time.time())
    return {
        "version": latest,
        "publishTimestamp": ts,
        "dshEngine": dsh_eng,
        "checkedAt": int(time.time()),
    }


def validate_index(doc):
    """对齐 @deepseek-ai/dsh-plugin-market-index/src/index.ts 的严格校验。"""
    assert doc.get("format") == 1, "$.format must be 1"
    assert isinstance(doc.get("title"), (str, dict)), "$.title invalid"
    if isinstance(doc["title"], dict):
        assert "en" in doc["title"], "$.title must contain en"
    meta = doc.get("metadata") or {}
    cats = meta.get("categories") or {}
    labels = meta.get("labels") or {}
    skeys = meta.get("sortKeys") or {}
    seen_names = set()
    for i, p in enumerate(doc.get("plugins") or []):
        name = p.get("name")
        assert valid_pkg_name(name), f"$.plugins[{i}].name invalid: {name}"
        assert name not in seen_names, f"$.plugins[{i}].name duplicate: {name}"
        seen_names.add(name)
        pm = p.get("metadata") or {}
        if "category" in pm:
            assert pm["category"] in cats, f"$.plugins[{i}].metadata.category undeclared: {pm['category']}"
        pl = pm.get("labels") or []
        assert len(pl) == len(set(pl)), f"$.plugins[{i}].metadata.labels duplicate"
        for lb in pl:
            assert lb in labels, f"$.plugins[{i}].metadata.labels undeclared: {lb}"
        for sk, sv in (pm.get("sortKeys") or {}).items():
            assert sk in skeys, f"$.plugins[{i}].metadata.sortKeys undeclared: {sk}"
            assert isinstance(sv, (int, float)) and not isinstance(sv, bool), f"$.plugins[{i}].metadata.sortKeys.{sk} invalid"
        vers = p.get("versions") or []
        assert len(vers) >= 1, f"$.plugins[{i}].versions empty"
        seen_v = set()
        for j, v in enumerate(vers):
            assert SEMVER_RE.match(v["version"]), f"$.plugins[{i}].versions[{j}].version invalid"
            assert v["version"] not in seen_v, f"$.plugins[{i}].versions[{j}].version duplicate"
            seen_v.add(v["version"])
            assert isinstance(v["publishTimestamp"], int) and 0 <= v["publishTimestamp"] < MAX_PUBLISH_TS
            src = v["source"]
            if src["type"] == "git":
                assert COMMIT_RE.match(src["commit"])
                assert clean_git_url(src["url"]) == src["url"]
            else:
                assert src["type"] == "npm"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="离线模式，仅使用本地缓存")
    ap.add_argument("--max-npm", type=int, default=MAX_NPM_ENRICH, help="最多额外查询 npm 的插件数")
    args = ap.parse_args()

    with open(DATA_FILE, encoding="utf-8") as f:
        hub_data = json.load(f)

    hub_plugins = hub_data.get("plugins") or []
    hub_by_repo = {p["id"].lower(): p for p in hub_plugins if p.get("id")}
    hub_by_npm = {}
    for p in hub_plugins:
        if p.get("npm") and valid_pkg_name(p["npm"]):
            hub_by_npm.setdefault(p["npm"], p)

    now_ts = int(time.time())
    week_cutoff = now_ts - 7 * 86400

    print("== 1. 读取已核验版本基座 (market_pro_index) ==")
    mpro = load_market_pro(offline=args.offline)
    mpro_plugins = mpro.get("plugins") or []
    print(f"  载入 {len(mpro_plugins)} 条基座插件")

    final_by_name = {}
    covered_repos = set()

    for mp in mpro_plugins:
        name = (mp.get("name") or "").strip()
        if not valid_pkg_name(name) or name in final_by_name:
            continue
        vers = clean_versions(mp.get("versions"))
        if not vers:
            continue

        repo_obj = mp.get("repository") or {}
        repo_url_raw = repo_obj.get("url") if isinstance(repo_obj, dict) else None
        rkey = repo_key_from_url(repo_url_raw)
        hub_rec = (hub_by_repo.get(rkey) if rkey else None) or hub_by_npm.get(name)

        # 分类优先用我们自己的统一分类，回退 market_pro 映射
        mp_meta = mp.get("metadata") or {}
        cat = None
        if hub_rec and hub_rec.get("category") in CATEGORIES_DECL:
            cat = hub_rec["category"]
        elif isinstance(mp_meta.get("category"), str):
            cat = MARKET_PRO_CAT_MAP.get(mp_meta["category"], "uncategorized")
        if cat not in CATEGORIES_DECL:
            cat = "uncategorized"

        # 合并 Stars / 下载量
        mp_sk = mp_meta.get("sortKeys") or {}
        stars = None
        if hub_rec and hub_rec.get("stars") is not None:
            stars = int(hub_rec["stars"])
        elif isinstance(mp_sk.get("stars"), (int, float)):
            stars = int(mp_sk["stars"])
        downloads = None
        if isinstance(mp_sk.get("npm_weekly_downloads"), (int, float)):
            downloads = int(mp_sk["npm_weekly_downloads"])

        # 标签
        labels = []
        if hub_rec and hub_rec.get("official"):
            labels.append("official")
        src_types = {v["source"]["type"] for v in vers}
        if "npm" in src_types:
            labels.append("npm")
        elif "git" in src_types:
            labels.append("git")
        if hub_rec and len(hub_rec.get("sources") or []) >= 2:
            labels.append("multi-source")
        pushed_ts = parse_iso_ts(hub_rec.get("pushed_at")) if hub_rec else None
        if not pushed_ts and isinstance(mp_sk.get("repositoryUpdated"), (int, float)):
            pushed_ts = int(mp_sk["repositoryUpdated"])
        if pushed_ts and pushed_ts >= week_cutoff:
            labels.append("updated-week")

        # 关键词
        kw = []
        seen_kw = set()
        for k in list(mp_meta.get("keywords") or []) + (list(hub_rec.get("topics") or []) if hub_rec else []):
            if isinstance(k, str):
                ks = k.strip()
                if ks and ks.lower() not in seen_kw and len(kw) < 12:
                    seen_kw.add(ks.lower())
                    kw.append(ks)

        title = clean_localized(mp.get("title"))
        desc = clean_localized(mp.get("description"))
        if not desc and hub_rec and hub_rec.get("description"):
            desc = clean_localized(hub_rec["description"][:300])

        author = mp.get("author")
        if not isinstance(author, str) or not author.strip():
            author = hub_rec.get("owner") if hub_rec else None

        homepage = clean_http_url(mp.get("homepage"), allow_query=True)
        if not homepage and rkey:
            homepage = f"https://dsh-plugin-hub.cn/p/{rkey}/"

        repo_clean = None
        clean_rurl = clean_http_url(repo_url_raw, allow_query=False)
        if not clean_rurl and rkey:
            clean_rurl = f"https://github.com/{rkey}"
        if clean_rurl:
            repo_clean = {"url": clean_rurl}
            rdir = clean_path(repo_obj.get("directory") if isinstance(repo_obj, dict) else None)
            if rdir:
                repo_clean["directory"] = rdir

        sort_keys = {}
        if stars is not None and stars >= 0:
            sort_keys["github_stars"] = stars
        if downloads is not None and downloads >= 0:
            sort_keys["npm_weekly_downloads"] = downloads

        entry = {
            "name": name,
            "metadata": {
                "category": cat,
                "keywords": kw,
                "labels": labels,
                "sortKeys": sort_keys,
            },
            "versions": vers,
        }
        if title:
            entry["title"] = title
        if desc:
            entry["description"] = desc
        if isinstance(author, str) and author.strip():
            entry["author"] = author.strip()
        if homepage:
            entry["homepage"] = homepage
        if repo_clean:
            entry["repository"] = repo_clean

        final_by_name[name] = (entry, bool(hub_rec and hub_rec.get("official")))
        if rkey:
            covered_repos.add(rkey)

    print(f"  基座合规收录: {len(final_by_name)} 条")

    # ---- 2. 从 data/plugins.json 中挑选其余高星 npm 插件，增量查询 npm registry 补全真实版本 ----
    print("== 2. 增量查询 npm Registry 补全高星插件真实版本 ==")
    npm_cache = load_npm_cache()
    candidates = []
    seen_pkg = set(final_by_name.keys())
    ranked_hub = sorted(
        hub_plugins,
        key=lambda p: (not p.get("official"), p.get("stars") is None, -(p.get("stars") or 0), p["name"]),
    )
    for p in ranked_hub:
        pkg = (p.get("npm") or "").strip()
        if not valid_pkg_name(pkg) or pkg in seen_pkg:
            continue
        if p["id"].lower() in covered_repos:
            continue
        seen_pkg.add(pkg)
        candidates.append((pkg, p))
        if len(candidates) >= args.max_npm:
            break

    to_fetch = []
    for pkg, _ in candidates:
        cached = npm_cache.get(pkg)
        if not cached or (now_ts - int(cached.get("checkedAt") or 0)) > NPM_CACHE_TTL:
            to_fetch.append(pkg)

    if to_fetch and not args.offline:
        print(f"  待查询 npm registry: {len(to_fetch)} 个（命中缓存 {len(candidates) - len(to_fetch)} 个）")
        with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
            futs = {ex.submit(fetch_npm_latest, pkg): pkg for pkg in to_fetch}
            ok_cnt = 0
            for fut in concurrent.futures.as_completed(futs):
                pkg = futs[fut]
                res = fut.result()
                if res is not None:
                    npm_cache[pkg] = res
                    if not res.get("missing"):
                        ok_cnt += 1
        print(f"  npm 查询完成: 有效版本 {ok_cnt} / {len(to_fetch)}")
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(npm_cache, f, ensure_ascii=False, separators=(",", ":"))
    else:
        print(f"  全部命中本地缓存（{len(candidates)} 个候选，跳过网络查询）")

    added_npm = 0
    for pkg, p in candidates:
        info = npm_cache.get(pkg)
        if not info or info.get("missing"):
            continue
        ver = info.get("version")
        ts = info.get("publishTimestamp") or parse_iso_ts(p.get("pushed_at")) or now_ts
        ver_obj = {
            "version": ver,
            "publishTimestamp": int(ts),
            "source": {"type": "npm"},
        }
        if info.get("dshEngine"):
            ver_obj["engines"] = {"dsh": info["dshEngine"]}
        vers = clean_versions([ver_obj])
        if not vers:
            continue

        cat = p.get("category") if p.get("category") in CATEGORIES_DECL else "uncategorized"
        labels = ["npm"]
        if p.get("official"):
            labels.insert(0, "official")
        if len(p.get("sources") or []) >= 2:
            labels.append("multi-source")
        pushed_ts = parse_iso_ts(p.get("pushed_at"))
        if pushed_ts and pushed_ts >= week_cutoff:
            labels.append("updated-week")

        kw = [t.strip() for t in (p.get("topics") or []) if isinstance(t, str) and t.strip()][:10]
        sort_keys = {}
        if p.get("stars") is not None and p["stars"] >= 0:
            sort_keys["github_stars"] = int(p["stars"])

        entry = {
            "name": pkg,
            "title": p.get("name") or pkg,
            "metadata": {
                "category": cat,
                "keywords": kw,
                "labels": labels,
                "sortKeys": sort_keys,
            },
            "versions": vers,
            "homepage": f"https://github.com/{p['id']}",
            "repository": {"url": f"https://github.com/{p['id']}"},
        }
        desc = clean_localized((p.get("description") or "")[:300])
        if desc:
            entry["description"] = desc
        if p.get("owner"):
            entry["author"] = str(p["owner"]).strip()

        final_by_name[pkg] = (entry, bool(p.get("official")))
        added_npm += 1

    print(f"  npm 补全新增: {added_npm} 条，总计: {len(final_by_name)} 条")

    # ---- 3. 默认排序：官方优先 -> Star 降序 -> 周下载降序 -> 名称升序 ----
    ordered = sorted(
        final_by_name.values(),
        key=lambda item: (
            not item[1],
            -(item[0]["metadata"]["sortKeys"].get("github_stars") or -1),
            -(item[0]["metadata"]["sortKeys"].get("npm_weekly_downloads") or -1),
            item[0]["name"],
        ),
    )

    index_doc = {
        "format": 1,
        "title": {
            "en": "DSH Plugin Hub",
            "zh": "DSH 插件聚合站",
        },
        "description": {
            "en": "Curated & verified DeepSeek Harness (dsh) plugin index from dsh-plugin-hub.cn — auto-refreshed from 8 community sources with real installable npm & Git versions.",
            "zh": "DSH 插件聚合站（dsh-plugin-hub.cn）官方兼容索引：汇聚 8 大社区源、自动分类与真实可安装版本校验。",
        },
        "metadata": {
            "categories": CATEGORIES_DECL,
            "labels": LABELS_DECL,
            "sortKeys": SORT_KEYS_DECL,
        },
        "plugins": [item[0] for item in ordered],
    }

    print("== 3. 执行官方 Format 1 严格校验 ==")
    validate_index(index_doc)
    print(f"  ✓ 校验通过！共 {len(index_doc['plugins'])} 个可安装插件")

    payload = json.dumps(index_doc, ensure_ascii=False, separators=(",", ":"))
    for out_path in (OUT_SITE, OUT_ROOT):
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(payload)

    mb = len(payload.encode("utf-8")) / 1024 / 1024
    print(f"== 构建完成: {len(index_doc['plugins'])} 条可安装插件, {mb:.2f} MB → site/index.json & index.json ==")


if __name__ == "__main__":
    main()
