#!/usr/bin/env node
/**
 * 生成站点用的精简数据文件 site/data/plugins.json。
 *
 * 背景：data/plugins.json 是全量 ETL 产物，约 30MB，超过 EdgeOne Makers
 * 免费版单文件 25MB 限制，会导致部署失败。前端只用到部分字段，这里做一次
 * 字段裁剪，把文件降到 25MB 以下。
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
const OUT = path.join(OUT_DIR, "plugins.json");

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
  return out;
});

const payload = {
  meta: data.meta,
  taxonomy: data.taxonomy,
  plugins,
};

fs.mkdirSync(OUT_DIR, { recursive: true });
fs.writeFileSync(OUT, JSON.stringify(payload), "utf8");

const bytes = fs.statSync(OUT).size;
const mb = (bytes / 1024 / 1024).toFixed(2);
console.log(`== 站点数据生成完成: ${plugins.length} 条, ${mb} MB → ${OUT}`);

const LIMIT = 25 * 1024 * 1024;
if (bytes > LIMIT) {
  console.error(`!! 输出文件 ${mb} MB 超过 EdgeOne Makers 单文件 25MB 限制`);
  process.exit(1);
}
