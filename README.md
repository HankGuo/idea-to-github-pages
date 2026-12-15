# idea-to-github-pages

> 跟你的 AI 助手聊聊天，网页就做好了，还能拿到一个别人都能点开的链接。零基础可用。

---

## 三步搞定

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

**Offline project-site preflight** · Python 3.9+ · 标准库 · 不用登录。仅针对 `https://OWNER.github.io/REPO/` 形态的纯静态项目站。以下假定当前目录有 `site/index.html`：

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
- 测试：`python3 -m unittest discover -s tests -v`。可选浏览器流程：配置 Playwright 和 Chromium 后执行 `node tests/preview.cjs`（可设置 CHROMIUM 路径）。测试不连接远端、不建仓、不上线。

设计依据：[项目站根路径问题](https://github.com/orgs/community/discussions/188844)、[GitHub 大小写及入口规则](https://docs.github.com/en/pages/getting-started-with-github-pages/troubleshooting-404-errors-for-github-pages-sites)、[GitLab Pages 对相对链接和尾斜杠的说明](https://docs.gitlab.com/user/project/pages/introduction/)。以本地项目路径复现，而不是仅确认主页状态码。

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
├── scripts/pages.py            # 本地项目路径预检与预览包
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
