// 待确认记账 store（v0.9.13）：各会话【等待用户裁决】条目汇到首页，逐项「回复并发送」或
// 「先写草稿再统一发送」回各会话；会话内回复与首页回复都记 replied（via=session|home）。
// 真源服务端 helmopc_webui/confirmations.py；本 store 只做缓存 + 草稿防抖 + 轮询（15s，页面可见时）。
import { create } from 'zustand';
import { api } from '../api/client';
import { toast } from './toasts';

export type ConfirmStatus = 'pending' | 'replied' | 'dismissed';
export interface ConfirmItem {
  id: number; session_id: string; session_title?: string | null; category_id?: number | null;
  question: string; note?: string | null; status: ConfirmStatus;
  draft?: string | null; reply?: string | null; via?: 'home' | 'session' | null;
  reply_turn_id?: number | null; replied_at?: string | null;
  created_at: string; last_seen_at?: string | null; seen_count?: number;
}
export interface SendResult { sent: number; failed: number; sessions: number; results: { id: number; ok: boolean; turn_id?: number; error?: string }[] }

interface ConfirmState {
  pending: ConfirmItem[];
  replied: ConfirmItem[];            // 最近已回复 / 已忽略（账本页「已回复」用；widget 只显示几条）
  pendingCount: number;
  loading: boolean;
  error: string;
  /** 正在输入的草稿（即时值；服务端 draft 是「已存」值，二者合并展示） */
  live: Record<number, string>;
  /** 已存到服务端的草稿 id 集合（「草稿已存」提示） */
  savedAt: Record<number, number>;
  sending: Record<number, boolean>;
  load: () => Promise<void>;
  loadStatus: (status: ConfirmStatus | 'all', sid?: string, category?: number) => Promise<ConfirmItem[]>;
  setDraft: (id: number, text: string) => void;   // 即时更新 + 防抖 600ms PATCH
  flushDraft: (id: number) => Promise<void>;       // 失焦 / 发送前立即落库
  sendOne: (id: number, text?: string) => Promise<boolean>;
  sendAll: (ids?: number[]) => Promise<SendResult | null>;   // ids：只发这些条目（widget 按分类过滤时）
  dismiss: (id: number) => Promise<void>;
  startPolling: () => void;
  stopPolling: () => void;
}

const timers = new Map<number, ReturnType<typeof setTimeout>>();
let pollTimer: ReturnType<typeof setInterval> | null = null;

/** 展示用时间：今天 HH:MM / M-D HH:MM */
export function fmtWhen(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return d.toDateString() === now.toDateString() ? `今天 ${hm}` : `${d.getMonth() + 1}-${d.getDate()} ${hm}`;
}

function strip(s?: string | null) { return (s ?? '').replace(/(\*\*|__|`+)/g, '').trim(); }
export { strip as plainQuestion };

async function patchDraft(id: number, text: string) {
  await api(`/api/confirmations/${id}`, { method: 'PATCH', body: JSON.stringify({ draft: text }) });
  useConfirmations.setState(s => ({ savedAt: { ...s.savedAt, [id]: Date.now() } }));
}

export const useConfirmations = create<ConfirmState>((set, get) => ({
  pending: [], replied: [], pendingCount: 0, loading: false, error: '',
  live: {}, savedAt: {}, sending: {},
  load: async () => {
    set({ loading: true });
    try {
      const d = await api<{ items: ConfirmItem[]; pending_count: number }>('/api/confirmations?status=pending&limit=200');
      const r = await api<{ items: ConfirmItem[] }>('/api/confirmations?status=replied&limit=20').catch(() => ({ items: [] }));
      set({ pending: d.items ?? [], pendingCount: d.pending_count ?? (d.items ?? []).length,
            replied: r.items ?? [], loading: false, error: '' });
    } catch (e) {
      const msg = String(e);
      if (!/^401\b/.test(msg)) set({ loading: false, error: msg });
    }
  },
  loadStatus: async (status, sid, category) => {
    const q = new URLSearchParams({ status, limit: '300' });
    if (sid) q.set('sid', sid);
    if (category != null) q.set('category', String(category));
    const d = await api<{ items: ConfirmItem[] }>(`/api/confirmations?${q}`);
    return d.items ?? [];
  },
  setDraft: (id, text) => {
    set(s => ({ live: { ...s.live, [id]: text } }));
    const t = timers.get(id);
    if (t) clearTimeout(t);
    timers.set(id, setTimeout(() => { timers.delete(id); void patchDraft(id, text).catch(() => {}); }, 600));
  },
  flushDraft: async (id) => {
    const t = timers.get(id);
    if (t) { clearTimeout(t); timers.delete(id); }
    const text = get().live[id];
    if (text === undefined) return;
    try { await patchDraft(id, text); } catch { /* 失败留给发送前的服务端校验 */ }
  },
  sendOne: async (id, text) => {
    set(s => ({ sending: { ...s.sending, [id]: true } }));
    try {
      await get().flushDraft(id);
      const body = text !== undefined ? { text } : {};
      const d = await api<{ item: ConfirmItem; turn_id: number; await_resumed: number }>(
        `/api/confirmations/${id}/reply`, { method: 'POST', body: JSON.stringify(body) });
      toast(`已发送到「${d.item.session_title || d.item.session_id}」` + (d.await_resumed ? `，恢复 ${d.await_resumed} 个定时唤醒` : ''));
      set(s => { const live = { ...s.live }; delete live[id]; return { live }; });
      await get().load();
      return true;
    } catch (e) {
      toast(`发送失败：${e instanceof Error ? e.message : e}`, false);
      return false;
    } finally {
      set(s => { const sending = { ...s.sending }; delete sending[id]; return { sending }; });
    }
  },
  sendAll: async (ids) => {
    try {
      const d = await api<SendResult>('/api/confirmations/send-drafts',
        { method: 'POST', body: JSON.stringify(ids && ids.length ? { ids } : {}) });
      const n = d.results?.length ?? 0;
      for (const r of d.results ?? []) {
        if (r.ok) set(s => { const live = { ...s.live }; delete live[r.id]; return { live }; });
      }
      if (d.sent) toast(`已统一发送 ${d.sent} 条（${d.sessions} 个会话）` + (d.failed ? `，${d.failed} 条失败` : ''));
      const failed = (d.results ?? []).filter(r => !r.ok);
      if (failed.length && !d.sent) toast(`统一发送失败：${failed[0].error ?? ''}`, false);
      await get().load();
      return n ? d : null;
    } catch (e) {
      toast(`统一发送：${e instanceof Error ? e.message : e}`, false);
      return null;
    }
  },
  dismiss: async (id) => {
    try {
      await api(`/api/confirmations/${id}/dismiss`, { method: 'POST', body: '{}' });
      toast('已标记为已过时');
      await get().load();
    } catch (e) { toast(`操作失败：${e instanceof Error ? e.message : e}`, false); }
  },
  startPolling: () => {
    if (pollTimer) return;
    void get().load();
    pollTimer = setInterval(() => {
      if (document.visibilityState === 'visible' && !Object.keys(get().sending).length) void get().load();
    }, 15000);
  },
  stopPolling: () => { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } },
}));

/** 某会话的待确认数（会话头徽标用） */
export const pendingFor = (sid: string | undefined) =>
  sid ? useConfirmations.getState().pending.filter(x => x.session_id === sid).length : 0;
