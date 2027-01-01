/* DSH 插件聚合站 — 纯静态前端，数据来自 data/plugins.json，全量本地检索 */
"use strict";

const CAT_COLORS = {
  ui: "#38bdf8",
  model: "#818cf8",
  tools: "#2dd4bf",
  memory: "#fbbf24",
  skill: "#34d399",
  theme: "#f472b6",
  dev: "#60a5fa",
  workflow: "#fb923c",
  notify: "#a78bfa",
  tui: "#22d3ee",
  market: "#c084fc",
  vision: "#e879f9",
  mobile: "#0ea5e9",
  cost: "#a3e635",
  security: "#fb7185",
  fun: "#fdba74",
  uncategorized: "#64748b",
};

const LANG_COLORS = {
  TypeScript: "#3178c6",
  JavaScript: "#f1e05a",
  Python: "#3572A5",
  Rust: "#dea584",
  Go: "#00ADD8",
  Shell: "#89e051",
  HTML: "#e34c26",
  CSS: "#563d7c",
  Swift: "#F05138",
  Kotlin: "#A97BFF",
  "C++": "#f34b7d",
  Java: "#b07219",
  PowerShell: "#012456",
};

const SOURCE_LABELS = {
  github_topic: "GitHub Topics",
  dshworks: "dshworks",
  dsh_radar: "dsh-plugin-radar",
  market_pro: "DSH Market Pro",
  kejixiaoliang: "kejixiaoliang",
  zasenjc: "ZASENJC",
  awesome_readme: "awesome-dsh",
  "0xsline_readme": "0xsline",
};

const ICON_MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>';
const ICON_SUN = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>';
const ICON_COPY = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/></svg>';
const ICON_CHECK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>';

const state = {
  data: null,
  summary: null,
  isPartial: false,
  pluginsById: new Map(),
  taxMap: new Map(),
  anchorTs: Date.now(),
  query: "",
  cats: new Set(),
  onlyNpm: false,
  onlyMulti: false,
  onlyRecent: false,
  sort: "stars",
  page: 1,
  size: 48,
  view: "grid",
  spotTab: "top",
  cachedList: [],
  dirty: true,
};

const $ = (id) => document.getElementById(id);

// ---- 主题切换 ----
const themeBtn = $("theme-btn");
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  themeBtn.innerHTML = t === "dark" ? ICON_SUN : ICON_MOON;
  themeBtn.title = t === "dark" ? "切换到浅色外观" : "切换到深色外观";
  themeBtn.setAttribute("aria-label", themeBtn.title);
}
applyTheme(document.documentElement.dataset.theme || "dark");
themeBtn.addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try { localStorage.setItem("dsh-theme", next); } catch (e) { /* ignore */ }
  applyTheme(next);
});

// ---- 视图模式记忆 ----
function applyView(v) {
  state.view = v === "list" ? "list" : "grid";
  $("grid").classList.toggle("list-view", state.view === "list");
  document.querySelectorAll(".view-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === state.view);
  });
}
try {
  applyView(localStorage.getItem("dsh-view") || "grid");
} catch (e) {
  applyView("grid");
}

// ---- Toast ----
let toastTimer = null;
function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
}

async function copyText(text, btn) {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
    } else {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
    }
    showToast(`已复制：${text}`);
    if (btn) {
      const orig = btn.innerHTML;
      btn.innerHTML = `${ICON_CHECK}<span>已复制</span>`;
      setTimeout(() => { btn.innerHTML = orig; }, 1400);
    }
  } catch (e) {
    showToast("复制失败，请手动选择复制");
  }
}

// ---- 读取 URL 初始筛选参数 (?cat=xxx&q=xxx) ----
function applyInitialUrlParams() {
  try {
    const sp = new URLSearchParams(location.search);
    const cat = (sp.get("cat") || "").trim();
    if (cat) {
      for (const c of cat.split(",")) {
        const clean = c.trim();
        if (clean) state.cats.add(clean);
      }
    }
    const q = (sp.get("q") || "").trim();
    if (q) {
      state.query = q;
      $("search").value = q;
      $("search-clear").hidden = false;
    }
  } catch (e) { /* ignore */ }
}
applyInitialUrlParams();

// ---- 初始化加载（支持分片并发加载 + 首片优先交互 + 旧版单文件回退） ----
async function fetchJsonWithRetry(url, retries = 1) {
  let lastErr = null;
  for (let i = 0; i <= retries; i++) {
    try {
      const res = await fetch(url, { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (e) {
      lastErr = e;
    }
  }
  throw lastErr;
}

function setLoadingLabel(text, done = false) {
  const pill = $("loading-pill");
  if (!pill) return;
  pill.classList.toggle("done", done);
  const span = pill.querySelector("span:last-child");
  if (span && text) span.textContent = text;
}

async function init() {
  try {
    const manifestRes = await fetch("data/manifest.json", { cache: "no-cache" });
    if (manifestRes.ok) {
      const manifest = await manifestRes.json();
      await loadFromManifest(manifest);
      return;
    }
  } catch (e) {
    // 回退到旧版单文件模式
  }

  try {
    setLoadingLabel("同步全量数据中");
    const legacy = await fetchJsonWithRetry("data/plugins.json", 1);
    state.data = legacy;
    state.summary = null;
    state.isPartial = false;
    initTaxonomyAndMeta();
    indexPlugins(state.data.plugins);
    setLoadingLabel("", true);
    renderStats();
    renderCats();
    renderSpotlight();
    state.dirty = true;
    render();
  } catch (e) {
    setLoadingLabel("", true);
    $("result-count").textContent = "全量数据加载失败，当前展示静态热门列表";
    showToast(`数据加载失败：${e.message}`);
  }
}

async function loadFromManifest(manifest) {
  const chunks = manifest.chunks || [];
  state.data = {
    meta: manifest.meta,
    taxonomy: manifest.taxonomy,
    plugins: [],
  };
  state.summary = manifest.summary || null;
  state.isPartial = chunks.length > 1;
  initTaxonomyAndMeta();
  renderStats();
  renderCats();

  if (!chunks.length) {
    state.isPartial = false;
    setLoadingLabel("", true);
    state.dirty = true;
    render();
    return;
  }

  let loadedCount = 0;
  const totalChunks = chunks.length;
  setLoadingLabel(`加载索引 0/${totalChunks}`);

  const chunkPromises = chunks.map((c) =>
    fetchJsonWithRetry(`data/${c.file}`, 1).then((items) => {
      loadedCount += 1;
      if (loadedCount < totalChunks) {
        setLoadingLabel(`同步全量索引 ${loadedCount}/${totalChunks}`);
      }
      return items;
    })
  );

  // 首片（Top 热门插件）就绪即渲染，显著缩短首屏可交互时间
  try {
    const firstChunk = await chunkPromises[0];
    indexPlugins(firstChunk);
    state.data.plugins = firstChunk;
    renderSpotlight();
    state.dirty = true;
    render();
  } catch (e) {
    setLoadingLabel("", true);
    $("result-count").textContent = "首片数据加载失败，当前展示静态热门列表";
    showToast(`数据加载失败：${e.message}`);
    return;
  }

  if (totalChunks === 1) {
    state.isPartial = false;
    setLoadingLabel("", true);
    return;
  }

  // 等待其余分片全部并发加载完成后无缝合并
  const restResults = await Promise.allSettled(chunkPromises.slice(1));
  const merged = state.data.plugins.slice();
  let failedChunks = 0;
  for (const r of restResults) {
    if (r.status === "fulfilled" && Array.isArray(r.value)) {
      indexPlugins(r.value);
      for (let i = 0; i < r.value.length; i++) merged.push(r.value[i]);
    } else {
      failedChunks += 1;
    }
  }
  state.data.plugins = merged;
  state.isPartial = false;
  setLoadingLabel("", true);
  if (failedChunks > 0) {
    showToast(`有 ${failedChunks} 个分片加载失败，已展示已加载的 ${merged.length.toLocaleString()} 条插件`);
  }
  renderSpotlight();
  state.dirty = true;
  render();
}

function initTaxonomyAndMeta() {
  const d = state.data;
  state.taxMap.clear();
  for (const t of d.taxonomy || []) state.taxMap.set(t.id, t);
  const genTs = d.meta && d.meta.generated_at ? Date.parse(d.meta.generated_at) : NaN;
  state.anchorTs = Number.isFinite(genTs) ? genTs : Date.now();
  state.pluginsById.clear();
}

function indexPlugins(list) {
  for (let i = 0; i < list.length; i++) {
    const p = list[i];
    state.pluginsById.set(p.id, p);
    p._ts = p.pushed_at ? (Date.parse(p.pushed_at) || 0) : 0;
    p._srcCount = (p.sources || []).length;
    p._hay = [
      p.id,
      p.name,
      p.owner,
      p.description || "",
      p.description_zh || "",
      p.description_en || "",
      (p.search_keywords || []).join(" "),
      p.npm || "",
      p.language || "",
      (p.tags || []).join(" "),
      (p.topics || []).join(" "),
    ].join(" ").toLowerCase();
  }
}

function renderStats() {
  const m = state.data.meta;
  const ps = state.data.plugins;
  const sum = state.summary;
  const npmCount = sum ? sum.npm_count : ps.reduce((acc, p) => acc + (p.npm ? 1 : 0), 0);
  const multiCount = sum ? sum.multi_count : ps.reduce((acc, p) => acc + (p._srcCount >= 2 ? 1 : 0), 0);
  const totalSources = m.raw_counts ? Object.keys(m.raw_counts).length : 0;
  const liveSet = new Set(m.live_sources || []);

  $("stat-total").textContent = (sum ? sum.total : m.total).toLocaleString();
  $("stat-npm").textContent = npmCount.toLocaleString();
  $("stat-multi").textContent = multiCount.toLocaleString();
  $("stat-sources").textContent = `${totalSources} 源 (${liveSet.size} 实时)`;
  const formattedTime = fmtTimeShort(m.generated_at);
  $("stat-updated").textContent = formattedTime;
  $("nav-updated").textContent = `同步于 ${formattedTime}`;

  // 热门分类分布条 + 图例
  const counts = {};
  if (sum && sum.cat_counts) {
    for (const [k, v] of Object.entries(sum.cat_counts)) {
      if (k && k !== "uncategorized") counts[k] = v;
    }
  } else {
    for (const p of ps) {
      if (p.category && p.category !== "uncategorized") {
        counts[p.category] = (counts[p.category] || 0) + 1;
      }
    }
  }
  const top6 = Object.entries(counts).sort((a, b) => b[1] - a[1]).slice(0, 6);
  const topSum = top6.reduce((s, [, v]) => s + v, 0) || 1;
  const bar = $("dist-bar");
  const leg = $("dist-legend");
  bar.innerHTML = "";
  leg.innerHTML = "";

  for (const [cid, cnt] of top6) {
    const t = state.taxMap.get(cid);
    const zh = t ? t.zh : cid;
    const pct = Math.max(4, (cnt / topSum) * 100);
    const seg = document.createElement("button");
    seg.type = "button";
    seg.className = `dist-seg seg-${cid}`;
    seg.style.width = `${pct.toFixed(2)}%`;
    seg.title = `${zh}：${cnt.toLocaleString()} 个（点击筛选）`;
    seg.onclick = () => selectSingleCategory(cid);
    bar.appendChild(seg);

    const item = document.createElement("button");
    item.type = "button";
    item.className = "dist-leg-item";
    item.innerHTML = `<span class="dist-leg-dot" style="background:${CAT_COLORS[cid] || "#38bdf8"}"></span><span>${esc(zh)} ${fmtCompact(cnt)}</span>`;
    item.onclick = () => selectSingleCategory(cid);
    leg.appendChild(item);
  }

  // Footer 数据源状态
  const foot = $("foot-sources");
  foot.innerHTML = "";
  for (const [k, v] of Object.entries(m.raw_counts || {})) {
    const isLive = liveSet.has(k);
    const s = document.createElement("span");
    s.className = `src-chip${isLive ? "" : " is-cached"}`;
    s.title = `${k}（${isLive ? "实时拉取" : "缓存回退"}）：${v.toLocaleString()} 条原始记录`;
    s.innerHTML = `<span class="src-chip-dot"></span><span>${esc(SOURCE_LABELS[k] || k)}</span><b>${v.toLocaleString()}</b>`;
    foot.appendChild(s);
  }
}

function selectSingleCategory(cid) {
  state.cats.clear();
  state.cats.add(cid);
  state.page = 1;
  state.dirty = true;
  render();
  $("explorer").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---- Spotlight 风向标 ----
function renderSpotlight() {
  if (!state.data) return;
  const ps = state.data.plugins;
  let picks = [];
  if (state.spotTab === "top") {
    const official = ps.find((p) => p.official);
    const topStars = [...ps]
      .filter((p) => !p.official)
      .sort((a, b) => (b.stars || -1) - (a.stars || -1))
      .slice(0, official ? 3 : 4);
    picks = official ? [official, ...topStars] : topStars;
  } else if (state.spotTab === "npm") {
    picks = ps
      .filter((p) => p.npm)
      .sort((a, b) => (b.stars || -1) - (a.stars || -1))
      .slice(0, 4);
  } else {
    picks = ps
      .filter((p) => (p.stars || 0) >= 200 && p._ts > 0)
      .sort((a, b) => b._ts - a._ts || (b.stars || 0) - (a.stars || 0))
      .slice(0, 4);
  }

  const wrap = $("spotlight-grid");
  wrap.innerHTML = "";
  picks.forEach((p, idx) => {
    const el = document.createElement("article");
    el.className = "spot-card";
    const [owner, name] = splitId(p);
    const href = `https://github.com/${p.id}`;
    const cat = state.taxMap.get(p.category);
    const badge = p.official
      ? '<span class="badge official">官方</span>'
      : `<span class="spot-rank">#${idx + 1}</span>`;
    const npmAction = p.npm
      ? `<button type="button" class="copy-btn" data-copy="dsh plugin add ${esc(p.npm)}">${ICON_COPY}<span>复制安装</span></button>`
      : `<span class="push">${p.pushed_at ? rel(p.pushed_at) : ""}</span>`;
    el.innerHTML = `
      <div class="spot-top">
        ${badge}
        <span class="cat cat-${esc(p.category)}">${esc(cat ? cat.zh : p.category)}</span>
        <span class="star" title="${(p.stars || 0).toLocaleString()} Stars">★ ${fmtStars(p.stars)}</span>
      </div>
      <a class="spot-name" href="${esc(href)}" target="_blank" rel="noopener"><span class="owner-slug">${esc(owner)}/</span>${esc(name)}</a>
      <p class="spot-desc">${esc(p.description || "暂无描述")}</p>
      <div class="spot-foot">
        ${npmAction}
        <span class="src-count">${p._srcCount} 源</span>
      </div>`;
    el.addEventListener("click", (e) => {
      const copyTarget = e.target.closest("[data-copy]");
      if (copyTarget) {
        e.stopPropagation();
        copyText(copyTarget.dataset.copy, copyTarget);
        return;
      }
      if (e.target.closest("a")) return;
      openModal(p);
    });
    wrap.appendChild(el);
  });
}

// ---- 分类 Chips ----
function renderCats() {
  const wrap = $("cats");
  wrap.innerHTML = "";
  const count = {};
  if (state.summary && state.summary.cat_counts) {
    Object.assign(count, state.summary.cat_counts);
  } else {
    for (const p of state.data.plugins) count[p.category] = (count[p.category] || 0) + 1;
  }

  const totalAll = state.summary ? state.summary.total : state.data.plugins.length;
  const allBtn = document.createElement("button");
  allBtn.type = "button";
  allBtn.className = "cat-chip cat-chip-all";
  allBtn.dataset.id = "__all__";
  allBtn.innerHTML = `<span>全部</span><i>${totalAll.toLocaleString()}</i>`;
  allBtn.onclick = () => {
    state.cats.clear();
    state.page = 1;
    state.dirty = true;
    render();
  };
  wrap.appendChild(allBtn);

  const order = [...state.data.taxonomy].sort((a, b) => (count[b.id] || 0) - (count[a.id] || 0));
  for (const c of order) {
    const n = count[c.id] || 0;
    const b = document.createElement("button");
    b.type = "button";
    b.className = "cat-chip";
    b.dataset.id = c.id;
    const dotColor = CAT_COLORS[c.id] || "#64748b";
    b.innerHTML = `<span class="cat-chip-dot" style="background:${dotColor}"></span><span>${esc(c.zh)}</span><i>${n.toLocaleString()}</i>`;
    b.onclick = () => {
      state.cats.has(c.id) ? state.cats.delete(c.id) : state.cats.add(c.id);
      state.page = 1;
      state.dirty = true;
      render();
    };
    wrap.appendChild(b);
  }
  updateCats();
}

function updateCats() {
  document.querySelectorAll(".cat-chip").forEach((b) => {
    const id = b.dataset.id;
    if (id === "__all__") {
      b.classList.toggle("on", state.cats.size === 0);
    } else {
      b.classList.toggle("on", state.cats.has(id));
    }
  });
}

// ---- 筛选与排序 ----
function computeList() {
  const q = state.query.trim().toLowerCase();
  // 中英文相邻时沿用空格分词逻辑，例如 AI作品、AI 作品。
  const words = q ? q.replace(/([a-z])([\u3400-\u9fff])/g, "$1 $2")
    .replace(/([\u3400-\u9fff])([a-z])/g, "$1 $2").split(/\s+/).filter(Boolean) : [];
  const recentCutoff = state.anchorTs - 7 * 86400000;

  const list = state.data.plugins.filter((p) => {
    if (state.cats.size && !state.cats.has(p.category)) return false;
    if (state.onlyNpm && !p.npm) return false;
    if (state.onlyMulti && p._srcCount < 2) return false;
    if (state.onlyRecent && p._ts < recentCutoff) return false;
    if (words.length) {
      for (let i = 0; i < words.length; i++) {
        if (!p._hay.includes(words[i])) return false;
      }
    }
    return true;
  });

  const s = state.sort;
  list.sort((a, b) => {
    if (s === "name") return a.name.localeCompare(b.name);
    if (s === "pushed") return b._ts - a._ts || (b.stars || -1) - (a.stars || -1);
    if (s === "sources") return b._srcCount - a._srcCount || (b.stars || -1) - (a.stars || -1);
    // stars
    if (a.stars == null && b.stars == null) return a.name.localeCompare(b.name);
    if (a.stars == null) return 1;
    if (b.stars == null) return -1;
    return b.stars - a.stars;
  });

  state.cachedList = list;
  state.dirty = false;
}

function hasActiveFilters() {
  return Boolean(state.query.trim() || state.cats.size || state.onlyNpm || state.onlyMulti || state.onlyRecent);
}

function renderActiveFilters() {
  const wrap = $("active-filters");
  wrap.innerHTML = "";
  if (!hasActiveFilters()) return;
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "clear-all-btn";
  btn.textContent = "清空所有筛选";
  btn.onclick = resetAllFilters;
  wrap.appendChild(btn);
}

function resetAllFilters() {
  state.query = "";
  $("search").value = "";
  $("search-clear").hidden = true;
  state.cats.clear();
  state.onlyNpm = false;
  state.onlyMulti = false;
  state.onlyRecent = false;
  updateQuickToggleUI();
  state.page = 1;
  state.dirty = true;
  render();
}

function updateQuickToggleUI() {
  const bind = [
    ["filter-npm", state.onlyNpm],
    ["filter-multi", state.onlyMulti],
    ["filter-recent", state.onlyRecent],
  ];
  for (const [id, on] of bind) {
    const el = $(id);
    el.classList.toggle("on", on);
    el.setAttribute("aria-pressed", String(on));
  }
}

// ---- 主渲染 ----
function render() {
  if (!state.data) return;
  updateCats();
  renderActiveFilters();

  // 搜索或筛选时隐藏顶部风向标，直达结果
  $("spotlight-section").classList.toggle("is-hidden", hasActiveFilters());

  if (state.dirty) computeList();
  const list = state.cachedList;
  const total = list.length;
  const pages = Math.max(1, Math.ceil(total / state.size));
  if (state.page > pages) state.page = pages;
  const slice = list.slice((state.page - 1) * state.size, state.page * state.size);

  const suffix = state.isPartial ? "（已加载热门首片，全量同步中…）" : "";
  $("result-count").innerHTML = `共找到 <strong>${total.toLocaleString()}</strong> 个插件 · 第 ${state.page} / ${pages.toLocaleString()} 页${suffix}`;

  const grid = $("grid");
  grid.innerHTML = "";
  if (!slice.length) {
    grid.innerHTML = `
      <div class="empty">
        <h3>没有找到匹配的插件</h3>
        <p>可以尝试缩短关键词、减少筛选条件，或浏览其他分类。</p>
        <button type="button" class="empty-reset" id="empty-reset-btn">重置全部筛选</button>
      </div>`;
    const rb = $("empty-reset-btn");
    if (rb) rb.onclick = resetAllFilters;
  } else {
    const frag = document.createDocumentFragment();
    for (const p of slice) frag.appendChild(renderCard(p));
    grid.appendChild(frag);
  }
  renderPager(pages);
}

function renderCard(p) {
  const el = document.createElement("article");
  el.className = "card";
  el.dataset.id = p.id;
  const [owner, name] = splitId(p);
  const href = `https://github.com/${p.id}`;
  const cat = state.taxMap.get(p.category);

  const badges = [];
  if (p.official) badges.push('<span class="badge official">官方</span>');
  if (p.archived) badges.push('<span class="badge arch">已归档</span>');
  if (p.fork) badges.push('<span class="badge fork">Fork</span>');

  const langHtml = p.language
    ? `<span class="lang"><i class="lang-dot" style="background:${LANG_COLORS[p.language] || "#889ab8"}"></i>${esc(p.language)}</span>`
    : "";

  const pushHtml = p.pushed_at ? relBadge(p.pushed_at) : "";

  // 精选最多 4 个清晰标签，过滤冗余的 cat: 前缀与主分类重复项
  const cleanTags = (p.tags || [])
    .filter((t) => !t.startsWith("cat:"))
    .slice(0, 4);
  const tagsHtml = cleanTags.length
    ? `<div class="tags">${cleanTags.map((t) => `<button type="button" class="tag" data-tag="${esc(t)}">#${esc(t)}</button>`).join("")}</div>`
    : "";

  const cmd = p.npm ? `dsh plugin add ${p.npm}` : "";
  const footLeft = p.npm
    ? `<div class="cmd-chip">
         <code title="${esc(cmd)}">${esc(cmd)}</code>
         <button type="button" class="copy-btn" data-copy="${esc(cmd)}" title="复制安装命令">${ICON_COPY}<span>复制</span></button>
       </div>`
    : `<a class="repo-link" href="${esc(href)}" target="_blank" rel="noopener">查看仓库 ↗</a>`;

  const srcTitle = (p.sources || []).map((s) => SOURCE_LABELS[s] || s).join("、");
  el.innerHTML = `
    <div class="card-top">
      <a class="name-link" href="${esc(href)}" target="_blank" rel="noopener" title="${esc(p.id)}">
        <span class="owner-slug">${esc(owner)}/</span><span class="repo-name">${esc(name)}</span>
      </a>
      <span class="star" title="${p.stars != null ? p.stars.toLocaleString() + " Stars" : "暂无 Star 数据"}">★ ${fmtStars(p.stars)}</span>
    </div>
    <div class="meta">
      <span class="cat cat-${esc(p.category)}">${esc(cat ? cat.zh : p.category)}</span>
      ${badges.join("")}${langHtml}${pushHtml}
    </div>
    <p class="desc">${esc(p.description || "暂无描述")}</p>
    ${tagsHtml}
    <div class="card-foot">
      ${footLeft}
      <div class="foot-right">
        <span class="src-count" title="收录来源：${esc(srcTitle)}">${p._srcCount} 源</span>
        <button type="button" class="detail-btn" data-detail="1">详情</button>
      </div>
    </div>`;
  return el;
}

// ---- 分页（含页码省略与快速跳转） ----
function renderPager(pages) {
  const pg = $("pager");
  pg.innerHTML = "";
  if (pages <= 1) return;

  const go = (n) => {
    const target = Math.max(1, Math.min(pages, n));
    if (target === state.page) return;
    state.page = target;
    render();
    $("explorer").scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const addBtn = (label, target, opts = {}) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    if (opts.current) b.className = "current";
    b.disabled = Boolean(opts.disabled);
    if (!opts.disabled && !opts.current) b.onclick = () => go(target);
    pg.appendChild(b);
  };

  addBtn("‹ 上一页", state.page - 1, { disabled: state.page <= 1 });

  const nums = buildPageRange(state.page, pages);
  for (const item of nums) {
    if (item === "…") {
      const span = document.createElement("span");
      span.className = "pager-ellipsis";
      span.textContent = "…";
      pg.appendChild(span);
    } else {
      addBtn(String(item), item, { current: item === state.page });
    }
  }

  addBtn("下一页 ›", state.page + 1, { disabled: state.page >= pages });

  if (pages > 7) {
    const jump = document.createElement("form");
    jump.className = "pager-jump";
    jump.innerHTML = `<span>跳至</span><input type="number" min="1" max="${pages}" value="${state.page}" aria-label="跳转页码"><span>页</span>`;
    jump.onsubmit = (e) => {
      e.preventDefault();
      const val = parseInt(jump.querySelector("input").value, 10);
      if (Number.isFinite(val)) go(val);
    };
    pg.appendChild(jump);
  }
}

function buildPageRange(cur, total) {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  const out = [1];
  const left = Math.max(2, cur - 1);
  const right = Math.min(total - 1, cur + 1);
  if (left > 2) out.push("…");
  for (let i = left; i <= right; i++) out.push(i);
  if (right < total - 1) out.push("…");
  out.push(total);
  return out;
}

// ---- 详情弹窗 ----
function openModal(p) {
  const [owner, name] = splitId(p);
  const href = `https://github.com/${p.id}`;
  const cloneCmd = `git clone https://github.com/${p.id}.git`;
  const npmCmd = p.npm ? `dsh plugin add ${p.npm}` : null;

  $("modal-owner").textContent = owner;
  $("modal-title").textContent = name;

  const allCats = Array.from(new Set([p.category, ...(p.categories || [])])).filter(Boolean);
  const catsHtml = allCats
    .map((cid) => {
      const t = state.taxMap.get(cid);
      return `<button type="button" class="cat cat-${esc(cid)}" data-modal-cat="${esc(cid)}" style="border:none;cursor:pointer">${esc(t ? t.zh : cid)}</button>`;
    })
    .join("");

  const allTopics = Array.from(new Set([
    ...(p.topics || []),
    ...(p.tags || []).filter((t) => !t.startsWith("cat:")),
  ])).slice(0, 18);

  const sourcesHtml = (p.sources || [])
    .map((s) => `<span class="src-chip"><span class="src-chip-dot"></span>${esc(SOURCE_LABELS[s] || s)}</span>`)
    .join("");

  $("modal-body").innerHTML = `
    <div class="modal-stats">
      <div class="modal-stat"><span>GitHub Stars</span><b style="color:var(--star)">★ ${p.stars != null ? p.stars.toLocaleString() : "–"}</b></div>
      <div class="modal-stat"><span>主要语言</span><b>${esc(p.language || "未标注")}</b></div>
      <div class="modal-stat"><span>最近推送</span><b>${p.pushed_at ? esc(p.pushed_at.slice(0, 10)) : "未知"}</b></div>
    </div>
    <div>
      <p class="modal-desc">${esc(p.description || "该插件暂未提供描述，请前往 GitHub 仓库查看 README。")}</p>
    </div>
    ${npmCmd ? `
      <div>
        <div class="modal-block-title">一键安装命令</div>
        <div class="modal-cmd-row">
          <code>${esc(npmCmd)}</code>
          <button type="button" class="copy-btn" data-copy="${esc(npmCmd)}">${ICON_COPY}<span>复制</span></button>
        </div>
      </div>` : ""}
    <div>
      <div class="modal-block-title">克隆仓库源码</div>
      <div class="modal-cmd-row">
        <code>${esc(cloneCmd)}</code>
        <button type="button" class="copy-btn" data-copy="${esc(cloneCmd)}">${ICON_COPY}<span>复制</span></button>
      </div>
    </div>
    <div>
      <div class="modal-block-title">所属分类（点击筛选）</div>
      <div class="meta">${catsHtml}</div>
    </div>
    ${allTopics.length ? `
      <div>
        <div class="modal-block-title">相关主题与标签（点击检索）</div>
        <div class="tags">${allTopics.map((t) => `<button type="button" class="tag" data-modal-tag="${esc(t)}">#${esc(t)}</button>`).join("")}</div>
      </div>` : ""}
    <div>
      <div class="modal-block-title">聚合收录来源（共 ${p._srcCount} 个）</div>
      <div class="source-list">${sourcesHtml}</div>
    </div>
    <div class="modal-actions">
      <a class="btn-primary" href="${esc(href)}" target="_blank" rel="noopener">前往 GitHub 仓库 ↗</a>
    </div>`;

  $("detail-modal").hidden = false;
  document.body.style.overflow = "hidden";
}

function closeModal() {
  $("detail-modal").hidden = true;
  if (!$("dsh-guide-modal") || $("dsh-guide-modal").hidden) {
    document.body.style.overflow = "";
  }
}

function openGuideModal() {
  const m = $("dsh-guide-modal");
  if (!m) return;
  m.hidden = false;
  document.body.style.overflow = "hidden";
}

function closeGuideModal() {
  const m = $("dsh-guide-modal");
  if (!m) return;
  m.hidden = true;
  if ($("detail-modal").hidden) {
    document.body.style.overflow = "";
  }
}

// ---- 工具函数 ----
function splitId(p) {
  const id = p.id || "";
  const idx = id.indexOf("/");
  if (idx > 0) return [id.slice(0, idx), id.slice(idx + 1)];
  return [p.owner || "", p.name || id];
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

function fmtStars(n) {
  if (n == null) return "–";
  if (n >= 10000) return `${(n / 1000).toFixed(1)}k`;
  return n.toLocaleString();
}

function fmtCompact(n) {
  if (n >= 10000) return `${(n / 10000).toFixed(1)}w`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}

function fmtTimeShort(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mi = String(d.getMinutes()).padStart(2, "0");
  return `${mm}-${dd} ${hh}:${mi}`;
}

function rel(iso) {
  const diff = state.anchorTs - new Date(iso).getTime();
  const d = Math.floor(diff / 86400000);
  if (d <= 0) return "今天更新";
  if (d < 30) return `${d} 天前`;
  if (d < 365) return `${Math.floor(d / 30)} 个月前`;
  return `${Math.floor(d / 365)} 年前`;
}

function relBadge(iso) {
  const diff = state.anchorTs - new Date(iso).getTime();
  const d = Math.floor(diff / 86400000);
  const txt = rel(iso);
  const cls = d <= 1 ? "push push-fresh" : "push";
  return `<span class="${cls}" title="最后推送：${esc(iso.slice(0, 10))}">${esc(txt)}</span>`;
}

function applySearchQuery(q, scroll) {
  state.query = q;
  $("search").value = q;
  $("search-clear").hidden = !q;
  state.page = 1;
  state.dirty = true;
  render();
  if (scroll) $("explorer").scrollIntoView({ behavior: "smooth", block: "start" });
}

// ---- 事件绑定 ----
let searchTimer = null;
const searchInput = $("search");
const searchClear = $("search-clear");

searchInput.addEventListener("input", (e) => {
  const v = e.target.value;
  searchClear.hidden = !v;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    state.query = v;
    state.page = 1;
    state.dirty = true;
    render();
  }, 160);
});

searchClear.addEventListener("click", () => {
  applySearchQuery("", false);
  searchInput.focus();
});

document.querySelectorAll(".hot-tag").forEach((btn) => {
  btn.addEventListener("click", () => applySearchQuery(btn.dataset.q, true));
});

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    state.spotTab = btn.dataset.tab;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      const on = b === btn;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", String(on));
    });
    renderSpotlight();
  });
});

$("filter-npm").addEventListener("click", () => {
  state.onlyNpm = !state.onlyNpm;
  updateQuickToggleUI();
  state.page = 1;
  state.dirty = true;
  render();
});

$("filter-multi").addEventListener("click", () => {
  state.onlyMulti = !state.onlyMulti;
  updateQuickToggleUI();
  state.page = 1;
  state.dirty = true;
  render();
});

$("filter-recent").addEventListener("click", () => {
  state.onlyRecent = !state.onlyRecent;
  updateQuickToggleUI();
  state.page = 1;
  state.dirty = true;
  render();
});

$("sort").addEventListener("change", (e) => {
  state.sort = e.target.value;
  state.page = 1;
  state.dirty = true;
  render();
});

$("size").addEventListener("change", (e) => {
  state.size = +e.target.value;
  state.page = 1;
  render();
});

document.querySelectorAll(".view-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    applyView(btn.dataset.view);
    try { localStorage.setItem("dsh-view", state.view); } catch (e) { /* ignore */ }
  });
});

// 卡片区事件委托（复制命令 / 点标签检索 / 打开详情）
$("grid").addEventListener("click", (e) => {
  const copyBtn = e.target.closest("[data-copy]");
  if (copyBtn) {
    e.stopPropagation();
    copyText(copyBtn.dataset.copy, copyBtn);
    return;
  }
  const tagBtn = e.target.closest("[data-tag]");
  if (tagBtn) {
    e.stopPropagation();
    applySearchQuery(tagBtn.dataset.tag, false);
    return;
  }
  const detailBtn = e.target.closest("[data-detail]");
  if (detailBtn) {
    const cardEl = detailBtn.closest(".card");
    const p = cardEl && state.pluginsById.get(cardEl.dataset.id);
    if (p) openModal(p);
  }
});

// Modal 事件委托
$("modal-close").addEventListener("click", closeModal);
$("detail-modal").addEventListener("click", (e) => {
  if (e.target === $("detail-modal")) {
    closeModal();
    return;
  }
  const copyBtn = e.target.closest("[data-copy]");
  if (copyBtn) {
    copyText(copyBtn.dataset.copy, copyBtn);
    return;
  }
  const catBtn = e.target.closest("[data-modal-cat]");
  if (catBtn) {
    closeModal();
    selectSingleCategory(catBtn.dataset.modalCat);
    return;
  }
  const tagBtn = e.target.closest("[data-modal-tag]");
  if (tagBtn) {
    closeModal();
    applySearchQuery(tagBtn.dataset.modalTag, true);
  }
});

// 键盘快捷键：/ 聚焦搜索，Esc 关闭弹窗或清空焦点
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if ($("dsh-guide-modal") && !$("dsh-guide-modal").hidden) {
      closeGuideModal();
    } else if (!$("detail-modal").hidden) {
      closeModal();
    } else if (document.activeElement === searchInput) {
      searchInput.blur();
    }
    return;
  }
  if (e.key === "/" && !e.metaKey && !e.ctrlKey && !e.altKey) {
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
      e.preventDefault();
      searchInput.focus();
      searchInput.select();
    }
  }
});

// 返回顶部按钮
const backTop = $("back-top");
window.addEventListener("scroll", () => {
  backTop.classList.toggle("visible", window.scrollY > 480);
}, { passive: true });
backTop.addEventListener("click", () => {
  window.scrollTo({ top: 0, behavior: "smooth" });
});

// 生态推荐位：单次收起（刷新恢复）+ 轻量外链点击统计（不计入页面 PV）
(function initInfraStrip() {
  const strip = $("infra-strip");
  if (strip) {
    const closeBtn = strip.querySelector("[data-infra-close]");
    if (closeBtn) {
      closeBtn.addEventListener("click", () => {
        strip.hidden = true;
      });
    }
  }
  const guideClose = $("guide-modal-close");
  if (guideClose) guideClose.addEventListener("click", closeGuideModal);
  const guideModal = $("dsh-guide-modal");
  if (guideModal) {
    guideModal.addEventListener("click", (e) => {
      if (e.target === guideModal) closeGuideModal();
    });
  }
  document.addEventListener("click", (e) => {
    const openGuide = e.target.closest("[data-open-dsh-guide]");
    if (openGuide) {
      openGuideModal();
      return;
    }
    const feedCopy = e.target.closest("[data-copy-feed]");
    if (feedCopy) {
      const url = feedCopy.dataset.copyFeed || "https://dsh-plugin-hub.cn/index.json";
      copyText(url, feedCopy);
      showToast("已复制索引地址，可在 DSH「插件 → 发现 → 添加索引源」粘贴");
      return;
    }
    const a = e.target.closest("a[data-track]");
    if (!a) return;
    try {
      navigator.sendBeacon("/api/t?p=" + encodeURIComponent(a.dataset.track) + "&r=" + encodeURIComponent(location.href));
    } catch (err) { /* ignore */ }
  });
})();

init();
