// 引导阶段模型：Rust 侧唯一对前端的暴露面（splash 页监听事件渲染；就绪后
// 整窗导航去 VM UI，splash 使命结束）。
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

// 2026-12-21 真机实证：serde 枚举缺省是外部标签（{"WaitingHealth":{"elapsed_s":174}}），而 splash 页按
// p.type 判分支 → 永远落到 JSON.stringify，用户看到的就是裸 JSON（「始终不显示界面」）。
// 改内部标签 {"type":"WaitingHealth",…}，字段名 snake_case 与前端一致。
#[derive(Serialize, Deserialize, Clone, Debug)]
#[serde(tag = "type")]
pub enum Phase {
    /// 定位/校验 rootfs 资产
    DetectingAssets,
    /// 首装（wsl --import / ext4 工作副本）
    Provisioning,
    /// 启动 VM（WSL 发行区 / vfkit）
    Starting,
    /// 轮询 /api/health（note = 卡在哪一步：等 token 落地 / 探活 401 / 探活超时…）
    WaitingHealth { elapsed_s: u16, note: String },
    Ready,
    Error { msg: String },
}

pub fn phase(app: &AppHandle, p: &Phase) {
    let _ = app.emit("shell://phase", p);
}
