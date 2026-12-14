// 埋点接口:GET/POST /api/t?p=/path&r=document.referrer
// 记录:每日 PV / UV(IP 哈希,24h 去重)、外部来源域名 Top、页面路径 Top、国家/地区 Top
// 数据存 KV(变量名 my_kv,控制台绑定)。KV 未绑定时静默失败,不影响主站。

const SELF_HOSTS = new Set([
  "dsh-plugin-hub.cn",
  "www.dsh-plugin-hub.cn",
  "dsh-plugin-hub.hupc.site",
]);

function isSelfHost(host, reqHost) {
  if (!host) return false;
  if (host === reqHost || SELF_HOSTS.has(host)) return true;
  if (host.endsWith(".edgeone.cool") || host.endsWith(".edgeone.run")) return true;
  return false;
}

export async function onRequest(context) {
  try {
    const { request, waitUntil } = context;
    const url = new URL(request.url);
    const p = (url.searchParams.get("p") || "/").slice(0, 120);
    const reqHost = url.hostname.toLowerCase();

    // 优先使用前端显式上报的 document.referrer(?r=...)，避免被 sendBeacon 自身的 HTTP Referer 覆盖成站内域名
    let refHost = "";
    const hasRefParam = url.searchParams.has("r");
    if (hasRefParam) {
      const r = (url.searchParams.get("r") || "").trim();
      if (!r) {
        refHost = "(direct)";
      } else {
        try {
          const h = new URL(r).hostname.toLowerCase().slice(0, 80);
          if (h && !isSelfHost(h, reqHost)) {
            refHost = h;
          }
        } catch (e) {}
      }
    } else {
      const ref = request.headers.get("referer") || "";
      try {
        const h = new URL(ref).hostname.toLowerCase().slice(0, 80);
        if (h && !isSelfHost(h, reqHost)) {
          refHost = h;
        }
      } catch (e) {}
    }

    const ua = (request.headers.get("user-agent") || "").slice(0, 200);
    const ip =
      (request.eo && request.eo.clientIp) ||
      request.headers.get("cf-connecting-ip") ||
      (request.headers.get("x-forwarded-for") || "").split(",")[0] ||
      "unknown";
    let geo = "ZZ";
    try {
      if (request.eo && request.eo.geo && request.eo.geo.countryCodeAlpha2) {
        geo = request.eo.geo.countryCodeAlpha2.slice(0, 2);
      }
    } catch (e) {}

    waitUntil(record({ p, refHost, geo, ip, ua }));
    return new Response(null, { status: 204 });
  } catch (e) {
    return new Response(null, { status: 204 });
  }
}

async function record({ p, refHost, geo, ip, ua }) {
  try {
    if (typeof my_kv === "undefined") return;
    const now = new Date();
    const day = now.toISOString().slice(0, 10);
    const key = "stats:" + day;

    const isOutbound = p.startsWith("/out/");
    let seen = true;
    if (!isOutbound) {
      // IP + UA 哈希(24h 窗口去重 → UV)
      let h = 0;
      const s = ip + "|" + ua;
      for (let i = 0; i < s.length; i++) {
        h = (h * 31 + s.charCodeAt(i)) | 0;
      }
      const hkey = "uv:" + day + ":" + (h >>> 0).toString(36);
      seen = (await my_kv.get(hkey)) !== null;
      if (!seen) {
        await my_kv.put(hkey, "1");
      }
    }

    // 读当日聚合 JSON,更新后写回
    let st = {};
    try {
      st = JSON.parse((await my_kv.get(key)) || "{}");
    } catch (e) {
      st = {};
    }
    st.refs = st.refs || {};
    st.pgs = st.pgs || {};
    st.geos = st.geos || {};
    if (!isOutbound) {
      st.pv = (st.pv || 0) + 1;
      if (!seen) st.uv = (st.uv || 0) + 1;
      if (refHost && Object.keys(st.refs).length < 200) {
        st.refs[refHost] = (st.refs[refHost] || 0) + 1;
      }
      st.geos[geo] = (st.geos[geo] || 0) + 1;
    }
    if (p && Object.keys(st.pgs).length < 300) {
      st.pgs[p] = (st.pgs[p] || 0) + 1;
    }
    await my_kv.put(key, JSON.stringify(st));
  } catch (e) {
    // 埋点失败静默
  }
}
