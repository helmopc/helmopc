// 管理中心各 tab 共享的类型与小件（AdminPanel 拆分沉淀，v0.6.12）
// AC-2.3：'egress' 流量 tab 并入安全 tab 出口卡（AdminTab 收窄，旧深链 App.tsx 落 security）
export type AdminTab = 'skills' | 'tools' | 'settings' | 'schedules' | 'routines' | 'webhooks' | 'memory' | 'activity' | 'cost' | 'security' | 'resources' | 'tasks' | 'system';

export interface SkillItem {
  name: string; description: string; mtime: string; disabled: boolean;
  source?: { via: string; repo?: string; subpath?: string; installed_at?: string };
  pinned?: boolean;      // 七轮：供应链锁状态（外部 skill 受 rug-pull 防护）
  lock_ok?: boolean;     // false=哈希不匹配——引擎已拒索引（页面仍显示）
}
export interface McpServer { name: string; spec: Record<string, any>; sessions_overriding: number; session_only?: boolean }
export interface ProfileTools { name: string; description: string; disallowed_tools: string[] }


export function withQ(url: string): string {
  const t = new URLSearchParams(location.search).get('token');
  return t ? url + (url.includes('?') ? '&' : '?') + 'token=' + encodeURIComponent(t) : url;
}


/** ISO 时间串（服务端一律 UTC，如 2026-12-18T20:41:19+00:00）→ 浏览器本地时间，形状不变。
 *  LB-026 / LB-018：此前系统页 / Webhook 卡片对原串 slice()，把 UTC 当本地时间直出
 *  （东八区差 8 小时）。默认 YYYY-MM-DD HH:mm:ss；year:false 去年、seconds:false 去秒。
 *  空 → ''（调用方自决占位）；解析失败 → 原串。 */
export function fmtLocalTime(
  iso: string | null | undefined,
  opts: { year?: boolean; seconds?: boolean } = {},
): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const p = (n: number) => String(n).padStart(2, '0');
  const md = `${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  const hm = `${p(d.getHours())}:${p(d.getMinutes())}`;
  const date = opts.year === false ? md : `${d.getFullYear()}-${md}`;
  return opts.seconds === false ? `${date} ${hm}` : `${date} ${hm}:${p(d.getSeconds())}`;
}
