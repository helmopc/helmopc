// 引导编排：资产→provision→启动→健康→token→导航。任何一步失败落
// Error 态（splash 显示 + 重试按钮重入本函数）。
use crate::splash::{self, Phase};
use anyhow::{Context, Result};
use loadn_shell_core::{assets, vm};
use std::path::PathBuf;
use std::io::Write;
use std::time::Duration;
use tauri::{AppHandle, Manager, Url};

pub fn run(app: AppHandle) {
    if let Err(e) = try_run(&app) {
        splash::phase(&app, &Phase::Error { msg: format!("{e:#}") });
    }
}

/// 最小日志：写 /tmp/loadn-desktop-vm.log（与 vz.rs 同文件，真机联调的生命线）
/// 日志里不落 token：`token=<…>`（URL 查询串）一律打码——首版 page-load 日志把 token 写进了文件
pub(crate) fn log_line(msg: &str) {
    let redacted = match msg.find("token=") {
        Some(i) => {
            let start = i + "token=".len();
            let end = msg[start..].find(|c: char| !(c.is_ascii_alphanumeric() || c == '-' || c == '_'))
                .map(|n| start + n)
                .unwrap_or(msg.len());
            format!("{}<redacted>{}", &msg[..start], &msg[end..])
        }
        None => msg.to_string(),
    };
    let _ = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(std::env::temp_dir().join("loadn-desktop-vm.log"))
        .and_then(|mut f| writeln!(f, "{redacted}"));
}

fn try_run(app: &AppHandle) -> Result<()> {
    // 首跑装配全局句柄（重试复用——Box 不可克隆；OnceLock set 失败即已装配）
    let _ = crate::PROVIDER.set(vm::provider()?);
    let provider = crate::PROVIDER.get().expect("PROVIDER 刚 set，不可能空");

    splash::phase(app, &Phase::DetectingAssets);
    let resource = app.path().resource_dir().ok();
    let exe = std::env::current_exe().unwrap_or_else(|_| PathBuf::from("."));
    let a = assets::locate(&assets::default_roots(resource.as_deref(), &exe))
        .context("定位 VM 资产失败")?;
    let data_dir: PathBuf = app
        .path()
        .app_local_data_dir()
        .context("解析本地数据目录失败")?
        .join("vm");
    std::fs::create_dir_all(&data_dir)?;

    if !provider.installed(&a, &data_dir)? {
        splash::phase(app, &Phase::Provisioning);
        provider.provision(&a, &data_dir)?;
    }
    splash::phase(app, &Phase::Starting);
    provider.start(&a, &data_dir)?;

    splash::phase(app, &Phase::WaitingHealth { elapsed_s: 0, note: "等 token 落地".into() });
    // 先经 exec 通道等 token 落地（首启含 venv 离线装配，需数分钟），再带
    // token 探活——W0 之下 /api/health 同样要鉴权，无凭证的探测只会 401 循环
    //
    // 2026-12-21 M4 真机实证（「174s 始终不显示界面」）：exec 服务比 loadn-vm-start.sh 早起来，
    // 首次读 token 时 config.yaml 还不存在，sed 的报错文本被 stderr 合并进 stdout，
    // 被当成「非空 token」**缓存后再也不重读** → 之后每 5s 一次 401 直到 300s 超时。
    // 修：① token 必须长得像 token（字母数字 - _ ，20–200 字符）才算落地；② 同一 token
    // 连续 3 次探活失败就丢掉重读（服务重启换 token 的场景也能自愈）；③ 卡在哪一步写进 splash。
    let read_token = || {
        provider
            .exec_stdout(
                "sed -n 's/^  token: \"\\(.*\\)\"/\\1/p' /home/loadn/.loadn-data/config.yaml",
            )
            .unwrap_or_default()
    };
    let plausible = |t: &str| {
        (20..=200).contains(&t.len())
            && t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
    };
    let mut token = String::new();
    let mut ok = false;
    let mut fails_with_token = 0u8;
    let mut health_errs = 0u8;
    for i in 0..150u16 {
        if token.is_empty() {
            let raw = read_token();
            let cand = raw.trim();
            if plausible(cand) {
                token = cand.to_string();
                fails_with_token = 0;
            } else {
                let hint = if cand.is_empty() {
                    "等 token 落地（config.yaml 未生成）"
                } else {
                    "token 读取异常（exec 通道输出不是 token）"
                };
                splash::phase(app, &Phase::WaitingHealth { elapsed_s: (i + 1) * 2, note: hint.into() });
                if !cand.is_empty() {
                    log_line(&format!("token 读取异常：前 40 字符 {:?}", &cand.chars().take(40).collect::<String>()));
                }
                std::thread::sleep(Duration::from_secs(2));
                continue;
            }
        }
        match provider.healthy(&token) {
            Ok(true) => {
                ok = true;
                break;
            }
            Ok(false) => {
                fails_with_token += 1;
                let note = "探活返回 401/非预期（token 不匹配）";
                if fails_with_token == 1 { log_line(note); }
                splash::phase(app, &Phase::WaitingHealth { elapsed_s: (i + 1) * 2, note: note.into() });
                if fails_with_token >= 3 {
                    token.clear(); // 丢掉缓存重读（服务可能换了 token）
                    fails_with_token = 0;
                }
            }
            Err(e) => {
                if health_errs == 0 { log_line(&format!("探活出错：{e:#}")); }
                health_errs += 1;
                splash::phase(app, &Phase::WaitingHealth { elapsed_s: (i + 1) * 2, note: "探活超时/连接失败（中继未就绪）".into() });
            }
        }
        std::thread::sleep(Duration::from_secs(2));
    }
    if !ok {
        anyhow::bail!(
            "执行域 300 秒未就绪（最后状态：{}）——重试或查看 VM 日志",
            if token.is_empty() { "token 未落地（config.yaml 未生成 / exec 通道无输出）".to_string() }
            else { "token 已落地但 /api/health 不通或 401".to_string() }
        );
    }

    // token → 一次性 URL 注入（前端 client.ts 已支持 ?token= 引导）
    let url = Url::parse(&format!("{}/?token={}", provider.endpoint(), token))?;
    app.get_webview_window("main")
        .context("主窗口缺失")?
        .navigate(url)?;
    log_line("已导航到执行域 UI（带 token；日志不记 token）");
    splash::phase(app, &Phase::Ready);
    Ok(())
}
