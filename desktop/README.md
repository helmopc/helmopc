# HelmOPC 桌面版（W2 统一方案 U1：桌面 = 壳 + Linux VM 执行域）

HelmOPC 桌面版 = Tauri 壳 + 内嵌 Linux VM：整个平台（`helmopc-web`）跑在 VM 里，壳只管窗口、
VM 生命周期与 exec 通道——沙箱、出口代理、审计与 Linux 服务器同一套代码。构建链在 CI
（`.github/workflows/desktop.yml`，v0.9.1 起）：每个 tag 产出 macOS dmg 与 Windows msi，
挂到该 tag 的 GitHub Release。

## 论证结论（为什么是 VM 而不是移植沙箱）

A（降级 off 档）/ B（mac seatbelt + win AppContainer）/ C（远程执行器）不是三套
系统，是**同一个枚举的三个值**（`config.yaml security.sandbox`，见
`helmopc_webui/config.py SANDBOX_TIERS`）。档位框架已在平台内：占位档请求即
fail-closed 降级 off 并审计（`sandbox_tier` 账本行 + snapshot `direct-fallback`
遥测 + `/api/health sandbox.{requested,effective,reason}` 三态）。

「统一」的真路线是 **U1：桌面壳内嵌一个 Linux VM，整个执行域原样跑在里面**：

- mac：Virtualization.framework（经 vfkit），内核直启（vmlinuz+initrd），ext4 裸盘
- win：WSL2（宿主内核即 Linux 内核），rootfs tarball `wsl --import`

于是桌面满档 = **vm-bwrap**：VM 内 bwrap/unshare-net/uds/socat/EgressProxy/
哈希链审计与 Linux 生产服务器**逐字节同一套代码**——安全论证零新面。不移植
沙箱，把 Linux 搬进来。seatbelt/AppContainer 保持枚举占位（长期可选，不承诺）。

## 形态与目录

```
desktop/
├── image/                  # VM rootfs 构建（单镜像 → 双平台资产）
│   ├── Dockerfile.rootfs   #   Debian+node20+claude/opencode+systemd+bwrap 满装
│   ├── loadn-vm-install.sh #   幂等安装 payload（镜像 ops.py releases 布局）
│   ├── loadn-vm-start.sh   #   首启铸 token（config.yaml 0600）→ serve 0.0.0.0:8792
│   ├── loadn-vm.service    #   VM 内 systemd 单元（KillMode=process 保 turn 存活）
│   ├── loadn-vm-exec.service # vsock 2222 → sh（mac 壳 exec 通道；WSL 自动跳过）
│   ├── build-payload.sh    #   仓库 → payload/{release.tar.gz, wheelhouse/, VERSION}
│   ├── build-rootfs.sh     #   docker build/export → dist/{wsl-tar, ext4, vmlinuz, initrd} + SHA256SUMS
│   ├── build-ext4.sh       #   export tar → ext4 磁盘（sudo loop mount，mac 启动件）
│   └── verify-local.sh     #   docker --privileged 作 VM 替身做全链验收
└── shell/                  # Tauri 壳
    ├── core/               # 纯 std 核心：vm/{wsl,vz} + relay + assets 校验 + 回环 http
    │                       #   （三平台可本机 cargo check/test；无 TLS/异步/C 依赖）
    ├── src-tauri/          # 壳 bin：状态机 + splash + WebView 导航（平台胶水，CI 原生编译）
    └── splash/index.html   # 引导页（阶段事件渲染；就绪后整窗导航去 VM UI）
```

## 壳的引导状态机

`DetectingAssets → Provisioning（首装）→ Starting → WaitingHealth → Ready`

Ready 时经 exec 通道读回首启 token，WebView 导航
`http://127.0.0.1:8792/?token=…`（前端 `client.ts` 已支持 `?token=` 引导）。
任何失败落 Error（splash 显示 + 重试）。外部页面拿不到任何 Tauri 原生 API
（capabilities 只授予本地 splash；刻意的安全边界）。

平台通道：

| | 生命周期 | 数据/命令通道 | WebView 入口 |
|---|---|---|---|
| win | `wsl --import/--terminate` | `wsl -d loadn -u loadn --` exec | localhost:8792（WSL localhostForwarding） |
| mac | vfkit 直启内核 + vsock | vsock 2222（socat→sh） | 127.0.0.1:8792（壳内 TCP↔vsock 中继） |

VM 内网络姿态与生产一致：enforce 出口代理 + 白名单；VM 本身 NAT 出站仅用于
provider LLM 调用（经代理网关注入，真凭证不进沙箱）。

## 构建与验收（Linux 开发机即可全跑）

```bash
desktop/image/build-payload.sh      # git archive HEAD + ui dist + 离线 wheelhouse
desktop/image/build-rootfs.sh       # docker build/export → dist/ 双平台资产 + SHA256SUMS
desktop/image/verify-local.sh       # --privileged 容器作 VM 替身：健康/档位/引擎/doctor/token/鉴权建会话
```

壳编译矩阵（无需 mac/win 机器）：

```bash
cd desktop/shell
cargo test -p loadn-shell-core                                    # 核心单测
cargo check --workspace                                           # linux（壳全量）
cargo check -p loadn-shell-core --target aarch64-apple-darwin     # mac 交叉
cargo check -p loadn-shell-core --target x86_64-pc-windows-gnu    # win 交叉
```

CI（`.github/workflows/desktop.yml`）：linux 出资产 + 替身验收 → macos-15 出
dmg / windows 出 msi（资产按平台裁剪注入 resources）→ tag 时挂 Release。
壳 job 前置 `shell-check` 门（`desktop-shell-check.yml`，可复用：`npm ci` → tauri CLI →
`cargo test -p loadn-shell-core` → `cargo check -p loadn-desktop`）；push 到 main 触及
`desktop/**` 由 `desktop-check.yml` 单独跑这道门，不等 tag。**`desktop/shell/package-lock.json`
必须入库**（2026-12-14 教训：此前从未入库，`npm ci` 必 exit 1，mac/win 壳 job 自 v0.7.86
起每 tag 必红、Release 零桌面包）；改 `package.json` 依赖后用 `npm install --package-lock-only`
同步再一起提交。

## 真机联调备忘

**2026-12-19 首次 Apple Silicon 真机验证（macOS 27.2.1 / vfkit 0.6.4）结论**：
1. 随包 `vfkit` 无 x 位（Tauri resources 不保留权限）→ 已修：置备时复制到数据目录工作副本并 chmod（`vz.rs ensure_vfkit_work_copy`）。
2. 此前 CI 的 mac 资产是 amd64（内核 bzImage amd64）→ 已修：`rootfs-arm64` 作业 + `build-rootfs-arm64.sh`，macos 作业加「内核必须 ARM64 Image」门；`Dockerfile.rootfs-arm64` 须与 `Dockerfile.rootfs` 逐行同步（脚本内置漂移门，只允许内核包不同）。
3. **「guest 内核不执行」是误诊**（2026-12-21 挂上 virtio-serial 控制台后定谳）：实际是五条独立根因——vfkit vsock 缺省 `listen` 方向相反、壳无控制台设备、bookworm 6.1 cloud 内核在此 VZ 下不引导、退出硬杀 + arm64 电源键走设备树 gpio-keys（cloud 内核没编、镜像没 dbus）、中继不传半关闭。v0.9.20 全部修复（arm64 资产换 backports 6.12 **通用**内核），真机 18s 出界面；详见 CHANGELOG [0.9.20] 与 docs/KNOWN-ISSUES 对应行。
真机复测脚本（SSH 到 Mac：装 .app/dmg → 首装置备 → open → 轮询 8792 → 进程/VM 日志）在任务工作区 `work/mac_desktop_test.sh`。

- mac：vfkit vsock 设备参数与 socketURL 语义以真机为准——收敛在
  `core/src/vm/vz.rs vfkit_args()`，现场只改一处；日志三件：壳 `$TMPDIR/loadn-desktop-vm.log`
  （GUI 会话的 temp_dir 是 /var/folders/…/T，不是 /tmp）、guest 控制台 `vm/vm/console.log`、`vm/vm/vfkit.log`
- win：WSL ≥ 0.67.2（systemd）；`wsl --list` 输出 UTF-16 由 `Wsl::decode` 处理
- 通用：首装目录 `app_local_data_dir()/vm`；`LOADN_VM_ASSETS` 可覆盖资产目录
- 恢复出厂 = 删数据目录（win 另需 `wsl --unregister loadn`）
- mac 升级自愈：置备时把随包资产指纹写进 `vm/assets.fingerprint`，启动时比对——内核 / initrd / rootfs
  任一变了（或 ≤v0.9.19 的老安装没有指纹）就自动重置备，旧 rootfs 改名 `rootfs.ext4.old-<unix 秒>`
  留底一份（确认无误可删）。win 不重装（WSL 发行版里有用户数据）
