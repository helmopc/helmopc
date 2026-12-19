// 首页 widget 登记表（v0.9.12）。
// 拓展点：新增 widget = 在本文件 WIDGETS 数组加一项（type / title / desc / defaultSize / min / max /
// defaultProps / Component），别处不用改——HomePage 的「添加组件」面板、属性表单、服务端白名单
// （helmopc_webui/api/routes/home.py::HOME_WIDGET_TYPES，新增时同步加一项）都按本表驱动。
// 数据源全部用现成接口；加载失败按全站口径「<模块>加载失败：<原因>」+「重试」（.admin-msg.err），
// 401 交登录门不显示；空态有文案。
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { api, fmtBytes } from '../../api/client';
import { useStore } from '../../stores/sessions';
import type { SessionInfo, ArtifactInfo } from '../../stores/sessions';
import { setDraft } from '../../stores/drafts';
import { toast } from '../../stores/toasts';
import { useConfirmations } from '../../stores/confirmations';
import type { ConfirmItem } from '../../stores/confirmations';
import { ConfirmItemCard } from '../confirm/ConfirmItem';

export interface WidgetProps { id: string; props: Record<string, unknown>; editing: boolean }
export interface WidgetDef {
  type: string; title: string; desc: string;
  defaultSize: { w: number; h: number }; minW: number; maxW: number; minH: number; maxH: number;
  defaultProps: Record<string, unknown>;
  Component: (p: WidgetProps) => ReactNode;
}

const is401 = (e: unknown) => e instanceof Error && /^401\b/.test(e.message);

/** 拉取壳：loading / 错误（红字 + 重试）/ 正常渲染。401 静默（登录门兜底）。 */
function useFetch<T>(path: string | null): { data: T | null; error: string; retry: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!path) return;
    let stop = false;
    (async () => {
      try {
        const d = await api<T>(path);
        if (!stop) { setData(d); setError(''); }
      } catch (e) {
        if (stop || is401(e)) return;
        setError(String(e));
      }
    })();
    return () => { stop = true; };
  }, [path, tick]);
  return { data, error, retry: () => setTick(t => t + 1) };
}

function Empty({ text }: { text: string }) {
  return <div className="panel-empty">{text}</div>;
}

function LoadError({ prefix, err, onRetry }: { prefix: string; err: string; onRetry: () => void }) {
  return (
    <div className="admin-msg err">{prefix}加载失败：{err}
      <button className="link" style={{ marginLeft: 8 }} onClick={onRetry}>重试</button>
    </div>
  );
}

function openSession(sid: string) { void useStore.getState().openSession(sid); }

// ---------------------------------------------------------------- 快速开始
const QUICK_PROMPTS: { key: string; label: string; hint: string; prompt: string }[] = [
  { key: 'research', label: '深度研究', hint: '多轮搜索 + 交叉验证 + 引用审计',
    prompt: '请对这个主题做深度研究：先列出要回答的 3–5 个子问题，多渠道搜索并交叉验证关键事实，最后给出带引用来源的结构化报告。\n\n主题：' },
  { key: 'code', label: '编程分析', hint: '独立工作区写码执行 + 测试',
    prompt: '请在这个任务的工作区里完成下面的编程任务：先读现有代码再动手，改完跑测试并贴出结果，最后给出改了哪些文件。\n\n任务：' },
  { key: 'write', label: '写作/整理', hint: '提纲 → 初稿 → 产物导出 md/html/docx',
    prompt: '请帮我完成下面的写作任务：先给提纲让我确认，再写初稿，最后导出为 markdown 产物。\n\n需求：' },
  { key: 'ops', label: '巡检/运维', hint: '只读核对生产状态并出清单',
    prompt: '请只读巡检当前环境：核对服务状态、最近错误日志和磁盘空间，列出发现的问题与建议，不要做任何修改。\n\n范围：' },
];

function QuickWidget({ props }: WidgetProps) {
  const keys = Array.isArray(props.templates) ? (props.templates as string[]) : QUICK_PROMPTS.map(q => q.key);
  const items = QUICK_PROMPTS.filter(q => keys.includes(q.key));
  const start = async (prompt: string) => {
    try {
      const st = useStore.getState();
      const s = await st.createSession({});
      setDraft(s.id, prompt);            // 模板提示词落到输入框草稿：用户补全主题再发
      await st.openSession(s.id);
    } catch (e) { toast(String(e), false); }
  };
  return (
    <div className="hw-quick">
      {items.map(q => (
        <button key={q.key} className="hw-quick-btn" onClick={() => void start(q.prompt)}>
          <b>{q.label}</b><span>{q.hint}</span>
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- 最近任务
function RecentWidget({ props }: WidgetProps) {
  const sessions = useStore(s => s.sessions);
  const limit = Math.max(1, Math.min(20, Number(props.limit) || 5));
  const rows = sessions
    .filter(s => s.status !== 'archived')
    .sort((a, b) => (b.updated_at ?? '').localeCompare(a.updated_at ?? ''))
    .slice(0, limit);
  if (!rows.length) return <Empty text="暂无任务" />;
  return (
    <ul className="hw-list">
      {rows.map(s => (
        <li key={s.id}>
          <button className="hw-row" onClick={() => openSession(s.id)} title={s.title}>
            <span className="hw-dot" data-status={s.active_turn?.status ?? s.status} />
            <span className="hw-title">{s.title || '（未命名）'}</span>
            <span className="hw-time">{fmtTime(s.updated_at)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

function fmtTime(iso?: string): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const hm = `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
  return sameDay ? hm : `${d.getMonth() + 1}-${d.getDate()} ${hm}`;
}

// ---------------------------------------------------------------- 置顶产物
function ArtifactsWidget({ props }: WidgetProps) {
  const sessions = useStore(s => s.sessions);
  const limit = Math.max(1, Math.min(20, Number(props.limit) || 6));
  const [items, setItems] = useState<{ sid: string; a: ArtifactInfo }[]>([]);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  const pinnedSids = sessions.filter(s => s.pinned && s.status !== 'archived').slice(0, 8).map(s => s.id);
  useEffect(() => {
    let stop = false;
    (async () => {
      try {
        const out: { sid: string; a: ArtifactInfo }[] = [];
        for (const sid of pinnedSids) {
          try {
            const d = await api<{ artifacts: ArtifactInfo[] }>(`/api/sessions/${encodeURIComponent(sid)}/artifacts`);
            for (const a of d.artifacts ?? []) if (a.pinned) out.push({ sid, a });
          } catch (e) { if (is401(e)) return; /* 单会话失败不影响其它 */ }
        }
        if (!stop) { setItems(out.slice(0, limit)); setError(''); }
      } catch (e) { if (!stop && !is401(e)) setError(String(e)); }
    })();
    return () => { stop = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pinnedSids.join('|'), limit, tick]);
  if (error) return <LoadError prefix="置顶产物" err={error} onRetry={() => setTick(t => t + 1)} />;
  if (!pinnedSids.length) return <Empty text="没有置顶的任务——在左侧「置顶关注」里钉几个任务，关键交付物会出现在这里" />;
  if (!items.length) return <Empty text="置顶任务里还没有钉住的产物" />;
  return (
    <ul className="hw-list">
      {items.map(({ sid, a }) => (
        <li key={`${sid}-${a.id}`}>
          <button className="hw-row" onClick={() => openSession(sid)} title={a.summary ?? a.path}>
            <span className="hw-title">{a.title || a.path}</span>
            <span className="hw-time">{fmtBytes(a.size)}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- 定时任务
interface SchedList { schedules: SchedRow[]; done_retain_days?: number }
interface SchedRow { id: number; session_id: string; session_title?: string | null; cron_desc?: string | null; every_s?: number | null; due_at?: string | null; status: string }
function ScheduleWidget({ props }: WidgetProps) {
  const limit = Math.max(1, Math.min(20, Number(props.limit) || 6));
  const { data, error, retry } = useFetch<SchedList>('/api/schedules');
  if (error) return <LoadError prefix="定时任务" err={error} onRetry={retry} />;
  if (!data) return <Empty text="加载中…" />;
  const rows = [...(data.schedules ?? [])].filter(r => r.status === 'active').sort((a, b) => (a.due_at ?? '').localeCompare(b.due_at ?? '')).slice(0, limit);
  if (!rows.length) return <Empty text="没有启用中的定时任务" />;
  return (
    <ul className="hw-list">
      {rows.map(r => (
        <li key={r.id}>
          <button className="hw-row" onClick={() => openSession(r.session_id)} title={r.session_title ?? ''}>
            <span className="hw-dot" data-status="scheduled" />
            <span className="hw-title">{r.session_title || r.session_id || '（任务已删除）'}</span>
            <span className="hw-time">{r.cron_desc || (r.every_s ? `每 ${Math.round(r.every_s / 60)} 分` : '')}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- 成本概览
interface CostTotals { totals: { cost_cli_usd: number; cost_api_usd: number; plan_credits: number; turns: number; sessions: number } }
function CostWidget(_p: WidgetProps) {
  const { data, error, retry } = useFetch<CostTotals>('/api/stats/cost?days=7');
  if (error) {
    if (/^403\b/.test(error)) return <Empty text="成本数据仅管理员可见" />;
    return <LoadError prefix="成本概览" err={error} onRetry={retry} />;
  }
  if (!data) return <Empty text="加载中…" />;
  const t = data.totals;
  return (
    <div className="hw-stats">
      <div><span>API 成本（7 天）</span><b>${Number(t.cost_api_usd ?? 0).toFixed(2)}</b></div>
      <div><span>Coding Plan 积分</span><b>{Number(t.plan_credits ?? 0).toFixed(0)}</b></div>
      <div><span>轮次 / 任务</span><b>{t.turns} / {t.sessions}</b></div>
    </div>
  );
}

// ---------------------------------------------------------------- 团队任务单
interface TeamTasks { source: string; tasks: { id: string; title: string; status: string }[] }
function TeamWidget({ props }: WidgetProps) {
  const sessions = useStore(s => s.sessions);
  const limit = Math.max(1, Math.min(20, Number(props.limit) || 5));
  const teamSids = sessions.filter(s => s.profile === 'team' && s.status !== 'archived').slice(0, 3).map(s => ({ id: s.id, title: s.title }));
  const [st, setSt] = useState<{ sid: string; title: string; data: TeamTasks } | null>(null);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let stop = false;
    (async () => {
      for (const s of teamSids) {
        try {
          const d = await api<TeamTasks>(`/api/team/tasks?sid=${encodeURIComponent(s.id)}`);
          if (d.source !== 'none' && !stop) { setSt({ sid: s.id, title: s.title, data: d }); setError(''); return; }
        } catch (e) { if (is401(e)) return; if (!stop) setError(String(e)); }
      }
      if (!stop) setSt(null);
    })();
    return () => { stop = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [teamSids.map(s => s.id).join('|'), tick]);
  if (error) return <LoadError prefix="团队任务单" err={error} onRetry={() => setTick(t => t + 1)} />;
  if (!teamSids.length) return <Empty text="没有团队会话" />;
  if (!st) return <Empty text="团队会话里还没有任务单" />;
  const counts: Record<string, number> = {};
  for (const t of st.data.tasks) counts[t.status] = (counts[t.status] ?? 0) + 1;
  return (
    <div className="hw-team">
      <div className="hw-stats">
        {['todo', 'doing', 'review', 'blocked', 'done'].filter(k => counts[k]).map(k => (
          <div key={k}><span>{k}</span><b>{counts[k]}</b></div>))}
      </div>
      <ul className="hw-list">
        {st.data.tasks.slice(0, limit).map(t => (
          <li key={t.id}>
            <button className="hw-row" onClick={() => openSession(st.sid)} title={st.title}>
              <span className="hw-dot" data-status={t.status} />
              <span className="hw-title">{t.id} {t.title}</span>
              <span className="hw-time">{t.status}</span>
            </button>
          </li>))}
      </ul>
    </div>
  );
}

// ---------------------------------------------------------------- 系统状态
interface Health { release: { version?: string; git_sha?: string; built_at?: string; schema_rev?: number; python_version?: string }; claude_version?: string; default_engine?: string; disk_free_gb?: number; engines?: unknown }
function SystemWidget(_p: WidgetProps) {
  const { data, error, retry } = useFetch<Health>('/api/health');
  if (error) return <LoadError prefix="系统状态" err={error} onRetry={retry} />;
  if (!data) return <Empty text="加载中…" />;
  const r = data.release ?? ({} as Health['release']);
  const engines = Array.isArray(data.engines) ? data.engines.length
    : (data.engines && typeof data.engines === 'object' ? Object.keys(data.engines as object).length : null);
  return (
    <div className="hw-stats">
      <div><span>版本</span><b>{r.version ?? '—'}{r.git_sha ? ` · ${r.git_sha.slice(0, 7)}` : ''}</b></div>
      <div><span>Schema</span><b>{r.schema_rev ?? '—'}</b></div>
      <div><span>引擎</span><b>{data.default_engine ?? '—'}{engines != null ? ` / ${engines}` : ''}</b></div>
      <div><span>磁盘可用</span><b>{data.disk_free_gb != null ? `${Math.round(data.disk_free_gb)} GB` : '—'}</b></div>
    </div>
  );
}

// ---------------------------------------------------------------- 便签
function NotesWidget({ id, props, editing }: WidgetProps) {
  const text = typeof props.text === 'string' ? props.text : '';
  const hub = useHomeHub();
  return (
    <textarea className="hw-notes" value={text} readOnly={!editing}
      placeholder={editing ? '写点什么…（编辑态可直接写）' : '便签为空——点右上「编辑」后可写'}
      onChange={e => hub.updateProps(id, { text: e.target.value })} />
  );
}

// ---------------------------------------------------------------- 快捷链接
interface LinkItem { label: string; url: string }
function LinksWidget({ props }: WidgetProps) {
  const items = Array.isArray(props.items) ? (props.items as LinkItem[]) : [];
  if (!items.length) return <Empty text="还没有快捷链接——编辑态点 ⚙ 添加" />;
  return (
    <ul className="hw-list">
      {items.map((l, i) => (
        <li key={`${l.url}-${i}`}>
          <a className="hw-row" href={l.url} target="_blank" rel="noreferrer noopener">
            <span className="hw-title">{l.label || l.url}</span><span className="hw-time">↗</span>
          </a>
        </li>))}
    </ul>
  );
}

// HomePage 通过 context 注入 store 动作（widget 不直接 import 首页 store，避免循环依赖与重复渲染面）
export interface HomeHub {
  updateProps: (id: string, props: Record<string, unknown>) => void;
}
export const HomeHubCtx = createContext<HomeHub>({ updateProps: () => {} });
export const useHomeHub = () => useContext(HomeHubCtx);

// ---------------------------------------------------------------- 待确认（v0.9.13）
/** 各会话【等待用户裁决】条目：按会话分组；每条可写草稿（防抖落服务端）→「回复并发送」；
 * 顶部「统一发送」把所有已写草稿的条目按会话合并发回。空态只占一行高度。 */
function ConfirmWidget({ props }: WidgetProps) {
  const limit = Math.max(1, Math.min(50, Number(props.limit) || 12));
  const pending = useConfirmations(s => s.pending);
  const replied = useConfirmations(s => s.replied);
  const live = useConfirmations(s => s.live);
  const loading = useConfirmations(s => s.loading);
  const error = useConfirmations(s => s.error);
  const load = useConfirmations(s => s.load);
  const sendAll = useConfirmations(s => s.sendAll);
  const [sendingAll, setSendingAll] = useState(false);
  const [showDone, setShowDone] = useState(false);
  const [tick, setTick] = useState(0);
  useEffect(() => { void load(); }, [load, tick]);     // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <LoadError prefix="待确认" err={error} onRetry={() => setTick(t => t + 1)} />;
  // 分类过滤（用户 12-20：「只看代码分类下的会话」）：props.category = 分类 id；rail 红点/会话头徽标仍按全量
  const cat = Number(props.category);
  const shown = Number.isFinite(cat) && cat > 0 ? pending.filter(x => x.category_id === cat) : pending;
  const drafted = shown.filter(x => (live[x.id] ?? x.draft ?? '').trim()).length;
  const draftedIds = shown.filter(x => (live[x.id] ?? x.draft ?? '').trim()).map(x => x.id);
  const groups: { sid: string; title?: string | null; items: ConfirmItem[] }[] = [];
  for (const it of shown.slice(0, limit)) {
    const g = groups[groups.length - 1];
    if (g && g.sid === it.session_id) g.items.push(it);
    else groups.push({ sid: it.session_id, title: it.session_title, items: [it] });
  }
  return (
    <div className="cf-widget">
      <div className="cf-head">
        <span className="cf-count">{loading && !pending.length ? '加载中…' : shown.length ? <>待回复 <b>{shown.length}</b> 项{shown.length < pending.length ? <small>（已按分类过滤，全部 {pending.length}）</small> : null}</> : pending.length ? '该分类下没有待你确认的事项' : '没有待你确认的事项'}</span>
        <span className="cf-head-tools">
          {shown.length > limit && <button className="link" onClick={() => { location.hash = '#/confirmations'; }}>还有 {shown.length - limit} 项</button>}
          <button className="link" onClick={() => { location.hash = '#/confirmations'; }}>全部记录</button>
          <button className="btn primary" disabled={!drafted || sendingAll} title={drafted ? '把已写草稿的条目按会话合并，各发一条消息回会话' : '先在条目下写答复草稿'}
            onClick={() => { setSendingAll(true); void sendAll(draftedIds).finally(() => setSendingAll(false)); }}>
            {sendingAll ? '发送中…' : `统一发送（${drafted} 项草稿）`}
          </button>
        </span>
      </div>
      {groups.map(g => (
        <div className="cf-group" key={g.sid}>
          {g.items.map(it => <ConfirmItemCard key={it.id} item={it} showSession={it === g.items[0]} />)}
        </div>
      ))}
      {!pending.length && replied.length > 0 && (
        <button className="link cf-done-toggle" onClick={() => setShowDone(v => !v)}>{showDone ? '收起' : '查看'}最近已回复（{replied.length}）</button>
      )}
      {showDone && <div className="cf-group cf-done">{replied.map(it => <ConfirmItemCard key={it.id} item={it} />)}</div>}
    </div>
  );
}


export const WIDGETS: WidgetDef[] = [
  { type: 'quick', title: '快速开始', desc: '内置提示词模板，一键新建任务',
    defaultSize: { w: 4, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: {}, Component: QuickWidget },
  { type: 'recent', title: '最近任务', desc: '按最近更新排列的任务列表',
    defaultSize: { w: 6, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { limit: 5 }, Component: RecentWidget },
  { type: 'artifacts', title: '置顶产物', desc: '置顶任务里钉住的关键交付物',
    defaultSize: { w: 6, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { limit: 6 }, Component: ArtifactsWidget },
  { type: 'schedule', title: '定时任务', desc: '启用中的定时任务，按下次触发排序',
    defaultSize: { w: 4, h: 1 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { limit: 6 }, Component: ScheduleWidget },
  { type: 'cost', title: '成本概览', desc: '7 天 API 成本 / 积分 / 轮次',
    defaultSize: { w: 4, h: 1 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: {}, Component: CostWidget },
  { type: 'team', title: '团队任务单', desc: '团队会话的任务单状态与明细',
    defaultSize: { w: 6, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { limit: 5 }, Component: TeamWidget },
  { type: 'system', title: '系统状态', desc: '版本 / Schema / 引擎 / 磁盘',
    defaultSize: { w: 4, h: 1 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: {}, Component: SystemWidget },
  { type: 'notes', title: '便签', desc: '自由文本，随布局保存',
    defaultSize: { w: 4, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { text: '' }, Component: NotesWidget },
  { type: 'links', title: '快捷链接', desc: '常用外链清单',
    defaultSize: { w: 4, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { items: [] }, Component: LinksWidget },
  { type: 'confirmations', title: '待确认', desc: '各会话等你裁决的事项：逐项回复并发送，或攒草稿统一发送',
    defaultSize: { w: 8, h: 2 }, minW: 3, maxW: 12, minH: 1, maxH: 4, defaultProps: { limit: 12 }, Component: ConfirmWidget },
];

export const widgetByType = (t: string): WidgetDef | undefined => WIDGETS.find(w => w.type === t);
export type { SessionInfo };
