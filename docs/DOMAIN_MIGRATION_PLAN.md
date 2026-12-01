# 域名切换方案：dsh-plugin-hub.hupc.site → dsh-plugin-hub.cn

> 目标：把主站完全切换到 **https://dsh-plugin-hub.cn/**，旧域名保留 301 跳转，SEO 权重和外部链接平滑过渡。
>
> 适用项目：腾讯云 EdgeOne Makers 项目 `dsh-plugin-hub`（ProjectId: `makers-tund5rgfervp`）

---

## 0. 现状核查（2026-12-01 实测）

| 检查项 | 实测结果 | 判断 |
|---|---|---|
| 新域名 DNS | `dsh-plugin-hub.cn` → CNAME `dsh-plugin-hub.cn.pages.dnsoe6.com.` → `123.6.40.77` | 已接入 EdgeOne Makers |
| 新域名 HTTP | `http://dsh-plugin-hub.cn/` 返回 200，`Server: edgeone makers` | 已可访问 |
| 新域名 HTTPS | `https://dsh-plugin-hub.cn/` 返回的是 `*.cdn.myqcloud.com` 默认证书，域名不匹配 | **不可用，必须先在控制台申请证书** |
| 旧域名 DNS | `dsh-plugin-hub.hupc.site` → A `218.57.18.78 / .80 / .81` | 不是 Makers 的 CNAME 链路 |
| 旧域名响应头 | `Server: ESA`、`EagleId`、`acw_tc`、`via: ens-cache...` | 判断为阿里云 ESA（边缘安全加速）层 |
| 旧域名内容 | 与新域名页面内容一致；`/api/t` 也返回 204 | 旧域名当前回源到同一 Makers 站点 |
| 页面 canonical | 两个域名目前都返回 `<link rel="canonical" href="https://dsh-plugin-hub.hupc.site/">` | **代码还没切换，必须先改代码再 301** |

结论：

1. 新域名已经能打开，但 **HTTPS 证书还没配**，现在只能用 HTTP，不能作为正式主域名。
2. 旧域名不是直接解析到 EdgeOne Makers，而是中间隔了一层阿里云 ESA；旧域名的 301 要在这一层做（或者把旧域名迁到 Makers 后用 middleware 做）。
3. 代码里的 canonical / OG / JSON-LD / sitemap / robots 仍指向旧域名，必须一起改掉。

---

## 1. 切换目标

| 项目 | 目标值 |
|---|---|
| 正式主域名 | `https://dsh-plugin-hub.cn/`（建议统一用 HTTPS，不用 `http://`） |
| canonical / og:url / JSON-LD | `https://dsh-plugin-hub.cn/` |
| sitemap / robots | `https://dsh-plugin-hub.cn/sitemap.xml` |
| 旧域名 | 保留至少 3–6 个月，`301` 到新域名，保留原路径和 query |
| 新域名 HTTP | `301` 到 `https://dsh-plugin-hub.cn/` |
| 搜索引擎 | 百度、Google、Bing 都提交新站点和新 sitemap；旧域名用 301 传递权重 |
| 旧域名下线 | 观察 3–6 个月后再解绑/删除，不要现在删 |

> 为什么不建议用 `http://dsh-plugin-hub.cn/` 作为 canonical：HTTP 不安全，搜索引擎和浏览器都会降权；EdgeOne Makers 免费证书支持自动申请和续签，没有理由不用 HTTPS。配好证书后，HTTP 统一 301 到 HTTPS。

---

## 2. 总体顺序（很重要）

```text
① 新域名配好 HTTPS 证书
        ↓
② 发布代码：canonical/sitemap/robots 改为新域名（此时旧域名仍正常）
        ↓
③ 验证新域名（页面、证书、资源、API）
        ↓
④ 开启新域名「强制 HTTPS」
        ↓
⑤ 旧域名全量 301 → 新域名
        ↓
⑥ 提交搜索引擎 + 更新外部链接
        ↓
⑦ 观察 3–6 个月，旧域名继续 301，最后再下线
```

**不要反过来做**：如果先开旧域名 301、后改 canonical，会形成“新域名 canonical 指向旧域名、旧域名又 301 回新域名”的信号冲突，搜索引擎会困惑。必须先把新域名的 canonical 部署好，再做旧域名 301。

---

## 3. 操作步骤

### Phase 0：准备（切换前 1 天）

1. **确认备案**
   - `.cn` 域名在国内节点加速必须完成工信部 ICP 备案。
   - 如果项目加速区域是「中国大陆可用区」或「全球可用区（含中国大陆）」，未备案域名无法添加/生效。
   - 在腾讯云控制台确认域名已备案、且与当前腾讯云账号关联。

2. **确认新域名绑定关系**
   - 打开 [EdgeOne Makers 控制台](https://console.cloud.tencent.com/edgeone/makers)
   - 进入项目 `dsh-plugin-hub` → 左侧 **域名管理**
   - 确认 `dsh-plugin-hub.cn` 存在，且：
     - 域名状态：已生效
     - CNAME：已配置
     - 关联环境：**生产环境（Production）**
   - 如果还没绑定：点 **添加自定义域名** → 输入 `dsh-plugin-hub.cn` → 按弹窗做归属权验证 → 到 DNSPod 添加 CNAME → 再回来确认状态。

3. **降低 TTL（可选，便于回滚）**
   - 新域名 DNSPod 记录 TTL 已经是 600 秒，可接受。
   - 如果之后要改旧域名 DNS，先把旧域名 TTL 调到 300 秒，等旧 TTL 过期再改。

4. **备份当前状态**
   ```bash
   cd /Users/hupc/AgentTest/dsh-plugin-hub
   git fetch origin
   git status
   git tag pre-domain-switch-$(date +%Y%m%d)
   ```
   - 记录当前线上部署 ID / 部署时间，方便回滚。
   - 保存当前 `site/index.html`、`robots.txt`、`sitemap.xml` 的线上版本（可选）。

---

### Phase 1：给新域名配 HTTPS（必须先做）

当前实测 `https://dsh-plugin-hub.cn/` 返回的是 `*.cdn.myqcloud.com` 的默认证书，浏览器会报证书不匹配，必须申请域名自己的证书。

1. 进入 [EdgeOne Makers 控制台](https://console.cloud.tencent.com/edgeone/makers)
2. 选择项目 `dsh-plugin-hub` → 左侧 **域名管理**
3. 找到 `dsh-plugin-hub.cn`，在 **HTTPS** 列点击 **配置**
4. 在「边缘 HTTPS 证书」卡片点击 **配置**
5. 配置方式选择 **申请免费证书**
6. 验证方式选择 **自动验证**（推荐）
7. 点击 **保存**
8. 保持 `dsh-plugin-hub.cn` 的 CNAME 解析不变：
   - **不要**使用分线路/分区域解析
   - 确保 CNAME 在 1 小时内可被 CA 校验到
9. 等待证书状态变为「已配置 / 已部署」（通常几分钟到十几分钟，最长按平台提示）
10. 验证证书：
    ```bash
    echo | openssl s_client -connect dsh-plugin-hub.cn:443 -servername dsh-plugin-hub.cn 2>/dev/null \
      | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
    ```
    期望：`subject` 或 `subjectAltName` 包含 `dsh-plugin-hub.cn`，且 `curl -I https://dsh-plugin-hub.cn/` 不再报证书错误。

11. 开启「强制 HTTPS」：
    - 域名管理 → `dsh-plugin-hub.cn` 行 → **编辑**
    - 找到 **强制 HTTPS 访问** → 开启
    - 重定向方式选择 **301**
    - 保存并等待生效
    - 如果界面没有该选项，到「域名管理 → HTTPS → 强制 HTTPS」里设置。

12. 验证 HTTP → HTTPS：
    ```bash
    curl -sI http://dsh-plugin-hub.cn/ | sed -n '1,8p'
    ```
    期望：`HTTP/1.1 301 Moved Permanently`，`Location: https://dsh-plugin-hub.cn/...`

> 可选：同时添加 `www.dsh-plugin-hub.cn`，把它也绑定到同一个项目、配证书，然后 301 到裸域 `https://dsh-plugin-hub.cn`。如果不需要 `www`，可以跳过。

---

### Phase 2：修改代码并发布到新域名

本仓库需要改的地方已经确认只有这些（不涉及业务逻辑）：

| 文件 | 改动 |
|---|---|
| `scripts/build_site.py` | `DEFAULT_URL = "https://dsh-plugin-hub.cn"`；文件头注释同步 |
| `README.md` | 线上地址改为新域名 |
| `site/index.html` | 由 `build_site.py` 重新生成，canonical / og:url / og:image / JSON-LD 全部新域名 |
| `site/robots.txt` | Sitemap 指向新域名 |
| `site/sitemap.xml` | `<loc>` 指向新域名 |

执行：

```bash
cd /Users/hupc/AgentTest/dsh-plugin-hub

# 1. 确认默认地址已改
grep -n "DEFAULT_URL" scripts/build_site.py
# 期望：DEFAULT_URL = "https://dsh-plugin-hub.cn"

# 2. 重新生成静态 SEO 文件
python3 scripts/build_site.py

# 3. 确认仓库里没有旧域名残留（数据文件里的第三方仓库名除外）
grep -R "dsh-plugin-hub.hupc.site" site scripts README.md || echo "OK: 无旧域名引用"

# 4. 检查生成结果
grep -o '<link rel="canonical"[^>]*>' site/index.html
grep -o '<meta property="og:url"[^>]*>' site/index.html
cat site/robots.txt
cat site/sitemap.xml

# 5. 提交
git add scripts/build_site.py README.md site/index.html site/robots.txt site/sitemap.xml
git commit -m "chore: switch canonical domain to dsh-plugin-hub.cn"

# 6. 推送到 GitHub
git push origin main
```

> 如果不在 `main` 上直接改，可以新建 `chore/domain-switch-dsh-plugin-hub-cn` 分支，提 PR 合并后再触发部署。

**部署方式（二选一）：**

- **方式 A（推荐）：GitHub Actions 手动触发**
  1. 打开 GitHub 仓库 → Actions → `refresh-data`
  2. 点 **Run workflow** → 选择 `main` → Run
  3. 该 workflow 的 `workflow_dispatch` 会强制走部署步骤（`deploy=true`），并执行 `edgeone makers deploy -n dsh-plugin-hub -e production`
  4. 提前确认仓库 Secrets 里已配置 `EDGEONE_PAGES_API_TOKEN`；如果没配，workflow 会跳过 Deploy 步骤但显示成功，需要先补上 Secret

- **方式 B：本地 CLI 部署**
  ```bash
  cd /Users/hupc/AgentTest/dsh-plugin-hub
  EDGEONE_PAGES_API_TOKEN="你的 CI Token" \
  EDGEONE_PAGES_API_REGION=china \
  edgeone makers deploy -n dsh-plugin-hub -e production
  ```
  Token 不要提交到仓库；本地已登录时也可以省略 token。

**部署后立即验证（新域名）：**

```bash
curl -sS https://dsh-plugin-hub.cn/ | grep -o '<link rel="canonical"[^>]*>'
# 期望：<link rel="canonical" href="https://dsh-plugin-hub.cn/">

curl -sS https://dsh-plugin-hub.cn/robots.txt
# 期望最后一行：Sitemap: https://dsh-plugin-hub.cn/sitemap.xml

curl -sS https://dsh-plugin-hub.cn/sitemap.xml | head -5
# 期望 <loc>https://dsh-plugin-hub.cn/</loc>
```

> 注意：EdgeOne 有缓存，部署后可能需要等 1–2 分钟或刷新缓存；用 `curl -H 'Cache-Control: no-cache'` 看源站结果。

---

### Phase 3：旧域名 301 到新域名

#### 先判断旧域名到底在哪一层

- 旧域名 DNS 是 A 记录 `218.57.18.78/80/81`，响应头有 `Server: ESA`、`EagleId`、`acw_tc`、`ens-cache`，这是**阿里云 ESA**的典型特征。
- 如果你的旧域名确实是在阿里云 ESA 控制台管理的，按 **方案 A**。
- 如果打开 EdgeOne Makers 域名管理，发现 `dsh-plugin-hub.hupc.site` 也在这个项目的域名列表里，按 **方案 B**。

#### 方案 A：旧域名在阿里云 ESA（推荐，改动最小）

目标：`http(s)://dsh-plugin-hub.hupc.site/任意路径?参数` → `301 https://dsh-plugin-hub.cn/任意路径?参数`

1. 登录阿里云 ESA 控制台 → **站点管理**
2. 选择 `hupc.site` 对应站点
3. 左侧导航找到 **规则** → **重定向规则**（不同版本可能叫「请求重定向」）
4. 点击 **新增规则**
5. 规则名称：`old-domain-to-dsh-plugin-hub-cn`
6. 匹配条件：
   - 匹配类型选 **主机名 / Host**
   - 运算符：**等于**
   - 值：`dsh-plugin-hub.hupc.site`
   - 如果 `www.dsh-plugin-hub.hupc.site` 也在用，再加一条同样的规则或使用通配匹配
7. 重定向类型：
   - 选 **动态**
   - 目标 URL 表达式（保留路径和参数）：
     ```text
     concat("https://dsh-plugin-hub.cn", http.request.uri)
     ```
     如果控制台只支持 `path`，用：
     ```text
     concat("https://dsh-plugin-hub.cn", http.request.uri.path)
     ```
     但要用实际请求确认 query 是否保留；能保留 query 最好。
   - 状态码：**301**
8. 保存并发布
9. 如果 ESA 有缓存，刷新/清除旧域名的缓存
10. 验证：
    ```bash
    curl -sI 'http://dsh-plugin-hub.hupc.site/' | sed -n '1,10p'
    # 期望：301，Location: https://dsh-plugin-hub.cn/

    curl -sI 'https://dsh-plugin-hub.hupc.site/some/path?a=1' | sed -n '1,10p'
    # 期望：301，Location: https://dsh-plugin-hub.cn/some/path?a=1
    ```

> 旧域名现在还有效的 `*.hupc.site` 证书和 ESA 配置先不要动；等新域名稳定运行 7 天后再考虑清理。

#### 方案 B：旧域名也在 EdgeOne Makers 项目里

如果 `dsh-plugin-hub.hupc.site` 已作为自定义域名绑定在同一个 Makers 项目：

1. 在项目根目录新增 `middleware.js`：
   ```js
   // 301: 旧域名 → 新域名（保留路径和 query）
   export function middleware(context) {
     const { request, next, redirect } = context;
     const url = new URL(request.url);
     const host = url.hostname.toLowerCase();

     if (host === "dsh-plugin-hub.hupc.site" || host === "www.dsh-plugin-hub.hupc.site") {
       return redirect(`https://dsh-plugin-hub.cn${url.pathname}${url.search}`, 301);
     }
     return next();
   }
   ```

2. 确认旧域名在 Makers 域名管理里关联到 **生产环境**，并配好对应证书。
3. 部署后测试：
   ```bash
   curl -sI 'https://dsh-plugin-hub.hupc.site/test?x=1' | sed -n '1,10p'
   # 期望 301 → https://dsh-plugin-hub.cn/test?x=1
   ```
4. 如果旧域名原本不在 Makers，而是想从阿里云 ESA 迁到 Makers：
   - 在 Makers 添加旧域名并拿 CNAME 目标
   - 到 DNSPod/原 DNS 把旧域名 A 记录改成 CNAME
   - 申请旧域名证书
   - 部署带 middleware 的版本
   - 旧域名验证通过后再停掉阿里云 ESA

> 方案 B 适合“只想保留 EdgeOne 一个平台”的情况；如果阿里云 ESA 目前给旧域名做国内加速且效果可以，方案 A 更稳妥。

#### 如果旧域名还有别的前置层

如果实际不是在阿里云 ESA，而是在 Nginx / 其他 CDN / 其他云平台：

- 在对应平台加一条 **301 重定向规则**，匹配 Host = `dsh-plugin-hub.hupc.site`，目标 = `https://dsh-plugin-hub.cn` + 原路径 + 原 query。
- 不要在 DNS 里直接把旧域名 CNAME 到新域名：这不会产生 301，且可能造成证书/回源/缓存问题。

---

### Phase 4：搜索引擎与外部链接

#### 百度搜索资源平台

1. 打开 [百度搜索资源平台](https://ziyuan.baidu.com/) → 用户中心 → 站点管理 → **添加网站**
2. 添加 `https://dsh-plugin-hub.cn`
3. 验证方式：
   - DNS 验证（推荐）：在 DNSPod 加一条 TXT/CNAME 记录
   - 或 HTML 标签验证：把百度给的新 `<meta name="baidu-site-verification" ...>` 替换 `site/index.template.html` 里的旧值，重新构建部署
4. 提交 sitemap：`https://dsh-plugin-hub.cn/sitemap.xml`
5. 如果平台有 **站点改版** 工具：提交旧域名 → 新域名，说明是 301 永久改版
6. 用「抓取诊断」检查新域名首页能否正常抓取
7. 观察旧域名 301 是否被百度识别（通常需要几天到几周）

#### Google Search Console

1. 添加 **网域资源（Domain property）**：`dsh-plugin-hub.cn`
2. 按提示在 DNSPod 添加 DNS TXT 记录验证
3. 提交 sitemap：`https://dsh-plugin-hub.cn/sitemap.xml`
4. 等旧域名 301 生效后，在旧资源里使用 **地址更改（Change of address）** 指向新域名
5. 用 URL 检查工具确认新首页可抓取、canonical 指向自身

#### Bing Webmaster Tools

1. 添加 `https://dsh-plugin-hub.cn`
2. 验证站点（DNS 或 HTML meta）
3. 提交 sitemap
4. 如果使用 `msvalidate.01` meta，注意该 token 是站点级的；新域名可能需要新的 token，替换 `site/index.template.html` 后重新构建部署

#### GitHub / 外部链接

- GitHub 仓库 `helloHupc/dsh-plugin-hub` → Settings → **Homepage** 改为 `https://dsh-plugin-hub.cn`
- README 已改（本仓库已完成）
- 之前发过的文章、社交平台、QQ 群公告、友链等，逐步替换为新域名
- 旧域名在外部平台可以保留，但最好改成新域名，减少后续 301 依赖

---

## 4. 验收清单

切换完成后逐项检查：

```bash
# 1. DNS
dig +short dsh-plugin-hub.cn
# 期望：dsh-plugin-hub.cn.pages.dnsoe6.com. 以及对应 A 记录

# 2. HTTPS 证书与状态
curl -sI https://dsh-plugin-hub.cn/ | sed -n '1,10p'
# 期望：HTTP/2 200，无证书错误

# 3. HTTP → HTTPS
curl -sI http://dsh-plugin-hub.cn/ | sed -n '1,8p'
# 期望：301 Location: https://dsh-plugin-hub.cn/...

# 4. canonical
curl -sS https://dsh-plugin-hub.cn/ | grep -o '<link rel="canonical"[^>]*>'
# 期望：https://dsh-plugin-hub.cn/

# 5. robots / sitemap
curl -sS https://dsh-plugin-hub.cn/robots.txt
curl -sS https://dsh-plugin-hub.cn/sitemap.xml | head -5

# 6. 关键资源
for p in /app.js /style.css /data/plugins.json /logo.png /favicon.png; do
  echo -n "$p "
  curl -s -o /dev/null -w '%{http_code}\n' "https://dsh-plugin-hub.cn$p"
done
# 期望全部 200

# 7. 旧域名 301（路径 + 参数）
curl -sI 'https://dsh-plugin-hub.hupc.site/abc?x=1' | sed -n '1,10p'
# 期望 301 → https://dsh-plugin-hub.cn/abc?x=1

# 8. API / 统计
curl -s -o /dev/null -w '%{http_code}\n' 'https://dsh-plugin-hub.cn/api/stats'       # 未带 key 期望 403
curl -s -o /dev/null -w '%{http_code}\n' 'https://dsh-plugin-hub.cn/api/t?p=/x'      # 期望 204
```

浏览器人工检查：

- [ ] 手机 4G/5G 与 Wi-Fi 都能打开
- [ ] 地址栏是绿色锁 / 无证书警告
- [ ] 搜索、分类、排序、分页都正常
- [ ] 主题切换（浅色/深色）正常
- [ ] 分享卡片（微信/QQ/Twitter）预览标题和图片正常
- [ ] 控制台无 mixed content 报错
- [ ] `https://dsh-plugin-hub.cn/data/plugins.json` 返回最新数据

---

## 5. 回滚方案

### 情况 1：还没做旧域名 301，只是新域名有问题

最简单：旧域名继续当主站，代码回滚 + 重新部署即可。

```bash
cd /Users/hupc/AgentTest/dsh-plugin-hub

# 找到切换前的提交
git log --oneline -5

# 回滚切换提交
git revert <切换提交的 SHA>
git push origin main
```

然后在 EdgeOne 或 GitHub Actions 重新部署；旧域名不受影响。

### 情况 2：已经做了旧域名 301，新域名出问题

1. 立即到阿里云 ESA / 旧域名所在平台 **暂停或删除 301 规则**
2. 旧域名会恢复为原来的回源/代理方式（前提：旧域名 DNS、证书、ESA 配置没有删）
3. 新域名修好后，再重新开启 301
4. 如果旧域名已经迁到 Makers，用控制台把旧域名重新关联生产环境/恢复旧解析

### 回滚注意事项

- **不要删旧域名**，至少保留 3–6 个月。
- **不要删旧域名证书和 DNS 记录**，否则回滚没有办法立刻恢复。
- 301 规则可以临时改成 302（观察期），确认稳定后再改回 301；301 会被浏览器和搜索引擎缓存，回滚成本更高。
- 先在新域名上做完整验证，再开启旧域名 301。

---

## 6. 时间表建议

| 时间 | 动作 |
|---|---|
| T-1 天 | 确认备案、域名绑定、申请新域名免费证书；备份 Git/部署信息 |
| T 日 上午 | 部署新 canonical 代码到新域名；验证 `https://dsh-plugin-hub.cn/` 全项通过 |
| T 日 下午 | 开启新域名强制 HTTPS；旧域名 301 先设为 302 观察 1–2 小时 |
| T 日 晚上 | 确认 302 无异常后改为 301；提交百度/Google/Bing sitemap |
| T+1 天 | 检查搜索引擎抓取、证书状态、访问统计；更新 GitHub Homepage 和外部链接 |
| T+7 天 | 检查 301 覆盖率、404 日志、排名变化；确认新域名稳定 |
| T+90～180 天 | 旧域名继续 301；确认无流量/无外链依赖后，再解绑旧域名、停用阿里云 ESA |

---

## 7. 风险与注意事项

1. **HTTPS 证书（已完成）**：2026-12-01 已配置 TrustAsia DV 证书（CN=dsh-plugin-hub.cn，有效期至 2027-02-28），HTTP 已 301 到 HTTPS；后续注意证书自动续签状态。
2. **ICP 备案**：`.cn` 域名在腾讯云国内节点使用需要备案；如果还没备案，先走备案流程，否则自定义域名无法正常使用国内加速。
3. **不要先删旧域名**：旧域名有很多历史外链和搜索引擎收录，直接删除等于丢掉这些权重。
4. **canonical 与 301 的顺序**：先让新域名 canonical 指向自己，再把旧域名 301 过来；反过来会造成信号冲突。
5. **缓存**：EdgeOne 和阿里云 ESA 都可能缓存 HTML/301，改完后要刷新缓存再验证；用 `curl -H 'Cache-Control: no-cache'` 或加随机 query 避免命中旧缓存。
6. **统计 cookie**：`dsh_stats_auth=1` 是 host-only cookie，切到新域名后需要在 `https://dsh-plugin-hub.cn/api/stats?key=...` 重新打开一次以写入新 cookie；KV 里的统计数据不受影响，`STATS_KEY` 环境变量也不需要改。
7. **sitemap 里的 lastmod**：由 `build_site.py` 自动生成，不用手改；每次数据刷新会更新。
8. **不要手动改 `.edgeone/` 下的文件**：那是 EdgeOne CLI 的构建产物/缓存，部署时会重新生成；源文件在 `site/` 和 `edge-functions/`。

---

## 8. 本次仓库已完成的改动（已提交并部署）

- `scripts/build_site.py`
  - 文件头注释默认域名改为 `dsh-plugin-hub.cn`
  - `DEFAULT_URL` 改为 `https://dsh-plugin-hub.cn`
- `README.md`
  - 线上地址改为 `https://dsh-plugin-hub.cn`
- `site/index.html`、`site/robots.txt`、`site/sitemap.xml`
  - 已通过 `python3 scripts/build_site.py` 重新生成，canonical/OG/JSON-LD/sitemap 均为新域名
- `scripts/prepare_site_data.js` + `edgeone.json`
  - 新增站点数据裁剪脚本：把 29.9MB 的全量 `data/plugins.json` 精简为 23.01MB 的 `site/data/plugins.json`，避开 EdgeOne Makers 单文件 25MB 限制
  - `edgeone.json` 的 `buildCommand` 改为 `node scripts/prepare_site_data.js`

关联提交：

| 提交 | 内容 |
|---|---|
| `9dfdfae` | `chore: switch canonical domain to dsh-plugin-hub.cn` |
| `2b3b234` | `fix: generate compact site data for EdgeOne 25MB limit` |

---

## 9. 执行记录（2026-12-01）

| 时间 | 事件 |
|---|---|
| 11:49 | 验证新域名 HTTPS：TrustAsia DV 证书，CN=dsh-plugin-hub.cn，有效期至 2027-02-28；HTTP 301 → HTTPS |
| 11:52 | 首次部署失败：`data/plugins.json` 为 29.9MB，超过 EdgeOne Makers 单文件 25MB 限制 |
| 11:53 | 新增 `scripts/prepare_site_data.js`，生成 23.01MB 的站点数据 |
| 11:54 | 重新部署成功，Deployment ID：`dpcnkh27ften` |
| 11:55 | 验证新域名：canonical、og:url、robots、sitemap 均为 `https://dsh-plugin-hub.cn/`；`/data/plugins.json` 返回 39,887 条数据 |
| 待办 | 旧域名 301（阿里云 ESA 重定向规则）、百度/Google/Bing 提交、观察 3–6 个月后收尾 |

---

## 参考文档

- [EdgeOne Makers 自定义域名](https://cloud.tencent.com/document/product/1552/127404)
- [EdgeOne Makers 域名管理概览](https://pages.edgeone.ai/zh/document/domain-overview)
- [EdgeOne Makers 申请免费证书](https://pages.edgeone.ai/document/apply-for-free-certificate)
- [EdgeOne Makers HTTPS 配置（含强制 HTTPS）](https://cloud.tencent.com/document/product/1552/127406)
- [EdgeOne Makers edgeone.json（redirects 等）](https://cloud.tencent.com/document/product/1552/127389)
- [阿里云 ESA 重定向规则](https://www.alibabacloud.com/help/zh/edge-security-acceleration/esa/user-guide/redirection-rules)
- [阿里云 ESA 请求重定向](https://help.aliyun.com/zh/edge-security-acceleration/esa/user-guide/request-redirects)
