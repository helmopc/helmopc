// VM 资产定位与完整性校验。rootfs 资产是安全边界的交付物（VM 里的整个
// 执行域），SHA256SUMS 由 build-rootfs.sh 在 CI 侧生成，壳首启必验。
// 与 Tauri 解耦：调用方给候选目录列表（bin 侧从 resource_dir/env/exe 推导）。
use anyhow::{bail, Context, Result};
use sha2::{Digest, Sha256};
use std::fs;
use std::path::{Path, PathBuf};

pub struct Assets {
    /// 资产目录（dev=仓库 desktop/image/dist，安装包=resource_dir/vm-assets）
    pub dir: PathBuf,
    /// win：`wsl --import` 的 rootfs tarball
    pub wsl_tar: Option<PathBuf>,
    /// mac：ext4 root 盘 + 直启内核件
    pub ext4: Option<PathBuf>,
    pub vmlinuz: Option<PathBuf>,
    pub initrd: Option<PathBuf>,
}

impl Assets {
    /// 当前平台所需的一套是否齐
    pub fn complete_for_current_os(&self) -> bool {
        match std::env::consts::OS {
            "windows" => self.wsl_tar.is_some(),
            "macos" => self.ext4.is_some() && self.vmlinuz.is_some() && self.initrd.is_some(),
            _ => false,
        }
    }

    /// 资产指纹：本平台启动件（mac：vmlinuz / initrd / ext4 root 盘）的内容摘要，置备时写进
    /// 工作目录（vz.rs `vm/assets.fingerprint`），启动时比对——升级后任一件变了、或老安装
    /// 根本没有指纹 → 不算「已置备」，重走置备。
    ///
    /// 2026-12-21 M4/macOS 27.2.1 真机实证引出：v0.9.20 修的五条根因有三条在资产里（6.12 内核、
    /// 带 virtio_console 的 initrd、带 dbus 的 rootfs），而置备只认 `rootfs.ext4` 存在——老用户升级后
    /// 壳照旧拿旧件起飞，等于没修。
    ///
    /// 随包形态直接取 **已校验过** 的 SHA256SUMS 行（零额外哈希）；dev 直跑无清单则现算（流式）。
    /// 缺件记 `-`（指纹长度与字段数恒定，不会因缺件与别的组合撞上）。
    pub fn fingerprint(&self) -> Result<String> {
        let manifest = read_manifest(&self.dir)?;
        let mut out = String::new();
        for (label, part) in [
            ("vmlinuz", &self.vmlinuz),
            ("initrd", &self.initrd),
            ("ext4", &self.ext4),
            ("wsl_tar", &self.wsl_tar),
        ] {
            let sum = match part {
                Some(p) => {
                    let name = p
                        .file_name()
                        .map(|n| n.to_string_lossy().to_string())
                        .unwrap_or_default();
                    match manifest.iter().find(|(n, _)| *n == name) {
                        Some((_, s)) => s.clone(),
                        None => sha256_file(p)?,
                    }
                }
                None => "-".to_string(),
            };
            out.push_str(&format!("{label}={sum}\n"));
        }
        Ok(out)
    }
}

/// 清单行（文件名, 小写十六进制 sha256）；无清单 = 空 Vec（dev 直跑 dist）
fn read_manifest(dir: &Path) -> Result<Vec<(String, String)>> {
    let mut out = Vec::new();
    for e in fs::read_dir(dir)?.flatten() {
        if !e.file_name().to_string_lossy().starts_with("SHA256SUMS-") {
            continue;
        }
        let text = fs::read_to_string(e.path()).context("读 SHA256SUMS")?;
        for line in text.lines() {
            if let Some((sum, name)) = line.split_once(char::is_whitespace) {
                out.push((name.trim().to_string(), sum.trim().to_string()));
            }
        }
    }
    Ok(out)
}

/// 文件 sha256（流式：rootfs 资产 500MB+，不整体读进内存）
fn sha256_file(path: &Path) -> Result<String> {
    let mut f = fs::File::open(path).with_context(|| format!("打开资产 {}", path.display()))?;
    let mut hasher = Sha256::new();
    std::io::copy(&mut f, &mut hasher).with_context(|| format!("读取资产 {}", path.display()))?;
    Ok(hex::encode(hasher.finalize()))
}

/// 候选资产目录（优先级序）：给定 resource 根 + LOADN_VM_ASSETS 覆盖 +
/// 从 exe 向上找仓库 desktop/image/dist（dev 直跑形态）。
pub fn default_roots(resource_dir: Option<&Path>, exe: &Path) -> Vec<PathBuf> {
    let mut roots = Vec::new();
    if let Some(p) = resource_dir {
        roots.push(p.join("vm-assets"));
    }
    if let Ok(p) = std::env::var("LOADN_VM_ASSETS") {
        roots.push(PathBuf::from(p));
    }
    let mut cur = exe.to_path_buf();
    for _ in 0..6 {
        if let Some(parent) = cur.parent() {
            cur = parent.to_path_buf();
            roots.push(cur.join("image").join("dist"));
        }
    }
    roots
}

pub fn locate(roots: &[PathBuf]) -> Result<Assets> {
    for root in roots {
        let Ok(rd) = fs::read_dir(root) else { continue };
        let mut a = Assets {
            dir: root.clone(),
            wsl_tar: None,
            ext4: None,
            vmlinuz: None,
            initrd: None,
        };
        for e in rd.flatten() {
            let name = e.file_name();
            let n = name.to_string_lossy();
            if n.starts_with("rootfs-wsl-") && n.ends_with(".tar.gz") {
                a.wsl_tar = Some(e.path());
            } else if n.starts_with("rootfs-ext4-") && n.ends_with(".raw.gz") {
                a.ext4 = Some(e.path());
            } else if n.starts_with("vmlinuz-") {
                a.vmlinuz = Some(e.path());
            } else if n.starts_with("initrd-") {
                a.initrd = Some(e.path());
            }
        }
        if a.complete_for_current_os() {
            verify(&a)?;
            return Ok(a);
        }
    }
    bail!(
        "未找到当前平台（{}）的 VM rootfs 资产：期望目录含 rootfs-wsl-*.tar.gz（win）\
         或 rootfs-ext4-*.tar.gz + vmlinuz-* + initrd-*（mac）",
        std::env::consts::OS
    );
}

/// SHA256SUMS-*.txt 存在则逐文件校验（缺失仅跳过——dev 直跑 dist 无清单）。
/// 流式哈希：rootfs 资产 500MB+，此前 `fs::read` 整体进内存，每次启动一个内存峰值。
fn verify(a: &Assets) -> Result<()> {
    for (name, sum) in read_manifest(&a.dir)? {
        let path = a.dir.join(&name);
        if !path.exists() {
            continue; // 清单覆盖双平台，本平台没有的文件跳过
        }
        let actual = sha256_file(&path)?;
        if actual != sum {
            bail!("资产完整性校验失败：{name} 期望 {sum} 实得 {actual}");
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn locate_rejects_empty_roots() {
        assert!(locate(&[]).is_err());
    }

    #[test]
    fn default_roots_includes_env_override() {
        std::env::set_var("LOADN_VM_ASSETS", "/tmp/loadn-test-assets");
        let roots = default_roots(None, Path::new("/opt/app/shell"));
        assert!(roots.contains(&PathBuf::from("/tmp/loadn-test-assets")));
        std::env::remove_var("LOADN_VM_ASSETS");
    }

    fn tmp(tag: &str) -> PathBuf {
        let d =
            std::env::temp_dir().join(format!("loadn-assets-test-{}-{}", std::process::id(), tag));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        d
    }

    fn sum(p: &Path) -> String {
        hex::encode(Sha256::digest(fs::read(p).unwrap()))
    }

    /// 一套 mac 形态的最小资产（三个小文件），可选带 SHA256SUMS 清单
    fn mac_assets(dir: &Path, kernel: &str, with_manifest: bool) -> Assets {
        let vml = dir.join("vmlinuz-test-arm64");
        let ird = dir.join("initrd-test-arm64.img");
        let ext = dir.join("rootfs-ext4-test-arm64.raw.gz");
        fs::write(&vml, format!("kernel-{kernel}")).unwrap();
        fs::write(&ird, "initrd").unwrap();
        fs::write(&ext, b"\x1f\x8brootfs").unwrap();
        if with_manifest {
            let text = format!(
                "{}  {}\n{}  {}\n{}  {}\n",
                sum(&vml),
                vml.file_name().unwrap().to_str().unwrap(),
                sum(&ird),
                ird.file_name().unwrap().to_str().unwrap(),
                sum(&ext),
                ext.file_name().unwrap().to_str().unwrap()
            );
            fs::write(dir.join("SHA256SUMS-test-arm64.txt"), text).unwrap();
        }
        Assets {
            dir: dir.to_path_buf(),
            wsl_tar: None,
            ext4: Some(ext),
            vmlinuz: Some(vml),
            initrd: Some(ird),
        }
    }

    /// 2026-12-21 M4 真机实证引出（升级自愈的依据）：指纹只跟资产内容走——
    /// 有无清单等价、内核换了就变；缺件位恒定。
    #[test]
    fn fingerprint_follows_content_with_or_without_manifest() {
        let no_manifest = mac_assets(&tmp("fp_a"), "6.1", false);
        let with_manifest = mac_assets(&tmp("fp_b"), "6.1", true);
        let fp = no_manifest.fingerprint().unwrap();
        assert_eq!(
            fp,
            with_manifest.fingerprint().unwrap(),
            "随包（取清单）与 dev（现算）必须同指纹"
        );
        assert_eq!(fp.lines().count(), 4, "{fp}");
        assert!(fp.contains("wsl_tar=-\n"), "缺件位恒定：{fp}");
        assert!(fp.starts_with(&format!(
            "vmlinuz={}\n",
            sum(no_manifest.vmlinuz.as_ref().unwrap())
        )));

        let newer = mac_assets(&tmp("fp_c"), "6.12", true);
        assert_ne!(fp, newer.fingerprint().unwrap(), "内核换了指纹必须变");
        assert!(
            newer.fingerprint().unwrap().starts_with("vmlinuz=")
                && !newer.fingerprint().unwrap().contains("kernel-6.12")
        );
    }

    /// 清单在、内容被改 → 校验必须红（流式哈希替代 fs::read 后语义不变）
    #[test]
    fn verify_rejects_tampered_asset() {
        let a = mac_assets(&tmp("verify"), "6.12", true);
        verify(&a).unwrap();
        fs::write(a.initrd.as_ref().unwrap(), "tampered").unwrap();
        let err = verify(&a).unwrap_err().to_string();
        assert!(err.contains("完整性校验失败"), "{err}");
    }
}
