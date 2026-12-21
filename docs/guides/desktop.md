# 桌面版（预览）

> 读者：不想碰命令行的用户 ｜ 前置：macOS（Apple Silicon）或 Windows x64。
> 目标：装上桌面应用、知道它和 pip 安装的关系与当前边界。

## 安装

到 [Releases](https://github.com/helmopc/helmopc/releases) 下最新版：

| 平台 | 文件 |
|---|---|
| macOS（Apple Silicon） | `HelmOPC_<ver>_aarch64.dmg` |
| Windows x64 | `HelmOPC_<ver>_x64_en-US.msi` |

安装后从启动台 / 开始菜单打开；首次启动自检运行时并下载数据根。**已知阻塞**：macOS 27.2.1 + vfkit 0.6.4 上虚拟机 guest 内核不执行（见 KNOWN-ISSUES）——这些版本请暂用 pip 安装 + 浏览器。

## 它是什么

Tauri 壳 + 内置 Linux 虚拟机（执行域）+ 平台 webui：界面与浏览器版一致，agent 的文件 / 命令都落在虚拟机内的数据根；模型端点在「设置」里填。

## 与 pip 安装的关系

数据根布局相同（`~/.helmopc-data`），**不要**桌面版和 `helmopc-web serve` 同时指向同一数据根（serve.lock 会拦第二个）。

## 预期结果

打开即见首页看板；能新建任务并收到回复；Release 页每个版本都有 dmg + msi 两资产（v0.9.11 起桌面资产链连续首跑即过）。
