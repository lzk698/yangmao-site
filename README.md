# 薅羊毛信息站（独立网站版）

综合版薅羊毛信息站，纯静态网站，浏览器直接打开，不依赖任何 App。
六个频道（真福利精选、购物好价、AI额度、游戏限免、银行话费、软件会员）
加省钱日报和优惠码区，零服务器成本，可部署到 GitHub Pages 或 Cloudflare Pages。

## 核心口径

- **双轴分类**：类目 × 获取方式（直接免费 / 有条件 / 抽奖 / 试用 / 推广 / 付费），
  真福利精选只收官方源已核实的直接免费或可领取福利，抽奖、试用、推广不混入。
- **每条可溯源**：来源、收录时间、价格口径（标价 → 到手价、是否需凑单/会员）、
  比较基准、核验状态（已核实 / 待核实）全部标清。
- **今日精选过五道闸**：门槛 → 12 小时新鲜度 → 同款合并 → 打分排序 →
  最多 3 条、单类目最多 2 条，并写明入选理由。没有过闸条目就如实显示空，不凑数。
- **绝不编造**价格、优惠码、截止时间；不知道就写未知。优惠码逐项核对
  过期时间、最低消费、排除商品、地区限制，四项至少三项有据才标已核验。
- **抓取失败如实标**：信息源目录显示每源上次成功 / 被拦状态，
  不把抓取失败说成「今日无好价」。
- **全程只读**：不下单、不领券、不登录、不带 cookie，只给原文链接。

## 项目结构

```
yangmao-site/
├── index.html                  # 页面骨架
├── assets/
│   ├── style.css               # 样式（移动端友好）
│   └── app.js                  # 读取 data/deals.json 渲染，零依赖
├── data/
│   └── deals.json              # 数据（由脚本生成，定时刷新提交）
├── scripts/
│   ├── fetch_deals.py          # 抓取脚本，只用 Python 标准库
│   └── config.json             # 可配置 RSS 源 + 来源入口卡片
├── .github/workflows/
│   ├── refresh.yml             # 每 6 小时抓数据、提交、部署 Pages
│   └── pages.yml               # push 到 main 时部署 Pages
├── wrangler.toml               # Cloudflare Pages 配置（可选）
├── _headers                    # Cloudflare Pages 缓存/安全头
├── LICENSE                     # MIT
└── README.md
```

## 信息源

| 信息源 | 方式 | 核验口径 |
| --- | --- | --- |
| Epic Games Store 免费游戏 | 官方公开接口直连 | 已核实；未开领的标「即将开领」，不进真福利精选 |
| GamerPower | 公开接口直连（游戏优先，礼包钥匙限量） | 聚合线报，待核实，领取前到目标商店确认 |
| V2EX 优惠信息节点 | 公开接口直连，按关键词分到 AI/银行/软件/购物 | 社区线报，待核实，行动前读回复确认未失效 |
| RSS（可选） | `scripts/config.json` 里配置，默认关闭 | 待核实 |
| 什么值得买 / 慢慢买 / 爱Q生活网 / LINUX DO | 无可靠公开接口，只放来源入口卡片 | 不抓取、不伪造具体优惠，点开自己核对 |

同款跨源自动去重合并（如同一款游戏同时出现在 Epic 和 GamerPower 会合成一条，
保留已核实来源并列出全部来源链接）；过期条目自动清理。

## 本地预览

```bash
cd yangmao-site
python3 scripts/fetch_deals.py        # 抓一轮真实数据，生成 data/deals.json
python3 -m http.server 8000           # 起静态服务器
# 浏览器打开 http://localhost:8000
```

不要直接双击 `index.html`，浏览器会拦本地 JSON 读取，页面会提示加载失败。

## 部署到 GitHub Pages

1. 在 GitHub 新建一个仓库（公开或私有均可，Pages 免费额度以 GitHub 当前政策为准）。
2. 把本目录推上去：

   ```bash
   cd yangmao-site
   git init -b main
   git add .
   git commit -m "feat: 薅羊毛信息站"
   git remote add origin https://github.com/<你的用户名>/<仓库名>.git
   git push -u origin main
   ```

3. 仓库 **Settings → Pages → Build and deployment → Source** 选 **GitHub Actions**。
4. 等 Actions 里的 `Deploy to GitHub Pages` 跑完，网址形如
   `https://<你的用户名>.github.io/<仓库名>/`。
5. 之后 `refresh.yml` 每 6 小时自动抓数据、提交 `data/deals.json` 并重新部署，
   不需要任何密钥（用仓库自带的 `GITHUB_TOKEN`，工作流已声明所需权限）。

注意：定时工作流只在默认分支上运行；仓库长期无活动时 GitHub 可能暂停定时任务，
在 Actions 页手动跑一次 `Refresh deals and deploy` 即可恢复。

## 部署到 Cloudflare Pages

二选一：

- **控制台连接 Git（推荐）**：Cloudflare 控制台 → Workers & Pages → Create →
  Pages → Connect to Git，选本仓库；Framework preset 选 **None**，
  Build command 留空，Build output directory 填 `/`（根目录），保存部署。
  之后每次 push（包括定时刷新提交的数据）都会自动重新部署。
- **Wrangler 手动部署**：

  ```bash
  npx wrangler pages deploy . --project-name yangmao-site
  ```

  这种方式不会自动跟随数据刷新提交更新，需要自动更新请用连接 Git 的方式，
  并保留 GitHub Actions 定时刷新来更新 `data/deals.json`。

`_headers` 已配置 `data/deals.json` 不缓存、静态资源缓存一天。

## 数据刷新机制

- GitHub Actions `refresh.yml` 每 6 小时（UTC 01/07/13/19 点，
  约北京时间 09/15/21/03 点）运行 `scripts/fetch_deals.py`。
- 脚本只用 Python 标准库，抓公开免登录接口，做去重合并、过期清理、
  来源状态记录和今日精选五道闸，写回 `data/deals.json` 并提交。
- 全部源都失败时脚本以非零退出让 CI 显眼报错，但 `deals.json`
  仍会如实落盘记录失败状态，不会伪造数据。
- 想加自己的源：编辑 `scripts/config.json` 的 `rss_feeds`
  （填 URL、类目、获取方式，把 `enabled` 改为 `true`），
  或往 `entry_cards` 加来源入口卡片。

## 个性化（浏览器本地）

关注词、屏蔽词、价格上限、收藏都保存在浏览器 localStorage，改完立刻生效，
不上传任何服务器。屏蔽词命中的条目直接隐藏；关注词命中的排前面并标 ★；
价格上限只过滤有明确人民币价格的条目。

## License

MIT，见 [LICENSE](LICENSE)。聚合内容版权归各信息源与商家所有，
本站只做链接与摘要，行动前请以原文和官方页面为准。
