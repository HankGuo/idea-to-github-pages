# Idea to GitHub Pages

**把 AI 生成的静态网站带走，不必先发到网上试错。** 同一份小站能否放在根目录、GitHub 项目子目录、另一个更深的路径？先在副本修正路径，核对哪些页面要重测，再把确认过的文件装进一个 ZIP。

**Offline site handoff · Python 3.9+ · Standard library.** Compile literal site-root paths in a *copy*, review exactly what changed, check per-page local byte budgets, trace the pages affected by a shared asset and bundle a fingerprint-checked ZIP. No sign-in, deployment, network calls or in-place edits. Suitable for small, trusted static exports. This is not a JavaScript bundler or a browser audit.

## 已有网页：一分钟试跑

仓库自带 [半日创作社](examples/workshop) 虚构活动，含两页、样式表和图标。项目名可换；下面用 `tea`，命令在仓库根目录执行：

```bash
# 1. 原有严格模式会拒绝 /assets/... 和 /agenda/ 这类站点根路径，退出 1 是预期行为。
python3 scripts/pages.py examples/workshop --project tea

# 2. 只有确认这些地址都属于本站时，才在独立副本中改写。
python3 scripts/pages.py examples/workshop --project tea --portable --page-kib 8 --out review-01
# 查看 review-01/review.html。示例有 7 处路径改写，4 个拟公开文件。
python3 -m http.server 8080 --bind 127.0.0.1 --directory review-01/preview
```

现在访问 [本机 /tea/](http://127.0.0.1:8080/tea/)，看图标和样式，点议程到指定时间，再返回首页。按 Ctrl+C 停止预览。**先打开审阅页，逐个核对内容**，尤其是跳转意图、联系方式、图像元数据与脚本。下方指纹绑定拟打包的文件清单及项目名。

```bash
# 3. 把 64 位完整指纹粘贴到引号内。只生成本地文件，不发布。
python3 scripts/bundle.py review-01 --expect '替换为完整指纹' --out workshop.zip
```

ZIP 根目录就是 `index.html`，不套项目目录，不包含本地报告。版本不符、核对后多出文件、缺文件、同大小的内容被替换、预览目录含软链接，均拒绝生成。相同文件用固定时间戳、顺序和权限写成无压缩 ZIP，避免时间戳造成无意义变化。**指纹不是签名，也不能证明来源可信或已取得发布授权。** 不要把 ZIP 直接当 GitHub Pages 的发布流程；确认范围后再按[发布说明](references/github-pages-deploy.md)处理解压的成品。

## 下一版先看什么？

```bash
# 假设下一版静态文件已放进 site-v2/
python3 scripts/pages.py site-v2 --project tea --portable --compare review-01/manifest.json --out review-02
```

- **不要只看改了几个文件。** 修改共享样式后，清单可能只显示一个修改，但「建议重点复测」会沿 CSS、图片和其他静态依赖反查到两页。普通超链接和 JS 动态加载不计入这条依赖链。历史对照只接受同一项目成功生成的新格式清单（v2）；旧版请先重跑一次。
- **把体积增长挡在交付前。** `--page-kib N` 是可选的单页预算，按本地未压缩字节去重统计，列出最大文件；超限不输出预览。包含所有候选图片，不代表浏览器真的全部加载，不包含第三方或动态请求，不是性能实测或 Lighthouse 评分。
- **源文件不会被写回。** `--portable` 将 `/assets/a.png` 及 `/tea/assets/a.png` 看作本站同一资源，按所在层级生成 `./assets/a.png` 或 `../assets/a.png`，保留查询和片段。普通外链不改。站点若同时依赖上级域名的内容，或内部也有同名 `tea/` 目录，请先明确相对引用，不要猜路径。
- 普通 HTML 属性、常见 `srcset`、CSS `url()` 和 `@import` 属于支持范围。**不编译 JS/TS、框架、SSR、表单提交、SVG 内部引用、Web Manifest 或 SPA 路由**。脚本、表单与自动跳转有单独提示，仍需人工演练。源站本就需要构建时，优先按框架文档构建。检查与打包只处理可信本地文件，预览时网页自身可能联网。

## 还没网页：先和助手完成页面设计



### 1. 装一个 AI 助手

推荐 WorkBuddy，或者其他支持 Skill 的 Agent（Claude Code、Codex、Coze 扣子等）。

### 2. 安装这个 Skill

对助手说：

```
帮我安装 github.com/HankGuo/idea-to-github-pages 仓库里的 Skill
```

### 3. 说出你的想法

对助手说：

```
帮我做一个网页
```

助手会像朋友聊天一样问你几个问题，生成页面，先让你检查哪些内容会公开。确认目标和可见范围后，再使用 GitHub 的授权流程发布。

---

## 发布前先排查「本地能开，发出去却白屏」

**Offline project-site preflight** · Python 3.9+ · 标准库 · 不用登录。默认模拟 `https://OWNER.github.io/REPO/` 形态的纯静态项目站。以下假定当前目录有 `site/index.html`：

```bash
python3 scripts/pages.py site --project tea --json
python3 scripts/pages.py site --project tea --out review-01
# 打开 review-01/review.html。状态为 review 时再运行：
python3 -m http.server 8080 --bind 127.0.0.1 --directory review-01/preview
# 访问 http://127.0.0.1:8080/tea/
```

例如 `/logo.png` 会跳出 `/tea/`；即使开发机大小写不敏感，`Logo.png` 也不等于 `logo.png`。报告把原文件、出错引用和修复建议排在一起。原站不变，只复制入口可达的文件，清单附大小和 SHA-256；未引用的草稿不会跟着复制。报告不是安全证明，必须核对已选内容。

- 退出码 0：待检查（review），不是已上线；1：有问题（blocked），不生成预览目录；2：参数或文件错误。输出目录必须新建且在站点以外，失败后使用新目录。
- 解析 HTML、常用 CSS url/import、图片 srcset 和页面 id。链接到本地目录请以斜杠结尾。默认不允许依赖外部资源；确认后可用 `--host cdn.example.org` 仅允许该 HTTPS 域名。普通外链只列出域名，不请求。JS 动态导入等未被静态发现的资源可用 `--include app/extra.js`。两参数都可重复。
- 只适合小型手写页面。最多 500 个文件、合计 32 MiB、每个 HTML/CSS 1 MiB、10,000 个引用，最多显示 100 个问题。拒绝软链接、隐藏目录、base 标签和非白名单格式；CSS 为常用语法子集，非完整浏览器解析器。不验证脚本执行、表单、SVG 内部链接、动态依赖、外链、隐私数据或发布状态。只在可信内容上预览。
- 只准备 `review-01/preview/tea/` 内的文件，**不要公开报告、清单或原始工作目录**。下一步见[发布说明](references/github-pages-deploy.md)。
- 测试：`python3 -m unittest discover -s tests -v`。可选浏览器流程：配置 Playwright 和 Chromium 后执行 `node tests/preview.cjs` 和 `node tests/portable.cjs`（可设置 CHROMIUM 路径）。测试不连接远端、不建仓、不上线。

设计依据：[项目站根路径问题](https://github.com/orgs/community/discussions/188844)、[GitHub 大小写及入口规则](https://docs.github.com/en/pages/getting-started-with-github-pages/troubleshooting-404-errors-for-github-pages-sites)、[GitLab Pages 对相对链接和尾斜杠的说明](https://docs.gitlab.com/user/project/pages/introduction/)。以本地项目路径复现，而不是仅确认主页状态码。

## 与现有工具的分工

[GitHub 社区 #188844](https://github.com/orgs/community/discussions/188844) 有用户希望根路径资源在项目子目录下也能用，并且不改原文件。[#179417](https://github.com/orgs/community/discussions/179417) 是 AI 工具做出页面后上线白屏的例子。后者还可能是未构建或动态依赖问题，本工具不声称能修复所有白屏。

- 如果项目本身用 [Vite](https://vite.dev/guide/build)，优先配置原生 `base`；它能处理构建图中的 JavaScript 导入。本工具主打手上只有小型静态成品、不能改构建配置的场合。
- [Netlify Deploy Previews](https://docs.netlify.com/deploy/deploy-types/deploy-previews/) 适合通过在线预览链接收集团队反馈。这里只做离线、可移交的拟公开副本，不代替协作平台。
- [GoogleChrome/budget.json](https://github.com/GoogleChrome/budget.json) 描述了资源预算的做法。这里用本地依赖文件作预警，不是完整浏览器请求记录。

## 效果演示

下面是一个真实的使用案例：用户只用了几句对话，就得到了一个完整的网页和公开链接。

### 对话过程

用户对助手说「帮我做一个网页」，然后像聊天一样回答了几个问题：

![对话截图](assets/prompt-screenshot.png)

### 生成效果

从对话到上线，全程无需写任何代码：

![效果截图](assets/effect-screenshot.png)

---

## 文件说明

```
idea-to-github-pages/
├── scripts/pages.py            # 路径检查、预览与中文审阅页
├── scripts/portable.py         # 保留原始排版的路径改写
├── scripts/packet.py           # 版本指纹、资源预算、差异与影响范围
├── scripts/bundle.py           # 只打包用户核对过的本地副本
├── examples/workshop/          # 带根路径的虚构两页活动示例
├── tests/                      # Python 和浏览器验收
├── SKILL.md                    # Skill 主流程
├── README.md                   # 本文件
├── assets/
│   ├── prompt-screenshot.png   # 对话过程截图（效果演示）
│   └── effect-screenshot.png   # 生成页面截图（效果演示）
└── references/
    ├── design-rules.md         # 自包含设计规则集
    └── github-pages-deploy.md  # 部署参考（内部用）
```

---

## 设计规则参考

本 Skill 内置的 `design-rules.md` 编写时参考了以下开源项目的思路：

- **design-taste-frontend** — 反 AI 模板化前端设计
- **taste-design** — Google Stitch 语义化设计系统
- **frontend-design** — 大胆美学方向指引
- **ui-ux-pro-max** — 风格/配色/字体设计数据库

感谢这些项目的作者。本 Skill 是一个独立的、自包含的工作流——不依赖上述项目运行，但受益于它们的思路。

---

MIT
