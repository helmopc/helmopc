import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import { useStore } from '../stores/sessions';
import { AgentAvatar } from './SubtaskTab';

// 团队协作总览（2026-12-16 协作展示批，替代只有任务单列的旧看板）：
//   ① 参与者：谁参与了这个任务（agent_runs 真源 + 任务单负责人）——头像/角色/派单数/成败/耗时/出勤中/交接契约；
//   ② 时间线：turn × 参与者的甘特条（重叠=真实并发；点条→该 agent 视角）；
//   ③ 任务单：六列状态 + 每卡关联的派单（Task(team_task=…) 联动）+ 退回次数 + 依赖；
//   ④ 接力：按 depends_on 排出的流水线（谁交给谁）。
type AgentLite = { running: number; runs: number; last: null | { status: string; handoff_ok: number | null; ended_at: string | null } };
type Run = { id: number; turn_id: number | null; agent_name: string | null; subagent_type?: string | null; status: string;
  handoff_ok: number | null; duration_ms: number | null; started_at: string | null; ended_at: string | null; team_task?: string | null };
type Task = { id: string; owner: string; title: string; contract: string; reviewer?: string; depends_on?: string;
  status: string; retries?: number; note?: string; dispatches?: { agent: string; at: string; result?: string }[];
  agent?: AgentLite; linked_runs?: Run[] };
type Board = { source: string; tasks: Task[]; report_ok: boolean; by_owner: Record<string, AgentLite> };
type TL = { turns: { id: number; status: string; started_at: string | null; finished_at: string | null }[]; runs: Run[] };

const COLS: { key: string; label: string }[] = [
  { key: 'todo', label: '待办' }, { key: 'doing', label: '进行' }, { key: 'review', label: '评审' },
  { key: 'blocked', label: '阻塞' }, { key: 'done', label: '完成' }, { key: 'failed', label: '失败' },
];
const OPEN = new Set(['todo', 'doing', 'review', 'blocked']);
const fmtDur = (ms: number | null | undefined) => ms == null ? '' : ms >= 3_600_000 ? `${(ms / 3_600_000).toFixed(1)}h` : ms >= 60_000 ? `${Math.round(ms / 60_000)}m` : `${Math.round(ms / 1000)}s`;
const ts = (s: string | null) => s ? Date.parse(s) || 0 : 0;

export default function TeamBoard({ sid, profile, onOpenCount }: { sid: string; profile: string; onOpenCount?: (n: number | null) => void }) {
  const [data, setData] = useState<Board | null>(null);
  const [tl, setTl] = useState<TL | null>(null);
  const [err, setErr] = useState('');
  const setAgentFilter = useStore(s => s.setAgentFilter);
  const setMainTab = useStore(s => s.setMainTab);
  // 右栏角标改读本组件的轮询结果（团队 tab 开着时不再双请求 /api/team/tasks）
  useEffect(() => {
    if (!onOpenCount) return;
    onOpenCount(data && data.source !== 'none' ? data.tasks.filter(t => OPEN.has(t.status)).length : null);
  }, [data, onOpenCount]);
  useEffect(() => {
    if (!sid) return;
    let stop = false;
    const load = async () => {
      try {
        const [b, t] = await Promise.all([
          api<Board>(`/api/team/tasks?sid=${encodeURIComponent(sid)}`),
          api<TL>(`/api/team/timeline?sid=${encodeURIComponent(sid)}`)]);
        if (!stop) { setData(b); setTl(t); setErr(''); }
      } catch (e) { if (!stop) setErr(String(e)); }
    };
    void load();
    const timer = setInterval(load, 6000);   // 派单在跑时状态会变
    return () => { stop = true; clearInterval(timer); };
  }, [sid]);

  // 参与者：agent_runs 聚合（真源）∪ 任务单负责人（还没派过的也在名单上）
  const people = useMemo(() => {
    const m = new Map<string, { name: string; runs: number; success: number; running: number; ms: number; last?: Run; type?: string | null; handoffBad: number }>();
    for (const r of tl?.runs ?? []) {
      const n = r.agent_name || r.subagent_type || '?';
      const p = m.get(n) ?? { name: n, runs: 0, success: 0, running: 0, ms: 0, handoffBad: 0, type: r.subagent_type };
      p.runs++; p.ms += r.duration_ms ?? 0; p.type = p.type ?? r.subagent_type;
      if (r.status === 'success') p.success++;
      if (r.status === 'running') p.running++;
      if (r.handoff_ok === 0) p.handoffBad++;
      p.last = r;
      m.set(n, p);
    }
    for (const t of data?.tasks ?? []) {
      const n = t.owner || '?';
      if (!m.has(n)) m.set(n, { name: n, runs: 0, success: 0, running: 0, ms: 0, handoffBad: 0 });
    }
    return [...m.values()].sort((a, b) => b.runs - a.runs || b.running - a.running);
  }, [tl, data]);

  // 甘特：x 轴=该会话派单时间窗（min started..max ended，最少 60s）
  const { t0, t1 } = useMemo(() => {
    const rs = (tl?.runs ?? []).filter(r => r.started_at);
    const a = Math.min(...rs.map(r => ts(r.started_at))), b = Math.max(...rs.map(r => ts(r.ended_at) || Date.now()));
    if (!isFinite(a) || !isFinite(b)) return { t0: 0, t1: 0 };
    return { t0: a, t1: Math.max(b, a + 60_000) };
  }, [tl]);
  const lanes = useMemo(() => {
    const names = people.map(p => p.name);
    return names.map(n => ({ name: n, bars: (tl?.runs ?? []).filter(r => (r.agent_name || '') === n) }));
  }, [people, tl]);
  // 接力顺序：拓扑排序（Kahn）。此前的比较器 sort(dep(a)===b.id?1:dep(b)===a.id?-1:id序) 不是全序：
  // id 非拓扑编号（T9←T2）或语义 id 时，穷举 120 种输入顺序有 96–106 种把依赖排到后面。
  // 多依赖暂不支持（depends_on 单值）；环/未知依赖的节点按 id 追加在末尾。
  const chain = useMemo(() => {
    const list = data?.tasks ?? [];
    const byId = new Map(list.map(t => [t.id, t]));
    const depOf = (x: Task) => (x.depends_on && x.depends_on !== '—' && byId.has(x.depends_on)) ? x.depends_on : '';
    const indeg = new Map<string, number>();
    const kids = new Map<string, string[]>();
    for (const t of list) { indeg.set(t.id, 0); kids.set(t.id, []); }
    for (const t of list) { const d = depOf(t); if (d) { indeg.set(t.id, 1); kids.get(d)!.push(t.id); } }
    const byName = (a: string, b: string) => a.localeCompare(b, 'zh');
    const ready = list.filter(t => !indeg.get(t.id)).map(t => t.id).sort(byName);
    const out: string[] = [];
    while (ready.length) {
      const id = ready.shift()!;
      out.push(id);
      for (const k of kids.get(id) ?? []) { indeg.set(k, (indeg.get(k) ?? 1) - 1); if (!indeg.get(k)) { ready.push(k); ready.sort(byName); } }
    }
    for (const t of list) if (!out.includes(t.id)) out.push(t.id);
    return out.map(id => byId.get(id)!);
  }, [data]);

  if (!data && !tl) return err ? <div className="tb-empty">看板暂不可用：{err}</div> : <div className="tb-empty">加载中…</div>;
  const open = (data?.tasks ?? []).filter(t => OPEN.has(t.status)).length;
  const total = people.reduce((s, p) => s + p.runs, 0);

  return (
    <div className="team-board">
      <div className="tb-head">
        <span>参与 <b>{people.length}</b> 人 · 派单 <b>{total}</b> · 任务单 {data?.tasks.length ?? 0} · 未终态 <b className={open ? 'tb-warn' : 'tb-ok'}>{open}</b></span>
        <span className={`chip ghost ${data?.report_ok ? 'tb-ok' : 'tb-warn'}`}>{data?.report_ok ? 'REPORT 含评审结论' : 'REPORT 未就绪'}</span>
      </div>

      {/* ① 参与者 */}
      <section className="tb-sec">
        <h4>谁参与了</h4>
        {people.length === 0 && <div className="hint">{data?.source === 'none' && profile !== 'team' ? '此会话不是「团队」类型，且尚无派单。' : '还没有派单——团队负责人会用 TeamTask 登记任务单并点名派发。'}</div>}
        <div className="tb-people">
          {people.map(p => (
            <button key={p.name} className="tb-person" title="点击查看该 agent 视角" onClick={() => { setAgentFilter(p.name); setMainTab('chat'); }}>
              <AgentAvatar name={p.name} size={26} />
              <div className="tb-person-main">
                <div className="tb-person-name">{p.name}{p.running > 0 && <span className="chip">出勤中 ×{p.running}</span>}
                  {p.runs > 0 && p.runs === p.success && p.handoffBad === 0 && <span className="chip ghost tb-ok">全部成功</span>}
                  {p.handoffBad > 0 && <span className="chip ghost tb-warn" title="交接契约未过（运行成功≠交付合格）">契约未过 {p.handoffBad}</span>}
                </div>
                <div className="tb-person-meta">{p.type && p.type !== p.name ? `${p.type} · ` : ''}{p.runs > 0 ? `派单 ${p.runs} · 成功 ${p.success} · 累计 ${fmtDur(p.ms)}` : '未派单'}
                  {p.last?.team_task && ` · 最近 ${p.last.team_task}（${p.last.status}）`}</div>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* ② 时间线（甘特） */}
      <section className="tb-sec">
        <h4>协作时间线 <span className="hint">同一行=同一个人；重叠的条=同时在跑</span></h4>
        {t1 > t0 ? (
          <div className="tb-gantt">
            {lanes.map(l => (
              <div key={l.name} className="tb-lane">
                <div className="tb-lane-name" title={l.name}><AgentAvatar name={l.name} size={16} />{l.name}</div>
                <div className="tb-lane-track">
                  {l.bars.map(r => {
                    const s = (ts(r.started_at) - t0) / (t1 - t0) * 100;
                    const w = Math.max(1.5, ((ts(r.ended_at) || Date.now()) - ts(r.started_at)) / (t1 - t0) * 100);
                    return <button key={r.id} className={`tb-bar ${r.status}`} style={{ left: `${s}%`, width: `${Math.min(100 - s, w)}%` }}
                      title={`#${r.id} ${r.status} ${fmtDur(r.duration_ms)}${r.team_task ? ` · ${r.team_task}` : ''}${r.handoff_ok === 0 ? ' · 契约未过' : ''}`}
                      onClick={() => { setAgentFilter(l.name); setMainTab('chat'); }} />;
                  })}
                </div>
              </div>
            ))}
            <div className="tb-axis"><span>{new Date(t0).toLocaleString()}</span><span>{new Date(t1).toLocaleString()}</span></div>
          </div>
        ) : <div className="hint">暂无派单记录（v0.7.99 起的派单会落派发账）。</div>}
      </section>

      {/* ③ 任务单 */}
      {data && data.source !== 'none' && (
        <section className="tb-sec">
          <h4>任务单 <span className="hint">真源 work/team/{data.source}；卡上的派单由 Task(team_task=…) 自动联动；列可横向滚动</span></h4>
          <div className="tb-cols">
            {COLS.map(c => {
              const items = data.tasks.filter(t => t.status === c.key);
              return (
                <div key={c.key} className="tb-col">
                  <div className="tb-col-h">{c.label} <span>{items.length}</span></div>
                  {items.map(t => (
                    <div key={t.id} className="tb-card" data-status={t.status}>
                      <div className="tb-card-h"><span className="tb-id">{t.id}</span>
                        <button className="tb-owner" title="查看视角" onClick={() => { setAgentFilter(t.owner); setMainTab('chat'); }}>{t.owner}</button>
                        {(t.agent?.running ?? 0) > 0 && <span className="chip">出勤中</span>}</div>
                      <div className="tb-title" title={t.title}>{t.title}</div>
                      <div className="tb-meta">验收 {t.reviewer || '周砚'} · 依赖 {t.depends_on || '—'}{(t.retries ?? 0) > 0 && ` · 退回 ${t.retries}`}</div>
                      {(t.linked_runs?.length ?? 0) > 0 && (
                        <div className="tb-runs">{t.linked_runs!.map(r => (
                          <span key={r.id} className={`chip ghost ${r.status === 'success' && r.handoff_ok !== 0 ? 'tb-ok' : r.status === 'running' ? '' : 'tb-warn'}`} title={`${r.agent_name} · ${fmtDur(r.duration_ms)}${r.handoff_ok === 0 ? ' · 交接契约未过' : ''}`}>
                            {r.agent_name} {r.status === 'running' ? '跑着' : r.status === 'success' ? (r.handoff_ok === 0 ? '⚠ 契约未过' : '✓') : r.status}</span>))}
                        </div>)}
                      {t.note && <div className="tb-note" title={t.note}>{t.note}</div>}
                    </div>
                  ))}
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* ④ 接力：谁交给谁 */}
      {chain.length > 1 && (
        <section className="tb-sec">
          <h4>接力顺序 <span className="hint">按依赖列排出（左→右）</span></h4>
          <div className="tb-chain">
            {chain.map((t, i) => (
              <span key={t.id} className="tb-chain-item">
                {i > 0 && <span className="tb-arrow">→</span>}
                <span className={`tb-chain-node ${t.status}`} title={`${t.title}（依赖 ${t.depends_on || '—'}）`}>
                  <span className="tb-id">{t.id}</span> {t.owner} <span className="chip ghost">{t.status}</span></span>
              </span>
            ))}
          </div>
        </section>
      )}
      <div className="hint">完工门：任务单全部终态 + REPORT 评审结论 + 评审岗派发</div>
    </div>
  );
}
