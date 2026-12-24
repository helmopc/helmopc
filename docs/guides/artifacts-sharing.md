# 产物导出与分享

> 读者：新用户 / 高级用户 ｜ 前置：任务里已经产出文件。
> 目标：把产物变成可交付的文档，或生成只读分享链接。

## 在界面里

1. 打开任务 → 右侧「产物」区列出本任务写出的文件（报告 / 导出 / 代码 / 图表）。
2. **预览**：md / html / 图片 / PDF 直接看；mermaid 图由服务端预渲染（需本机 `chromium|chrome`，缺失回退客户端脚本）。
3. **导出**：md → html / docx（`python-docx`），导出件本身也是一个产物。
4. **置顶**：钉住的产物出现在首页「置顶产物」widget（来自你置顶的任务）。
5. **分享**：生成只读链接 `/share/<id>`——旧域 `workdaddy.cc/share/*` 301 到 `helmopc.com`；分享页零脚本（CSP sandbox），可撤回。**首次使用先配对外地址**：管理中心 → 设置 → 「产物分享」填 `https://你的域名/share`（本机自用可填 `http://127.0.0.1:8792/share`），或直接写 `config.yaml` 的 `share.base_url`；留空时点「分享」会提示「share 未配置」。

## 用 CLI

```bash
helmopc-web scan            # 重扫全部会话产物（文件系统有改动时）
helmopc-web r fetch <url>   # 让平台代抓网页正文（agent 侧 curl 被出口白名单拦下时的正路）
```

## 预期结果

导出后得到 `.html` / `.docx` 文件，打开与预览一致（表格、代码块、mermaid 为 SVG 内嵌）；分享链接在未登录的浏览器可打开，只读。

## 小技巧

- 让 agent 把产物写到 `artifacts/` 目录并在回复里给路径——产物区按文件扫描，不写在约定目录的文件也能从「工作区」面板预览。
- 大文件（数据集 / 模型）不要当产物分享；分享页会截断预览。
- 分享链接也接受带文件名的美化形态 `/share/<id>/<文件名>.html`（文件名仅装饰，文件由 id 决定，下载时保留原名）。**自建反向代理时** `/share` 前缀要写成 `location ^~ /share`——nginx 的 regex location（如 `location ~* \.(html)$`）优先于普通前缀匹配，不带 `^~` 时带文件名的链接会被 `.html` 规则截走落到静态根 404（helmopc.com 2026-12-24 实证：`/share/<id>` 200 而 `/share/<id>/x.html` 404）。
