#!/usr/bin/env node
/**
 * 生成站点用的精简分片数据文件：
 *   site/data/manifest.json
 *   site/data/plugins-0.json, plugins-1.json, ...
 *
 * 背景：data/plugins.json 全量约 30MB+，且随生态增长持续膨胀，EdgeOne Makers
 * 免费版单文件上限为 25MB。这里先做字段裁剪，再按 Star 降序（官方置顶）按体积
 * 预算切分为 ~4MB 的分片，既永久规避单文件上限，又支持前端首片优先渲染 + 并发加载。
 *
 * 用法：
 *     node scripts/prepare_site_data.js
 */
"use strict";

const fs = require("fs");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const SRC = path.join(ROOT, "data", "plugins.json");
const OUT_DIR = path.join(ROOT, "site", "data");

// 与 site/app.js 实际使用的字段保持一致；不要随意删字段
const KEEP = [
  "id",
  "owner",
  "name",
  "description",
  "stars",
  "pushed_at",
  "language",
  "topics",
  "tags",
  "npm",
  "official",
  "archived",
  "fork",
  "sources",
  "categories",
  "category",
];

const DESCRIPTION_LIMIT = 200;
const TARGET_CHUNK_BYTES = 4 * 1024 * 1024; // 每片目标 ~4MB
const HARD_FILE_LIMIT = 20 * 1024 * 1024;   // 单文件硬上限 20MB（远低于 EdgeOne 25MB）

const data = JSON.parse(fs.readFileSync(SRC, "utf8"));

const plugins = data.plugins.map((p) => {
  const out = {};
  for (const key of KEEP) {
    if (p[key] !== undefined) out[key] = p[key];
  }
  // 页面最多展示 140 字，保留 200 字兼顾搜索
  if (typeof out.description === "string") {
    out.description = out.description.slice(0, DESCRIPTION_LIMIT);
  }
  // 搜索仅补充展示文案中缺少的译文，复用相同长度上限。
  for (const field of ["description_zh", "description_en"]) {
    if (typeof p[field] !== "string") continue;
    const extra = p[field].slice(0, DESCRIPTION_LIMIT);
    if (extra && !(out.description || "").includes(extra) && extra !== out.description_zh) {
      out[field] = extra;
    }
  }
  if (Array.isArray(p.search_keywords)) {
    const descriptions = [out.description, out.description_zh, out.description_en].join(" ").toLowerCase();
    const extra = p.search_keywords.filter((word) => !descriptions.includes(word.toLowerCase()));
    if (extra.length) out.search_keywords = extra;
  }
  return out;
});

// 按官方优先 + Star 降序排列，保证 plugins-0.json 包含最核心热门插件，首片即可交互
plugins.sort((a, b) => {
  if (!!a.official !== !!b.official) return a.official ? -1 : 1;
  if (a.stars == null && b.stars == null) return String(a.name || "").localeCompare(String(b.name || ""));
  if (a.stars == null) return 1;
  if (b.stars == null) return -1;
  if (b.stars !== a.stars) return b.stars - a.stars;
  return String(a.name || "").localeCompare(String(b.name || ""));
});

// 预计算全量统计摘要写入 manifest.json，首屏 1KB 即可准确展示统计与分类数
const catCounts = {};
let npmCount = 0;
let multiCount = 0;
for (const p of plugins) {
  const cid = p.category || "uncategorized";
  catCounts[cid] = (catCounts[cid] || 0) + 1;
  if (p.npm) npmCount += 1;
  if (Array.isArray(p.sources) && p.sources.length >= 2) multiCount += 1;
}

fs.mkdirSync(OUT_DIR, { recursive: true });

// 清理旧的数据文件（包括旧版单文件 plugins.json 及多余历史分片），避免部署残留
for (const name of fs.readdirSync(OUT_DIR)) {
  if (name === "plugins.json" || name === "manifest.json" || /^plugins-\d+\.json$/.test(name)) {
    fs.unlinkSync(path.join(OUT_DIR, name));
  }
}

// 按字节预算分片
const chunks = [];
let bucket = [];
let bucketBytes = 2; // "[]"

function flushBucket() {
  if (!bucket.length) return;
  const idx = chunks.length;
  const file = `plugins-${idx}.json`;
  const payload = "[" + bucket.join(",") + "]";
  const bytes = Buffer.byteLength(payload, "utf8");
  if (bytes > HARD_FILE_LIMIT) {
    console.error(`!! 分片 ${file} (${(bytes / 1024 / 1024).toFixed(2)} MB) 超过单文件限制`);
    process.exit(1);
  }
  fs.writeFileSync(path.join(OUT_DIR, file), payload, "utf8");
  chunks.push({ file, count: bucket.length, bytes });
  bucket = [];
  bucketBytes = 2;
}

for (const p of plugins) {
  const serialized = JSON.stringify(p);
  const itemBytes = Buffer.byteLength(serialized, "utf8") + (bucket.length ? 1 : 0);
  if (bucket.length > 0 && bucketBytes + itemBytes > TARGET_CHUNK_BYTES) {
    flushBucket();
  }
  bucket.push(serialized);
  bucketBytes += itemBytes;
}
flushBucket();

const manifest = {
  version: 1,
  meta: data.meta,
  taxonomy: data.taxonomy,
  summary: {
    total: plugins.length,
    npm_count: npmCount,
    multi_count: multiCount,
    cat_counts: catCounts,
  },
  chunks,
};

const manifestPath = path.join(OUT_DIR, "manifest.json");
const manifestStr = JSON.stringify(manifest);
fs.writeFileSync(manifestPath, manifestStr, "utf8");

const totalBytes = chunks.reduce((s, c) => s + c.bytes, 0) + Buffer.byteLength(manifestStr, "utf8");
const maxBytes = chunks.reduce((m, c) => Math.max(m, c.bytes), 0);
const fmtMB = (b) => (b / 1024 / 1024).toFixed(2);
console.log(
  `== 站点分片数据生成完成: ${plugins.length} 条 → ${chunks.length} 个分片, 总计 ${fmtMB(totalBytes)} MB, 最大单分片 ${fmtMB(maxBytes)} MB → ${OUT_DIR}`
);
