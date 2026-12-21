/** GLM Coding Plan 额度：GET /api/quota/coding-plan → 侧栏底栏「累计 tokens ↔ 额度剩余」
 *  30s 轮换显示（2026-12-21 用户需求：配置用了 Coding Plan 时才轮换，否则只显示 token）。
 *
 *  数据源是智谱监控接口（服务端 integrations/coding_plan.py 代理，响应不含密钥）：
 *  端点 host 不在 bigmodel.cn / api.z.ai → reason=not_coding_plan（服务端不出网，这里不轮换）。
 *  拉取节奏跟服务端缓存同拍：ok 60s；not_coding_plan / no_plan 10 分钟；其它失败 2 分钟。 */
import { useEffect, useRef, useState } from 'react';
import { api } from '../api/client';

export interface QuotaWindow {
  /** h=小时窗（number=5 即 5 小时）w=周 m=月（联网工具配额）other=未识别 */
  kind: 'h' | 'w' | 'm' | 'other';
  type: string;
  unit: number | null;
  number: number;
  used_pct: number;
  remaining_pct: number;
  used: number | null;
  total: number | null;
  remaining: number | null;
  /** epoch ms */
  reset_at: number | null;
  details: { model: string; usage: number }[];
}

export interface QuotaSnapshot {
  ok: boolean;
  reason: string;
  plan: string;
  host: string;
  windows: QuotaWindow[];
  fetched_at: number | null;
  age_s: number | null;
  cached: boolean;
  detail?: string;
}

const NEXT_MS: Record<string, number> = {
  not_coding_plan: 600_000, no_plan: 600_000, no_endpoint: 600_000,
};

/** 剩余百分比 → 档位（≤5% 红 / ≤20% 黄 / 其余正常） */
export function quotaLevel(remainingPct: number | null | undefined): 'crit' | 'warn' | 'ok' {
  if (remainingPct == null) return 'ok';
  if (remainingPct <= 5) return 'crit';
  if (remainingPct <= 20) return 'warn';
  return 'ok';
}

/** 短标签：5h / 周 / 月 / 限额 */
export function quotaShortLabel(w: QuotaWindow): string {
  if (w.kind === 'h') return `${w.number || 5}h`;
  if (w.kind === 'w') return w.number > 1 ? `${w.number}周` : '周';
  if (w.kind === 'm') return w.number > 1 ? `${w.number}月` : '月';
  return '限额';
}

/** 全称：5 小时窗 / 周窗 / 月窗（联网工具） */
export function quotaLongLabel(w: QuotaWindow): string {
  if (w.kind === 'h') return `${w.number || 5} 小时窗`;
  if (w.kind === 'w') return `${w.number > 1 ? w.number : ''}周窗`;
  if (w.kind === 'm') return `${w.number > 1 ? w.number : ''}月窗${w.details.length ? '（联网工具）' : ''}`;
  return '限额';
}

/** 重置时刻：当天显示 HH:MM，跨天带月日；缺失 → '' */
export function fmtReset(ms: number | null | undefined): string {
  if (!ms) return '';
  const d = new Date(ms);
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const hm = d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' });
  return sameDay ? hm : `${d.getMonth() + 1}-${d.getDate()} ${hm}`;
}

/** 悬浮说明：「GLM Coding Plan（MAX）额度剩余 · 5 小时窗 83%（18:38 重置）· …」 */
export function quotaTitle(s: QuotaSnapshot): string {
  const parts = s.windows.map(w => {
    const n = `${quotaLongLabel(w)} ${Math.round(w.remaining_pct)}%`;
    const amt = w.used != null && w.total != null ? `（${w.remaining ?? w.total - w.used}/${w.total}）` : '';
    const r = w.reset_at ? `，${fmtReset(w.reset_at)} 重置` : '';
    return n + amt + r;
  });
  const head = `GLM Coding Plan${s.plan ? `（${s.plan}）` : ''} 额度剩余`;
  const upd = s.fetched_at ? `· 更新 ${new Date(s.fetched_at * 1000).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}` : '';
  return [head, ...parts, upd, '点击到管理中心的成本分析'].filter(Boolean).join(' · ');
}

export function useCodingPlanQuota(): QuotaSnapshot | null {
  const [snap, setSnap] = useState<QuotaSnapshot | null>(null);
  const latest = useRef<QuotaSnapshot | null>(null);   // 事件回调里读最新快照，不重建定时器链
  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = async () => {
      let next = 120_000;
      try {
        const d = await api<QuotaSnapshot>('/api/quota/coding-plan');
        if (!alive) return;
        latest.current = d;
        setSnap(d);
        next = d.ok ? 60_000 : (NEXT_MS[d.reason] ?? 120_000);
      } catch { /* 401 由 api() 派发登录门兜底；其它错误静默，稍后再试 */ }
      if (alive) timer = setTimeout(() => void load(), next);
    };
    void load();
    // 标签页切回来：数据过保质期就立刻刷一次（后台标签的定时器会被浏览器节流到分钟级）
    const onVis = () => {
      const s = latest.current;
      if (document.visibilityState !== 'visible' || !s || !s.ok) return;
      if (s.fetched_at && Date.now() / 1000 - s.fetched_at > 90) {
        clearTimeout(timer);
        void load();
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      alive = false;
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, []);
  return snap;
}
