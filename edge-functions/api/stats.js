// 私有统计报表:GET /api/stats?key=你的密钥[&days=30][&format=json]
// 密钥来自环境变量 STATS_KEY(控制台 项目设置→环境变量,或 edgeone makers env set)。
// 不要公开此 URL。

export async function onRequestGet(context) {
  const { request, env } = context;
  const url = new URL(request.url);
  const key = env.STATS_KEY;
  const cookies = (request.headers.get("cookie") || "").split(";").map((c) => c.trim());
  const authed = cookies.includes("dsh_stats_auth=1");
  const keyOk = key && url.searchParams.get("key") === key;
  if (!authed && !keyOk) {
    return new Response("Forbidden", { status: 403 });
  }

  const setCookie = keyOk && !authed
    ? { "Set-Cookie": "dsh_stats_auth=1; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax; Secure" }
    : {};

  try {
    if (typeof my_kv === "undefined") {
      return renderHtml({
        title: "DSH 插件聚合站 · 访问统计",
        days: 30,
        kvMissing: true,
        series: [],
        extraHeaders: setCookie,
      });
    }

    const rawDays = parseInt(url.searchParams.get("days") || "30", 10);
    const days = Number.isFinite(rawDays) ? Math.min(30, Math.max(1, rawDays)) : 30;
    const fetchDays = Math.max(days, 2); // 至少拉取今日与昨日用于对比

    const now = new Date();
    const dates = [];
    for (let i = fetchDays - 1; i >= 0; i--) {
      const d = new Date(now.getTime() - i * 86400000);
      dates.push(d.toISOString().slice(0, 10));
    }

    const rawValues = await Promise.all(
      dates.map((day) => my_kv.get("stats:" + day).catch(() => null))
    );

    const parse = (s) => {
      try {
        return JSON.parse(s || "{}");
      } catch (e) {
        return {};
      }
    };

    const fullSeries = dates.map((day, idx) => {
      const st = parse(rawValues[idx]);
      return {
        day,
        pv: Number(st.pv) || 0,
        uv: Number(st.uv) || 0,
        refs: st.refs || {},
        pgs: st.pgs || {},
        geos: st.geos || {},
      };
    });

    const series = fullSeries.slice(fullSeries.length - days);
    const today = fullSeries[fullSeries.length - 1];
    const yesterday = fullSeries[fullSeries.length - 2] || { day: "", pv: 0, uv: 0, refs: {}, pgs: {}, geos: {} };

    if (url.searchParams.get("format") === "json") {
      const summary = summarize(series);
      return new Response(
        JSON.stringify({ days, generated_at: now.toISOString(), today, yesterday, summary, series }, null, 2),
        {
          headers: Object.assign(
            { "content-type": "application/json; charset=UTF-8", "x-robots-tag": "noindex" },
            setCookie
          ),
        }
      );
    }

    return renderHtml({
      title: "DSH 插件聚合站 · 访问统计",
      days,
      kvMissing: false,
      nowIso: now.toISOString(),
      today,
      yesterday,
      series,
      extraHeaders: setCookie,
    });
  } catch (e) {
    return new Response("Error: " + e.message, { status: 500 });
  }
}

function summarize(series) {
  let totalPv = 0;
  let totalUv = 0;
  let activeDays = 0;
  let peak = { day: "-", pv: 0, uv: 0 };
  const refs = {};
  const pgs = {};
  const geos = {};

  for (const item of series) {
    totalPv += item.pv;
    totalUv += item.uv;
    if (item.pv > 0) activeDays += 1;
    if (item.pv > peak.pv) peak = { day: item.day, pv: item.pv, uv: item.uv };
    mergeCounts(refs, item.refs);
    mergeCounts(pgs, item.pgs);
    mergeCounts(geos, item.geos);
  }

  return {
    totalPv,
    totalUv,
    activeDays,
    avgPv: activeDays > 0 ? Math.round(totalPv / activeDays) : 0,
    avgUv: activeDays > 0 ? Math.round(totalUv / activeDays) : 0,
    peak,
    refs,
    pgs,
    geos,
  };
}

function mergeCounts(target, source) {
  if (!source) return;
  for (const [k, v] of Object.entries(source)) {
    const n = Number(v) || 0;
    if (n > 0) target[k] = (target[k] || 0) + n;
  }
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

function fmtNum(n) {
  return (Number(n) || 0).toLocaleString("en-US");
}

function topN(map, n) {
  return Object.entries(map || {})
    .sort((a, b) => b[1] - a[1])
    .slice(0, n);
}

function renderRankCard(title, map, limit = 10) {
  const list = topN(map, limit);
  const maxVal = list.length ? list[0][1] : 1;
  const rows = list.length
    ? list.map(([k, v]) => {
        const pct = Math.max(4, Math.round((v / maxVal) * 100));
        return `<div class="rank-row">
          <div class="rank-bar" style="width:${pct}%"></div>
          <span class="rank-key" title="${esc(k)}">${esc(k)}</span>
          <span class="rank-val">${fmtNum(v)}</span>
        </div>`;
      }).join("")
    : '<div class="empty">暂无数据</div>';

  return `<section class="panel">
    <div class="panel-head"><h3>${esc(title)}</h3><span class="panel-sub">Top ${limit}</span></div>
    <div class="rank-list">${rows}</div>
  </section>`;
}

function renderTrendChart(series, days) {
  const maxPv = Math.max(1, ...series.map((d) => d.pv));
  const step = days <= 10 ? 1 : days <= 16 ? 2 : 5;
  const bars = series.map((d, idx) => {
    const pvPct = d.pv > 0 ? Math.max(3, Math.round((d.pv / maxPv) * 100)) : 0;
    const uvPct = d.uv > 0 ? Math.max(2, Math.round((d.uv / maxPv) * 100)) : 0;
    const showLabel = idx === 0 || idx === series.length - 1 || idx % step === 0;
    const shortDate = d.day.slice(5);
    const tip = `${d.day} · PV ${fmtNum(d.pv)} / UV ${fmtNum(d.uv)}`;
    return `<div class="bar-col" title="${esc(tip)}">
      <div class="bar-stage">
        <div class="bar-pv" style="height:${pvPct}%"></div>
        <div class="bar-uv" style="height:${uvPct}%"></div>
      </div>
      <span class="bar-label">${showLabel ? esc(shortDate) : ""}</span>
    </div>`;
  }).join("");

  return `<section class="panel chart-panel">
    <div class="panel-head">
      <div>
        <h3>近 ${days} 天 PV / UV 趋势</h3>
        <span class="panel-sub">按 UTC 日期统计 · 悬停柱条查看单日数值</span>
      </div>
      <div class="legend">
        <span><i class="dot dot-pv"></i>PV</span>
        <span><i class="dot dot-uv"></i>日 UV</span>
      </div>
    </div>
    <div class="chart-wrap">${bars}</div>
  </section>`;
}

function renderDailyTable(series) {
  const rows = [...series].reverse().map((d) => {
    const topRef = topN(d.refs, 1)[0];
    const ratio = d.uv > 0 ? (d.pv / d.uv).toFixed(2) : "–";
    const refLabel = topRef ? `${topRef[0]} (${fmtNum(topRef[1])})` : "–";
    return `<tr class="${d.pv === 0 ? "row-zero" : ""}">
      <td class="mono">${esc(d.day)}</td>
      <td class="num pv-col">${fmtNum(d.pv)}</td>
      <td class="num uv-col">${fmtNum(d.uv)}</td>
      <td class="num dim">${ratio}</td>
      <td class="ref-col" title="${esc(refLabel)}">${esc(refLabel)}</td>
    </tr>`;
  }).join("");

  return `<section class="panel">
    <div class="panel-head">
      <h3>每日访问明细</h3>
      <span class="panel-sub">倒序展示（最新在顶部）</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr><th>日期 (UTC)</th><th class="num">PV</th><th class="num">日 UV</th><th class="num">PV/UV</th><th>首要来源</th></tr>
        </thead>
        <tbody>${rows || '<tr><td colspan="5" class="empty">暂无数据</td></tr>'}</tbody>
      </table>
    </div>
  </section>`;
}

function renderHtml({ title, days, kvMissing, nowIso, today, yesterday, series, extraHeaders }) {
  const presets = [7, 14, 30];
  const switcher = presets.map((n) => (
    `<a class="tab${n === days ? " on" : ""}" href="?days=${n}">近 ${n} 天</a>`
  )).join("");

  let content = "";
  if (kvMissing) {
    content = '<section class="panel"><div class="empty">KV（my_kv）未绑定，请先在 EdgeOne 控制台绑定 KV 命名空间。</div></section>';
  } else {
    const sum = summarize(series);
    const diffPv = today.pv - yesterday.pv;
    const diffLabel = diffPv === 0 ? "与昨日持平" : (diffPv > 0 ? `较昨日 +${fmtNum(diffPv)}` : `较昨日 ${fmtNum(diffPv)}`);

    content = `
      <section class="kpi-grid">
        <div class="kpi kpi-primary">
          <span class="kpi-label">今日 PV / UV (${esc(today.day.slice(5))})</span>
          <div class="kpi-main"><b>${fmtNum(today.pv)}</b><span class="kpi-sep">/</span><em class="uv-col">${fmtNum(today.uv)}</em></div>
          <span class="kpi-sub">昨日 ${fmtNum(yesterday.pv)} / ${fmtNum(yesterday.uv)} · ${esc(diffLabel)}</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">近 ${days} 天累计 PV</span>
          <div class="kpi-main"><b>${fmtNum(sum.totalPv)}</b></div>
          <span class="kpi-sub">活跃日均 ${fmtNum(sum.avgPv)} PV（${sum.activeDays}/${days} 天有访问）</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">近 ${days} 天累计日 UV</span>
          <div class="kpi-main"><b class="uv-col">${fmtNum(sum.totalUv)}</b></div>
          <span class="kpi-sub">活跃日均 ${fmtNum(sum.avgUv)} UV（按日 24h 去重累加）</span>
        </div>
        <div class="kpi">
          <span class="kpi-label">近 ${days} 天单日峰值</span>
          <div class="kpi-main"><b class="peak-col">${fmtNum(sum.peak.pv)}</b></div>
          <span class="kpi-sub">${sum.peak.pv > 0 ? `${esc(sum.peak.day)} · UV ${fmtNum(sum.peak.uv)}` : "暂无访问峰值"}</span>
        </div>
      </section>

      ${renderTrendChart(series, days)}

      <section class="rank-grid">
        ${renderRankCard(`近 ${days} 天来源域名`, sum.refs, 10)}
        ${renderRankCard(`近 ${days} 天访问路径`, sum.pgs, 10)}
        ${renderRankCard(`近 ${days} 天国家/地区`, sum.geos, 10)}
      </section>

      ${renderDailyTable(series)}
    `;
  }

  const updatedText = nowIso ? nowIso.replace("T", " ").slice(0, 16) + " UTC" : "";

  return new Response(
    `<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>${esc(title)}</title>
<style>
:root{color-scheme:dark;--bg:#070c17;--panel:#10192c;--soft:#15223b;--line:rgba(148,179,232,.14);--fg:#edf3ff;--dim:#889ab8;--muted:#5c7091;--pv:#38bdf8;--uv:#2dd4bf;--peak:#fbbf24;--acc:#3b82f6}
*{box-sizing:border-box}
body{margin:0;background:radial-gradient(circle at 12% -10%,rgba(59,130,246,.22),transparent 42%),radial-gradient(circle at 88% -8%,rgba(45,212,191,.16),transparent 40%),var(--bg);color:var(--fg);font:14px/1.55 -apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",system-ui,sans-serif;min-height:100vh}
.wrap{max-width:1120px;margin:0 auto;padding:24px 18px 44px}
.top{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;margin-bottom:20px}
.title-wrap h1{margin:0;font-size:21px;font-weight:750;letter-spacing:.2px;display:flex;align-items:center;gap:10px}
.title-sub{color:var(--dim);font-size:12.5px;margin-top:3px;font-variant-numeric:tabular-nums}
.top-right{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.tabs{display:inline-flex;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:3px;gap:3px}
.tab{padding:5px 12px;border-radius:7px;font-size:12.5px;color:var(--dim);text-decoration:none;transition:all .15s}
.tab:hover{color:var(--fg)}
.tab.on{background:var(--acc);color:#fff;font-weight:600}
.home-link{padding:6px 12px;border-radius:9px;border:1px solid var(--line);background:var(--panel);color:var(--dim);text-decoration:none;font-size:12.5px}
.home-link:hover{color:var(--pv);border-color:rgba(56,189,248,.4)}

.kpi-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;display:flex;flex-direction:column;gap:6px;position:relative;overflow:hidden}
.kpi-primary::before{content:"";position:absolute;top:0;left:0;right:0;height:2px;background:linear-gradient(90deg,var(--acc),var(--pv),var(--uv))}
.kpi-label{font-size:12px;color:var(--dim)}
.kpi-main{display:flex;align-items:baseline;gap:6px;font-variant-numeric:tabular-nums}
.kpi-main b{font-size:28px;line-height:1.1;color:var(--pv);font-weight:800}
.kpi-main em{font-style:normal;font-size:22px;font-weight:700}
.kpi-sep{color:var(--muted);font-size:18px}
.kpi-sub{font-size:11.5px;color:var(--muted);font-variant-numeric:tabular-nums}
.uv-col{color:var(--uv)!important}.pv-col{color:var(--pv)!important}.peak-col{color:var(--peak)!important}

.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-bottom:16px}
.panel-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:14px}
.panel-head h3{margin:0;font-size:15px;font-weight:650}
.panel-sub{font-size:12px;color:var(--muted)}
.legend{display:flex;gap:14px;font-size:12px;color:var(--dim)}
.legend span{display:inline-flex;align-items:center;gap:6px}
.dot{width:9px;height:9px;border-radius:3px;display:inline-block}
.dot-pv{background:var(--pv)}.dot-uv{background:var(--uv)}

.chart-wrap{display:flex;align-items:flex-end;gap:4px;height:185px;padding-top:10px;border-bottom:1px solid var(--line)}
.bar-col{flex:1 1 0;min-width:0;height:100%;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:6px;cursor:default}
.bar-stage{width:100%;flex:1 1 auto;display:flex;align-items:flex-end;justify-content:center;gap:2px;padding:0 1px}
.bar-pv,.bar-uv{width:46%;max-width:12px;border-radius:3px 3px 0 0;transition:opacity .15s}
.bar-pv{background:linear-gradient(180deg,#38bdf8,#2563eb)}
.bar-uv{background:linear-gradient(180deg,#2dd4bf,#0d9488)}
.bar-col:hover .bar-pv,.bar-col:hover .bar-uv{opacity:.82}
.bar-label{font-size:10.5px;color:var(--muted);height:16px;line-height:16px;white-space:nowrap;font-variant-numeric:tabular-nums}

.rank-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin-bottom:16px}
.rank-grid .panel{margin-bottom:0}
.rank-list{display:flex;flex-direction:column;gap:7px}
.rank-row{position:relative;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:6px 10px;border-radius:8px;background:var(--soft);overflow:hidden;font-size:12.5px}
.rank-bar{position:absolute;top:0;left:0;bottom:0;background:rgba(56,189,248,.13);pointer-events:none}
.rank-key{position:relative;z-index:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--fg)}
.rank-val{position:relative;z-index:1;font-variant-numeric:tabular-nums;font-weight:600;color:var(--uv);flex:none}

.table-wrap{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--dim);font-weight:500;font-size:12px;white-space:nowrap}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.mono{font-family:ui-monospace,"SF Mono",Menlo,monospace;white-space:nowrap}
.dim{color:var(--dim)}
.ref-col{max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--dim)}
tr.row-zero td{opacity:.48}
tr:last-child td{border-bottom:none}
.empty{color:var(--muted);text-align:center;padding:24px 0;font-size:13px}

@media (max-width:960px){.kpi-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.rank-grid{grid-template-columns:1fr}}
@media (max-width:560px){.kpi-grid{grid-template-columns:1fr}.chart-wrap{height:150px}.bar-label{font-size:9.5px}}
</style></head><body>
<div class="wrap">
  <header class="top">
    <div class="title-wrap">
      <h1>🐋 ${esc(title)}</h1>
      <div class="title-sub">统计窗口：近 ${days} 天${updatedText ? ` · 生成于 ${esc(updatedText)}` : ""}</div>
    </div>
    <div class="top-right">
      <nav class="tabs" aria-label="统计周期">${switcher}</nav>
      <a class="home-link" href="/">返回主站</a>
    </div>
  </header>
  ${content}
</div>
</body></html>`,
    {
      headers: Object.assign(
        { "content-type": "text/html; charset=UTF-8", "x-robots-tag": "noindex" },
        extraHeaders || {}
      ),
    }
  );
}
