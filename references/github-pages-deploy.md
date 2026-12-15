# 从本地预览到 GitHub Pages 项目站

## 1. 无需账号：先预演真实路径

在 Skill 根目录运行（Python 3.9+，示例项目名为 tea）。不要把报告放在站点目录下。

```bash
python3 scripts/pages.py site --project tea --out review-01
python3 -m http.server 8080 --bind 127.0.0.1 --directory review-01/preview
```

打开本地报告 `review-01/review.html`。第二条命令仅适用于第一条成功的情况。访问 http://127.0.0.1:8080/tea/ 预览可信站点，按 Ctrl+C 停止。测试窄屏、主要操作、脚本动态加载和外部请求。查看 `manifest.json` 并检查文件内容，特别是联系方式、图片元数据、第三方脚本和演示数据。只复制 `review-01/preview/tea/` 内的明确允许的内容；报告本身不会隐藏路径。脚本不运行 JS，不测试表单或运行时依赖。

### 只交付离线文件

严格模式报告站点根路径错误时，如果原来所有 `/...` 引用都属于同一个静态导出，增加 `--portable` 并指定新输出目录。检查每处改写，也要确认是否不小心引用了内部文件。对照上个 v2 清单可加 `--compare PREVIOUS/manifest.json`，按需设置 `--page-kib 1024` 等单页本地依赖上限。

按 `review.html` 展示的最终完整指纹运行 `python3 scripts/bundle.py REVIEW --expect FINGERPRINT --out HANDOFF.zip`。此步不联网。ZIP 包根层是页面内容，不能包含额外账号信息；分发之前仍需人工检查。再次打包前如果内容有改动请重新预检。

## 2. 区分本地成品和公开发布

确认账号、仓库、来源分支、站点范围、公开文件和用户授权。GitHub Pages 仅提供静态托管，先查看[使用限制](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits)。在受支持的方案上仓库即使私有，站点也可能公开。未经允许不得创建公开仓库、替换远端或修改现有项目的发布源。

若用户决定发布，可以用 [GitHub 网页入口](https://docs.github.com/en/pages/getting-started-with-github-pages/creating-a-github-pages-site)，或已安装的 [GitHub CLI](https://cli.github.com/manual/gh_auth_login)。用户在自己设备上完成 `gh auth login --web --hostname github.com`，不必发令牌、密码或授权码。不要自动提权、安装软件或在对话中要求敏感信息。

## 3. 确认后执行

新项目：在确认的账号下创建选定可见性的空仓库，确认其网页地址和默认分支。将审核过的文件按原路径上传到该分支根目录，确保根下直接是 index.html，而不是多一层 tea/。对于无需 Jekyll 的纯静态项目，可按平台说明添加空的 `.nojekyll`，避免下划线资源被跳过。Settings → Pages → Deploy from a branch 中选实际分支和根目录。已有项目：先核对现有远端、构建方式、CNAME 和差异，只更新同一来源中获准修改的文件，不强推、不删旧域名或改动其他目录。

使用 Settings → Pages 返回的地址；若使用 CLI，可只读运行 `gh api repos/OWNER/REPO/pages --jq '{status,html_url}'`。待构建结束后打开真实地址，核对标题、样式、图片、主按钮与手机布局。构建失败或 3 分钟内仍不可访问就停止轮询，给出本地成品与待确认的问题。不要把预计网址写成已验证地址。
