# 桌面版（预览）

> 读者：不想碰命令行的用户 ｜ 前置：macOS（Apple Silicon）或 Windows x64。
> 目标：装上桌面应用、知道它和 pip 安装的关系与当前边界。

## 安装

到 [Releases](https://github.com/helmopc/helmopc/releases) 下最新版：

| 平台 | 文件 |
|---|---|
| macOS（Apple Silicon） | `HelmOPC_<ver>_aarch64.dmg` |
| Windows x64 | `HelmOPC_<ver>_x64_en-US.msi` |

安装后从启动台 / 开始菜单打开；首次启动从随包资产置备虚拟机（约 1 分钟，含首启 venv 装配），之后 10–20 秒出界面。v0.9.20 起修复了 macOS 27.2.1 / Apple M4 上起不来的问题（v0.9.7–v0.9.19 的 mac 版在该环境不可用）；升级后随包资产变了会自动重置备执行域（旧 rootfs 留底 `rootfs.ext4.old-<时间>` 一份），退出时走优雅关机。

## 它是什么

Tauri 壳 + 内置 Linux 虚拟机（执行域）+ 平台 webui：界面与浏览器版一致，agent 的文件 / 命令都落在虚拟机内的数据根；模型端点在「设置」里填。

## 与 pip 安装的关系

数据根布局相同（`~/.helmopc-data`），**不要**桌面版和 `helmopc-web serve` 同时指向同一数据根（serve.lock 会拦第二个）。

## 预期结果

打开即见首页看板；能新建任务并收到回复；Release 页每个版本都有 dmg + msi 两资产，文件名带版本号（`HelmOPC_<版本>_aarch64.dmg` / `HelmOPC_<版本>_x64_en-US.msi`，v0.9.21 起版本号随 tag——此前是壳的占位版本 0.1.0）。
