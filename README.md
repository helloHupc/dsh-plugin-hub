# DSH 插件聚合站

全网 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) (dsh) 插件聚合检测站:
多数据源自动汇总 → 自己的逻辑去重/分类/排序 → 静态页检索,每小时刷新。

线上地址:https://dsh-plugin-hub.cn

## 在 DeepSeek Harness「发现」中订阅本索引

在 DeepSeek Harness 打开 **插件 → 发现 → 添加索引源**，填入以下任一地址即可直接浏览、筛选并一键安装本索引中的插件：

- **JSON 索引地址（推荐，国内 EdgeOne 边缘加速）**：`https://dsh-plugin-hub.cn/index.json`
- **Git 仓库地址**：`https://github.com/helloHupc/dsh-plugin-hub`（默认读取根目录 `index.json`）

## 数据源(8 个)

| 来源 | 说明 | 规模(实测) |
|---|---|---|
| GitHub `dsh-plugin` topic 搜索 API | 实时,最新 pushed_at/stars | 1000(API 封顶) |
| dshworks/awesome-dsh-plugins | 主数据,含 npm/验证状态 | 2757 |
| kejixiaoliang/awesome-dsh-plugins | 中文分类增强 | 365 |
| ZASENJC/dsh-plugins-store | catalog.json,自动分类验证 | 826 |
| awesome-dsh-plugin/awesome-dsh-plugin | 精选 README | 617 |
| 0xsline/awesome-deepseek-harness | 生态补充 README | 302 |

实测合并去重后 **~3700+** 条,无重复 id,未分类率 ~8%(分类词表可持续迭代)。

## 本地使用

```bash
# 跑一次完整 ETL(实时拉取)
python3 scripts/aggregate.py

# 只用本地缓存调试
python3 scripts/aggregate.py --offline

# 本地预览站点
node scripts/prepare_site_data.js
cd site && python3 -m http.server 8000
# 打开 http://localhost:8000
```

## 目录结构

```
├── docs/PROJECT_PLAN.md     # 方案文档
├── scripts/aggregate.py     # ETL:拉取+合并+去重+自分类
├── data/plugins.json        # 合并产物(每小时刷新)
├── data/raw/                # 各源缓存(失败回退)
├── site/                    # 静态前端(index.html / app.js / style.css)
└── .github/workflows/refresh.yml  # 每小时 cron
```

## 自动刷新

GitHub Actions `refresh-data` workflow:
- `cron: 0 * * * *` 每小时整点 + 手动 `workflow_dispatch`
- 跑 ETL → 数据有变化才 commit + push(不刷空提交)
- 失败时 GitHub 原生邮件通知仓库操作者,零第三方依赖

## 社区

- [Linux.do](https://linux.do) — **学AI，上L站**

## 基础设施与支持

本站静态分发与边缘统计运行于腾讯云 EdgeOne。如需稳定的轻量云服务器或 AI 办公协同方案，可参考以下腾讯云产品活动：

- **[腾讯云 · Lighthouse 轻量应用服务器助力业务出海](https://cloud.tencent.com/act/cps/redirect?redirect=5333&cps_key=073ea99cc0e2374f1e138404469c95e3&from=console)** — 适合 24h 托管 DSH 插件、MCP Server 与跨境业务部署
- **[腾讯云 · WorkBuddy 全场景 AI 办公工作台](https://cloud.tencent.com/act/cps/redirect?redirect=6871&cps_key=073ea99cc0e2374f1e138404469c95e3&from=console)** — 团队旗舰版低至 198 元/月，全场景 AI 协同提效

## 安全提示

⚠️ 安装第三方插件 = 以你的权限在本机运行第三方代码。本聚合站只做索引与分类,**不做安全审查**;
安装前请自行审阅源码,陌生插件请在无密钥环境试用。

## License

MIT
