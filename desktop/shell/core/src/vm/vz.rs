// macOS 侧 provider：Virtualization.framework 经 vfkit（随包资源分发）。
// 直启内核（--kernel/--initrd，无 EFI 层），root=ext4 裸盘 /dev/vda；网络
// virtio-net NAT（guest 出站），宿主入站走 virtio-vsock 两个端口：
//   8792 = HTTP（relay：127.0.0.1:8792 ↔ vsock，WebView 就绪后载入）
//   2222 = exec（rootfs 的 loadn-vm-exec.service：socat vsock→sh，token 读回）
// 联调注记：vfkit 的 vsock 设备参数与 socketURL 语义以真机验证为准——
// 全部收敛在 vfkit_args()，现场只改一处。
use super::{VmProvider, APP_PORT, EXEC_PORT};
use crate::assets::Assets;
use anyhow::{Context, Result};
use std::io::{Read, Write};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

pub struct Vz {
    vfkit: Mutex<Option<Child>>,
    sock_dir: PathBuf,
}

/// 工作目录里的资产指纹文件（置备时写，启动时与随包资产比；见 `Vz::installed`）
const STAMP_FILE: &str = "assets.fingerprint";
const OLD_ROOTFS_PREFIX: &str = "rootfs.ext4.old-";

/// 重置备时旧 rootfs **不删**：改名 `rootfs.ext4.old-<unix 秒>` 留底，只留最近一份（上一次的让位）
fn rotate_old_rootfs(vm: &Path, root: &Path) -> Result<PathBuf> {
    for e in std::fs::read_dir(vm)?.flatten() {
        if e.file_name()
            .to_string_lossy()
            .starts_with(OLD_ROOTFS_PREFIX)
        {
            std::fs::remove_file(e.path())
                .with_context(|| format!("清上一份留底失败：{}", e.path().display()))?;
        }
    }
    let ts = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let bak = vm.join(format!("{OLD_ROOTFS_PREFIX}{ts}"));
    std::fs::rename(root, &bak)
        .with_context(|| format!("旧 rootfs 改名留底失败：{}", root.display()))?;
    log_line(&format!(
        "资产已更新：重置备执行域，旧 rootfs 留底 {}（确认无误后可手动删除）",
        bak.display()
    ));
    Ok(bak)
}

impl Vz {
    pub fn new() -> Self {
        Self {
            vfkit: Mutex::new(None),
            sock_dir: std::env::temp_dir().join("loadn-desktop-vm"),
        }
    }

    fn vfkit_bin(assets: &Assets, data_dir: &Path) -> PathBuf {
        // 优先用置备出的工作副本（带执行位）> 资产目录内的 > PATH。
        // 2026-12-19 首次真机实证（v0.9.7 dmg）：.app/Contents/Resources/vm-assets/vfkit
        // 随包没有 x 位（Tauri 把 resources 打进 .app 时不保留权限）→ spawn 直接
        // EACCES「Permission denied (os error 13)」。工作副本由 ensure_vfkit_work_copy 维护。
        let work = Self::vm_work_dir(data_dir).join("vfkit");
        if work.exists() {
            return work;
        }
        let bundled = assets.dir.join("vfkit");
        if bundled.exists() {
            bundled
        } else {
            PathBuf::from("vfkit")
        }
    }

    fn vm_work_dir(data_dir: &Path) -> PathBuf {
        data_dir.join("vm")
    }

    /// vfkit 工作副本（复制 + 执行位），幂等；provision 与 start 都调用——
    /// 老安装（置备过但无副本）升级后不必重做 8.6GB ext4 即可起飞。
    fn ensure_vfkit_work_copy(assets: &Assets, data_dir: &Path) -> Result<()> {
        let src = assets.dir.join("vfkit");
        if !src.exists() {
            return Ok(()); // 资产未带 vfkit：回落 PATH（原行为）
        }
        let dst = Self::vm_work_dir(data_dir).join("vfkit");
        let fresh = match (std::fs::metadata(&src), std::fs::metadata(&dst)) {
            (Ok(s), Ok(d)) => d.len() == s.len() && is_executable(&dst).unwrap_or(false),
            _ => false,
        };
        if fresh {
            return Ok(());
        }
        std::fs::create_dir_all(Self::vm_work_dir(data_dir))?;
        std::fs::copy(&src, &dst)
            .with_context(|| format!("复制 vfkit 工作副本失败：{}", src.display()))?;
        make_executable(&dst)?;
        Ok(())
    }

    /// 单点收敛 vfkit 参数（真机联调唯一可能要动的地方）
    fn vfkit_args(&self, data_dir: &Path) -> Vec<String> {
        let vm = data_dir.join("vm");
        let mut args: Vec<String> = [
            "--log-level",
            "info",
            "--cpus",
            "4",
            "--memory",
            "6144",
            "--kernel",
            "vmlinuz",
            "--initrd",
            "initrd.img",
            // ext4 裸盘（无分区表）→ virtio-blk 即 /dev/vda；console=hvc0 便于现场诊断
            // （真机实证 vfkit ≥0.6.x 的 flag 是 --kernel-cmdline；--kernel-args 直接拒启）
            "--kernel-cmdline",
            "root=/dev/vda rw console=hvc0",
            "--device",
            "virtio-blk,path=rootfs.ext4",
            "--device",
            "virtio-net,nat",
            // 2026-12-21 M4/macOS 27.2.1 真机实证：没有控制台设备时内核输出无处可去，现场只能靠猜。
            // vfkit 0.6.4 的 virtio-serial 选项是 logFilePath= / stdio / pty（不是 path=）；
            // guest 侧 initramfs 若无 virtio_console 则要等 rootfs 的 udev 加载模块后才有 hvc0。
            "--device",
            "virtio-serial,logFilePath=console.log",
        ]
        .iter()
        .map(|s| {
            s.replace("vmlinuz", &vm.join("vmlinuz").to_string_lossy())
                .replace("initrd.img", &vm.join("initrd.img").to_string_lossy())
                .replace("rootfs.ext4", &vm.join("rootfs.ext4").to_string_lossy())
                .replace("console.log", &vm.join("console.log").to_string_lossy())
        })
        .collect();
        // 2026-12-21 M4/macOS 27.2.1 真机实证（根因）：vfkit 的 virtio-vsock **缺省 listen**
        // （源码 pkg/config/virtio.go FromOptions「default to listen for backwards compatibility」）
        // = 宿主监听 **guest 端口**、等 guest 来连时去 dial 宿主 unix socket——与本壳需要的
        // 「宿主 → guest」（guest 里 socat VSOCK-LISTEN 8792/2222）方向相反，宿主侧 socket 永不出现。
        // 必须 `,connect`：vfkit 才在宿主 ListenUnix、把连接代理到 guest 端口。
        args.push("--device".into());
        args.push(format!(
            "virtio-vsock,port={APP_PORT},socketURL={},connect",
            self.sock_dir.join("http.sock").to_string_lossy()
        ));
        args.push("--device".into());
        args.push(format!(
            "virtio-vsock,port={EXEC_PORT},socketURL={},connect",
            self.sock_dir.join("exec.sock").to_string_lossy()
        ));
        // REST 控制面（unix socket）：退出时 POST /vm/state {"state":"Stop"} = VZ requestStop（ACPI 关机，
        // guest 正常停服务、卸载文件系统）。2026-12-21 真机实证：直接 kill vfkit 等于给 guest 拔电——
        // VZ 的磁盘写缓存随进程丢失，ext4 回放后 venv 的 .pth/finder 变成空文件，平台再也起不来。
        args.push("--restful-uri".into());
        args.push(format!(
            "unix://{}",
            self.sock_dir.join("vfkit.sock").to_string_lossy()
        ));
        args
    }

    /// 优雅停机：经 vfkit REST 请求 guest 关机，再等 vfkit 进程退出；超时才强杀。
    fn request_graceful_stop(child: &mut Child, timeout: Duration) {
        let sock = Vz::new().sock_dir.join("vfkit.sock");
        let body = "{\"state\":\"Stop\"}";
        let req = format!(
            "POST /vm/state HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
            body.len(), body
        );
        let sent = UnixStream::connect(&sock).and_then(|mut s| {
            s.write_all(req.as_bytes())?;
            let mut buf = Vec::new();
            let _ = s.read_to_end(&mut buf); // 等 vfkit 回包（1xx/2xx 即已受理）
            Ok(())
        });
        if let Err(e) = sent {
            log_line(&format!("vfkit REST 不可达（{e}），退回强杀"));
            let _ = child.kill();
            let _ = child.wait();
            return;
        }
        let deadline = std::time::Instant::now() + timeout;
        loop {
            match child.try_wait() {
                Ok(Some(_)) => break, // guest 已关机、vfkit 退出
                Ok(None) if std::time::Instant::now() < deadline => {
                    std::thread::sleep(Duration::from_millis(500));
                }
                _ => {
                    log_line("vfkit 优雅停机超时，强杀");
                    let _ = child.kill();
                    let _ = child.wait();
                    break;
                }
            }
        }
        let _ = std::fs::remove_file(&sock);
    }
    /// 清掉残留的死 socket（http.sock / exec.sock / vfkit.sock）——只删「连不上」的，仍有人在监听的不动。
    ///
    /// 2026-12-22 M4 真机实证：vfkit 的 vsock 代理是 `net.ListenUnix`，**不 unlink 旧文件**，连它自己
    /// 正常退出都把 http.sock / exec.sock 留在 temp 目录；下一轮 vfkit 报
    /// `error exposing vsock port 8792: listen unix …: bind: address already in use`——两个端口都没暴露，
    /// 中继连的是上一轮的死 socket → 壳永远「等待就绪」。即不修则**第二次启动必挂**。
    fn clear_stale_sockets(dir: &Path) {
        for name in ["http.sock", "exec.sock", "vfkit.sock"] {
            let p = dir.join(name);
            if !p.exists() {
                continue;
            }
            match UnixStream::connect(&p) {
                Ok(_) => log_line(&format!("{name} 仍有监听者，保留")),
                Err(_) => match std::fs::remove_file(&p) {
                    Ok(()) => log_line(&format!("清掉上一轮残留的 {name}")),
                    Err(e) => log_line(&format!("清残留 {name} 失败：{e}")),
                },
            }
        }
    }
}

impl VmProvider for Vz {
    fn name(&self) -> &'static str {
        "VZ"
    }

    /// 已按**当前**资产置备？工作副本在 **且** 指纹（`vm/assets.fingerprint`）与随包资产一致。
    ///
    /// 2026-12-21 M4/macOS 27.2.1 真机实证引出的升级路径：v0.9.7–v0.9.19 置备出的工作副本是
    /// bookworm 6.1 内核 + 无 virtio_console 的 initrd + 无 dbus 的 rootfs，v0.9.20 的修复有三条
    /// 在资产里——只看 `rootfs.ext4` 存在就跳过置备，老用户升级后照旧拿旧件起飞、照旧起不来。
    /// 而 ≤v0.9.19 的 mac 版因 vsock 方向、中继半关闭两条根因**从未出过界面**，老副本里不可能
    /// 有用户数据，重置备是安全的（provision 仍把旧 rootfs 改名留底）。老安装没有指纹文件 → 同样重走。
    fn installed(&self, assets: &Assets, data_dir: &Path) -> Result<bool> {
        let vm = Self::vm_work_dir(data_dir);
        if !vm.join("rootfs.ext4").exists() {
            return Ok(false);
        }
        let Ok(stamp) = std::fs::read_to_string(vm.join(STAMP_FILE)) else {
            return Ok(false); // 没有指纹（≤v0.9.19 置备的）/ 读不出 → 重走置备
        };
        Ok(stamp.trim() == assets.fingerprint()?.trim())
    }

    fn provision(&self, assets: &Assets, data_dir: &Path) -> Result<()> {
        let vm = data_dir.join("vm");
        std::fs::create_dir_all(&vm)?;
        // 指纹先算：算不出就在动工作副本之前失败
        let fingerprint = assets.fingerprint()?;
        // 工作副本（保留资产原件 → 恢复出厂 = 删副本重来）
        let ext4 = assets
            .ext4
            .as_ref()
            .context("mac 平台资产缺 rootfs-ext4-*.tar.gz")?;
        let root = vm.join("rootfs.ext4");
        if root.exists() {
            rotate_old_rootfs(&vm, &root)?;
        }
        copy_gunzip(ext4, &root)?;
        std::fs::copy(
            assets.vmlinuz.as_ref().context("缺 vmlinuz-*")?,
            vm.join("vmlinuz"),
        )?;
        std::fs::copy(
            assets.initrd.as_ref().context("缺 initrd-*")?,
            vm.join("initrd.img"),
        )?;
        Self::ensure_vfkit_work_copy(assets, data_dir)?;
        // 指纹**最后**落盘：落盘前任何一步失败 → 下次仍判未置备、重来（不会拿半截副本起飞）
        let tmp = vm.join(format!("{STAMP_FILE}.tmp"));
        std::fs::write(&tmp, &fingerprint).context("写资产指纹失败")?;
        std::fs::rename(&tmp, vm.join(STAMP_FILE)).context("落资产指纹失败")?;
        Ok(())
    }

    fn start(&self, assets: &Assets, data_dir: &Path) -> Result<()> {
        {
            let mut g = self.vfkit.lock().unwrap();
            if let Some(c) = g.as_mut() {
                if c.try_wait()?.is_none() {
                    return Ok(()); // 已在跑
                }
            }
            std::fs::create_dir_all(&self.sock_dir)?;
            // 上一轮留下的死 socket 必须先清：vfkit 的 vsock 代理不删旧文件，撞上就 bind 失败
            Self::clear_stale_sockets(&self.sock_dir);
            // 老安装（置备过但无 vfkit 工作副本）在这里补齐，不必重做置备
            Self::ensure_vfkit_work_copy(assets, data_dir)?;
            let bin = Self::vfkit_bin(assets, data_dir);
            // stdout/stderr 落 vm/vfkit.log（--log-level info）：此前全 null——真机联调时 vfkit 的
            // 报错（如 storage attachment invalid / vsock 暴露失败）一条都看不见；piped 不读会塞管道
            // 导致 VM 静默冻结，所以用文件而不是管道。
            let vfkit_log = std::fs::OpenOptions::new()
                .create(true)
                .append(true)
                .open(Self::vm_work_dir(data_dir).join("vfkit.log"))
                .context("打开 vm/vfkit.log 失败")?;
            let vfkit_log_err = vfkit_log.try_clone()?;
            let child = Command::new(&bin)
                .args(self.vfkit_args(data_dir))
                .stdin(Stdio::null())
                .stdout(Stdio::from(vfkit_log))
                .stderr(Stdio::from(vfkit_log_err))
                .spawn()
                .with_context(|| {
                    format!(
                        "启动 vfkit 失败（{}；资产未带 vfkit 且 PATH 无）",
                        bin.display()
                    )
                })?;
            let pid = child.id();
            *g = Some(child);
            log_line(&format!(
                "vfkit pid={pid} args={:?}",
                self.vfkit_args(data_dir)
            ));
        }
        relay::spawn(self.sock_dir.join("http.sock"), APP_PORT);
        Ok(())
    }

    fn stop(&self) -> Result<()> {
        if let Some(mut c) = self.vfkit.lock().unwrap().take() {
            // 先优雅（ACPI 关机，guest 停服务 + 卸载盘），90s 不退再强杀
            Self::request_graceful_stop(&mut c, Duration::from_secs(90));
        }
        // vfkit 退出后 vsock 的两个 unix socket 文件不会自己消失（只有 REST 那个有退出钩子）
        Self::clear_stale_sockets(&self.sock_dir);
        Ok(())
    }

    fn exec_stdout(&self, cmd: &str) -> Result<String> {
        // 经 vsock exec 通道：guest 侧 socat 给每个连接一个新 sh（读 stdin），
        // 以哨兵行定界输出；命令里不许出现哨兵词（替换防注入定界歧义）
        let mut s = UnixStream::connect(self.sock_dir.join("exec.sock"))
            .context("exec 通道未就绪（loadn-vm-exec.service）")?;
        s.set_read_timeout(Some(std::time::Duration::from_secs(30)))?;
        let script = format!("{}; echo __LOADN_DONE__\nexit\n", cmd.replace("__", "_"));
        s.write_all(script.as_bytes())?;
        let mut out = Vec::new();
        s.read_to_end(&mut out)?;
        let text = String::from_utf8_lossy(&out);
        let end = text.find("__LOADN_DONE__").unwrap_or(text.len());
        Ok(text[..end].trim().to_string())
    }
}

/// gzip 流式解压落盘（8G 级，勿 read_to_end）
fn copy_gunzip(src: &Path, dst: &Path) -> Result<()> {
    use flate2::read::GzDecoder;
    let mut r = GzDecoder::new(std::fs::File::open(src)?);
    let mut w = std::fs::File::create(dst)?;
    std::io::copy(&mut r, &mut w)?;
    w.sync_all()?;
    Ok(())
}

/// 最小日志：写 /tmp/loadn-desktop-vm.log（真机联调的生命线）
fn log_line(msg: &str) {
    let _ = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(std::env::temp_dir().join("loadn-desktop-vm.log"))
        .and_then(|mut f| writeln!(f, "{msg}"));
}

mod relay {
    // 127.0.0.1:<port> ↔ vfkit vsock unix socket 的裸流中继（双向拷贝线程）。
    use std::net::TcpListener;
    use std::os::unix::net::UnixStream;
    use std::path::Path;
    use std::sync::Arc;

    pub fn spawn(sock: impl AsRef<Path>, port: u16) {
        let sock = Arc::new(sock.as_ref().to_path_buf());
        std::thread::spawn(move || {
            let listener = match TcpListener::bind(("127.0.0.1", port)) {
                Ok(l) => l,
                Err(_) => return, // 已有中继在跑（重复 start 幂等）
            };
            for stream in listener.incoming() {
                let Ok(tcp) = stream else { continue };
                let sock = sock.clone();
                std::thread::spawn(move || {
                    let Ok(unix) = UnixStream::connect(&*sock) else {
                        return;
                    };
                    let _ = pump(tcp, unix);
                });
            }
        });
    }

    /// 双向裸拷贝，**半关闭必须传递**：一方读完就 shutdown 对端的写侧，否则 EOF 永远到不了另一头。
    /// 2026-12-21 M4 真机实证：壳的探活 get_json 用 read_to_end 等 EOF，服务端早已 200 回包并关闭，
    /// 中继却不向壳 half-close → 壳每次 3s 超时 → 「探活超时」无限循环、界面永远不出来
    /// （curl/WKWebView 认 Content-Length 不等 EOF，所以手工测中继都是 200，只有壳会卡）。
    fn pump(mut a: std::net::TcpStream, mut b: UnixStream) -> std::io::Result<()> {
        use std::net::Shutdown;
        let mut a2 = a.try_clone()?;
        let mut b2 = b.try_clone()?;
        // 服务端(guest) → 客户端(壳/WebView)：拷完关客户端写侧 = 把 EOF 送过去
        let t = std::thread::spawn(move || {
            let r = std::io::copy(&mut b2, &mut a2);
            let _ = a2.shutdown(Shutdown::Write);
            r.map(|_| ())
        });
        // 客户端 → 服务端：客户端关写（或断开）也传给 guest
        let r = std::io::copy(&mut a, &mut b);
        let _ = b.shutdown(Shutdown::Write);
        let _ = t.join();
        r.map(|_| ())
    }
}

#[cfg(unix)]
fn is_executable(p: &Path) -> Result<bool> {
    use std::os::unix::fs::PermissionsExt;
    Ok(std::fs::metadata(p)?.permissions().mode() & 0o111 != 0)
}

#[cfg(not(unix))]
fn is_executable(_p: &Path) -> Result<bool> {
    Ok(true)
}

/// 给文件加执行位——.app 随包 resources 不保留 x 位
#[cfg(unix)]
fn make_executable(p: &Path) -> Result<()> {
    use std::os::unix::fs::PermissionsExt;
    let mut perm = std::fs::metadata(p)?.permissions();
    perm.set_mode(perm.mode() | 0o111);
    std::fs::set_permissions(p, perm)?;
    Ok(())
}

#[cfg(not(unix))]
fn make_executable(_p: &Path) -> Result<()> {
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp(tag: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("loadn-vz-test-{}-{}", std::process::id(), tag));
        let _ = std::fs::remove_dir_all(&d);
        std::fs::create_dir_all(&d).unwrap();
        d
    }

    fn assets_with_vfkit(dir: &Path) -> Assets {
        // 随包形态：vfkit 0644（Tauri resources 不保留 x 位——2026-12-19 真机实证）
        let f = dir.join("vfkit");
        std::fs::write(&f, b"#!/bin/sh\necho vfkit\n").unwrap();
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            std::fs::set_permissions(&f, std::fs::Permissions::from_mode(0o644)).unwrap();
        }
        Assets {
            dir: dir.to_path_buf(),
            wsl_tar: None,
            ext4: None,
            vmlinuz: None,
            initrd: None,
        }
    }

    /// 2026-12-19 真机（v0.9.7 dmg）实证：随包 vfkit 无 x 位 → spawn EACCES。
    /// 工作副本必须带执行位，且 vfkit_bin 优先用工作副本。
    #[test]
    fn vfkit_work_copy_is_executable_and_preferred() {
        let a = tmp("assets");
        let data = tmp("data");
        let assets = assets_with_vfkit(&a);
        Vz::ensure_vfkit_work_copy(&assets, &data).unwrap();
        let work = Vz::vm_work_dir(&data).join("vfkit");
        assert!(work.exists());
        assert!(is_executable(&work).unwrap(), "工作副本必须可执行");
        assert_eq!(Vz::vfkit_bin(&assets, &data), work);
        // 幂等：再跑一次不报错、内容不变
        let before = std::fs::read(&work).unwrap();
        Vz::ensure_vfkit_work_copy(&assets, &data).unwrap();
        assert_eq!(std::fs::read(&work).unwrap(), before);
        // 随包文件本身不动（.app 内容保持原样）
        assert!(!is_executable(&a.join("vfkit")).unwrap());
        let _ = std::fs::remove_dir_all(&a);
        let _ = std::fs::remove_dir_all(&data);
    }

    /// 2026-12-21 M4/macOS 27.2.1 真机实证：vfkit virtio-vsock 缺省 listen 方向反了（宿主等 guest 来连），
    /// 宿主侧 unix socket 永不出现——必须 `,connect`；并带 virtio-serial 控制台日志与 --log-level。
    #[test]
    fn vfkit_args_use_connect_vsock_and_console_log() {
        let data = tmp("data_args");
        std::fs::create_dir_all(data.join("vm")).unwrap();
        let vz = Vz::new();
        let args = vz.vfkit_args(&data);
        let joined = |i: usize| args[i].clone();
        assert_eq!(joined(0), "--log-level");
        let http = args
            .iter()
            .position(|a| a.starts_with(&format!("virtio-vsock,port={APP_PORT}")))
            .unwrap();
        let exec = args
            .iter()
            .position(|a| a.starts_with(&format!("virtio-vsock,port={EXEC_PORT}")))
            .unwrap();
        assert!(args[http].ends_with(",connect"), "{}", args[http]);
        assert!(args[exec].ends_with(",connect"), "{}", args[exec]);
        assert!(args[http].contains(&vz.sock_dir.join("http.sock").to_string_lossy().to_string()));
        let serial = args
            .iter()
            .find(|a| a.starts_with("virtio-serial,logFilePath="))
            .expect("控制台日志设备");
        assert!(serial.contains(
            &data
                .join("vm")
                .join("console.log")
                .to_string_lossy()
                .to_string()
        ));
        assert!(
            args.contains(&"--kernel-cmdline".to_string())
                && args.contains(&"root=/dev/vda rw console=hvc0".to_string())
        );
        assert!(
            !args.iter().any(|a| a == "-v"),
            "-v 是 --version 不是 verbose"
        );
        let i = args
            .iter()
            .position(|a| a == "--restful-uri")
            .expect("REST 控制面（优雅停机靠它）");
        assert!(
            args[i + 1].starts_with("unix://") && args[i + 1].ends_with("vfkit.sock"),
            "{}",
            args[i + 1]
        );
        let _ = std::fs::remove_dir_all(&data);
    }

    /// 2026-12-21 M4 真机实证：中继必须传递半关闭——服务端回包并关写后，客户端 read_to_end 要能收到 EOF。
    #[test]
    fn relay_propagates_half_close_so_clients_see_eof() {
        use std::io::{Read, Write};
        use std::os::unix::net::UnixListener;
        let d = tmp("relay");
        let sock = d.join("x.sock");
        let srv = UnixListener::bind(&sock).unwrap();
        std::thread::spawn(move || {
            let (mut c, _) = srv.accept().unwrap();
            let mut buf = [0u8; 256];
            let _ = c.read(&mut buf); // 读完请求头即可
            c.write_all(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
                .unwrap();
            let _ = c.shutdown(std::net::Shutdown::Write); // 服务端关写 = 回包结束
            let _ = c.read(&mut buf); // 等客户端断开
        });
        let port = 48792u16;
        relay::spawn(&sock, port);
        std::thread::sleep(Duration::from_millis(300));
        let mut c = std::net::TcpStream::connect(("127.0.0.1", port)).unwrap();
        c.set_read_timeout(Some(Duration::from_secs(5))).unwrap();
        c.write_all(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            .unwrap();
        let mut out = Vec::new();
        c.read_to_end(&mut out)
            .expect("客户端必须收到 EOF（中继传递半关闭）");
        assert!(
            out.starts_with(b"HTTP/1.1 200"),
            "{:?}",
            String::from_utf8_lossy(&out[..20.min(out.len())])
        );
        let _ = std::fs::remove_dir_all(&d);
    }

    /// 一套 mac 形态的最小随包资产（带清单）；内核/initrd/rootfs 的内容都带 tag，换了 tag = 换了资产
    fn mac_assets(dir: &Path, tag: &str) -> Assets {
        use sha2::{Digest, Sha256};
        let vml = dir.join("vmlinuz-test-arm64");
        let ird = dir.join("initrd-test-arm64.img");
        let ext = dir.join("rootfs-ext4-test-arm64.raw.gz");
        std::fs::write(&vml, format!("kernel-{tag}")).unwrap();
        std::fs::write(&ird, format!("initrd-{tag}")).unwrap();
        // 真 gzip：copy_gunzip 要解得开
        let mut enc = flate2::write::GzEncoder::new(
            std::fs::File::create(&ext).unwrap(),
            flate2::Compression::fast(),
        );
        enc.write_all(format!("rootfs-{tag}").as_bytes()).unwrap();
        enc.finish().unwrap();
        let sum = |p: &Path| hex::encode(Sha256::digest(std::fs::read(p).unwrap()));
        let name = |p: &Path| p.file_name().unwrap().to_string_lossy().to_string();
        let text = format!(
            "{}  {}\n{}  {}\n{}  {}\n",
            sum(&vml),
            name(&vml),
            sum(&ird),
            name(&ird),
            sum(&ext),
            name(&ext)
        );
        std::fs::write(dir.join("SHA256SUMS-test-arm64.txt"), text).unwrap();
        Assets {
            dir: dir.to_path_buf(),
            wsl_tar: None,
            ext4: Some(ext),
            vmlinuz: Some(vml),
            initrd: Some(ird),
        }
    }

    fn old_backups(vm: &Path) -> Vec<String> {
        let mut v: Vec<String> = std::fs::read_dir(vm)
            .unwrap()
            .flatten()
            .map(|e| e.file_name().to_string_lossy().to_string())
            .filter(|n| n.starts_with(OLD_ROOTFS_PREFIX))
            .collect();
        v.sort();
        v
    }

    /// 2026-12-22 M4 真机实证：vfkit 不 unlink 自己的 vsock unix socket 文件（正常退出也留着），
    /// 下一轮 bind: address already in use → 界面永远不出来。壳必须清掉连不上的残留；仍在监听的不动。
    #[test]
    fn stale_sockets_are_cleared_but_live_ones_kept() {
        use std::os::unix::net::UnixListener;
        let d = tmp("socks");
        // 死 socket：监听者已不在，文件还在
        let dead = d.join("http.sock");
        drop(UnixListener::bind(&dead).unwrap());
        assert!(dead.exists(), "unix socket 文件在监听者退出后仍留着");
        assert!(UnixStream::connect(&dead).is_err());
        // 活 socket：仍有监听者
        let live = d.join("exec.sock");
        let _keep = UnixListener::bind(&live).unwrap();
        Vz::clear_stale_sockets(&d);
        assert!(!dead.exists(), "死 socket 必须被清掉");
        assert!(live.exists(), "仍在监听的 socket 不能动");
        assert!(!d.join("vfkit.sock").exists());
        let _ = std::fs::remove_dir_all(&d);
    }

    /// 2026-12-21 M4 真机实证引出：升级后资产变了，老工作副本（6.1 内核 / 无 dbus 的 rootfs）必须重置备，
    /// 否则修复只治新装；≤v0.9.19 置备的老安装没有指纹文件，同样重走；重置备不删旧 rootfs（改名留底、只留一份）。
    #[test]
    fn stale_working_copy_is_reprovisioned_and_old_rootfs_kept_once() {
        let a1 = mac_assets(&tmp("assets_v1"), "v1");
        let a2 = mac_assets(&tmp("assets_v2"), "v2");
        let a3 = mac_assets(&tmp("assets_v3"), "v3");
        let data = tmp("data_reprov");
        let vz = Vz::new();
        let vm = Vz::vm_work_dir(&data);
        let content = |p: &str| std::fs::read_to_string(vm.join(p)).unwrap();

        assert!(!vz.installed(&a1, &data).unwrap(), "没有任何副本 → 未置备");
        vz.provision(&a1, &data).unwrap();
        assert_eq!(content("rootfs.ext4"), "rootfs-v1");
        assert_eq!(content("vmlinuz"), "kernel-v1");
        assert!(vz.installed(&a1, &data).unwrap(), "刚置备 → 已置备");

        // ≤v0.9.19 的老安装形态：rootfs.ext4 在、没有指纹文件 → 必须判未置备
        std::fs::remove_file(vm.join(STAMP_FILE)).unwrap();
        assert!(!vz.installed(&a1, &data).unwrap(), "老安装无指纹 → 未置备");
        vz.provision(&a1, &data).unwrap();

        // 升级：资产换了 → 未置备；重置备后新件就位，旧 rootfs 原样留底
        assert!(!vz.installed(&a2, &data).unwrap(), "资产变了 → 未置备");
        vz.provision(&a2, &data).unwrap();
        assert_eq!(content("rootfs.ext4"), "rootfs-v2");
        assert_eq!(content("vmlinuz"), "kernel-v2");
        assert!(vz.installed(&a2, &data).unwrap());
        assert!(
            !vz.installed(&a1, &data).unwrap(),
            "装回去的旧资产也要能触发重置备"
        );
        let baks = old_backups(&vm);
        assert_eq!(baks.len(), 1, "只留一份：{baks:?}");
        assert_eq!(
            std::fs::read_to_string(vm.join(&baks[0])).unwrap(),
            "rootfs-v1",
            "留底必须是上一份 rootfs 原样"
        );

        // 再升一次：上一份留底让位，仍只有一份，且是 v2
        vz.provision(&a3, &data).unwrap();
        let baks = old_backups(&vm);
        assert_eq!(baks.len(), 1, "{baks:?}");
        assert_eq!(
            std::fs::read_to_string(vm.join(&baks[0])).unwrap(),
            "rootfs-v2"
        );
        assert_eq!(content("rootfs.ext4"), "rootfs-v3");

        // 资产本体丢了（算不出指纹）→ 报错，而不是判已置备拿旧副本起飞
        std::fs::remove_dir_all(&a3.dir).unwrap();
        assert!(vz.installed(&a3, &data).is_err());

        for d in [&a1.dir, &a2.dir, &data] {
            let _ = std::fs::remove_dir_all(d);
        }
    }

    /// 老安装（置备过但无副本）：start 前补齐副本即可，不必重做置备
    #[test]
    fn ensure_work_copy_creates_vm_dir_for_old_install() {
        let a = tmp("assets2");
        let data = tmp("data2");
        let assets = assets_with_vfkit(&a);
        assert!(!Vz::vm_work_dir(&data).exists());
        Vz::ensure_vfkit_work_copy(&assets, &data).unwrap();
        assert!(is_executable(&Vz::vm_work_dir(&data).join("vfkit")).unwrap());
        let _ = std::fs::remove_dir_all(&a);
        let _ = std::fs::remove_dir_all(&data);
    }

    /// 资产未带 vfkit（dev 直跑 dist）：保持原行为，回落 PATH，不报错
    #[test]
    fn no_bundled_vfkit_falls_back_to_path() {
        let a = tmp("assets3");
        let data = tmp("data3");
        let assets = Assets {
            dir: a.clone(),
            wsl_tar: None,
            ext4: None,
            vmlinuz: None,
            initrd: None,
        };
        Vz::ensure_vfkit_work_copy(&assets, &data).unwrap();
        assert_eq!(Vz::vfkit_bin(&assets, &data), PathBuf::from("vfkit"));
        let _ = std::fs::remove_dir_all(&a);
        let _ = std::fs::remove_dir_all(&data);
    }
}
