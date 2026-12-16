import { useEffect, useState } from 'react';
import { api } from '../api/client';

// 团队看板（2026-12-16 团队功能复查 E1）：读 /api/team/tasks——任务单真源
// work/team/tasks.json（TeamTask 工具写；缺则解析 TASKS.md），按负责人并入
// agent_runs 的在跑数/最近结果。只在「团队」类型会话或任务单存在时渲染。
type AgentLite = { running: number; runs: number; last: null | { status: string; handoff_ok: number | null; ended_at: string | null } };
type Task = {
  id: string; owner: string; title: string; contract: string; reviewer?: string;
  depends_on?: string; status: string; retries?: number; note?: string; agent?: AgentLite;
};
type Board = { source: string; tasks: Task[]; report_ok: boolean; by_owner: Record<string, AgentLite> };

const COLS: { key: string; label: string }[] = [
  { key: 'todo', label: '待办' }, { key: 'doing', label: '进行' }, { key: 'review', label: '评审' },
  { key: 'blocked', label: '阻塞' }, { key: 'done', label: '完成' }, { key: 'failed', label: '失败' },
];
const OPEN = new Set(['todo', 'doing', 'review', 'blocked']);

export default function TeamBoard({ sid, profile }: { sid: string; profile: string }) {
  const [data, setData] = useState<Board | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    if (!sid) return;
    let stop = false;
    const load = async () => {
      try {
        const d = await api<Board>(`/api/team/tasks?sid=${encodeURIComponent(sid)}`);
        if (!stop) { setData(d); setErr(''); }
      } catch (e) { if (!stop) setErr(String(e)); }
    };
    void load();
    const t = setInterval(load, 6000);   // 派单在跑时状态会变
    return () => { stop = true; clearInterval(t); };
  }, [sid]);

  if (!data) return err ? <div className="tb-empty">看板暂不可用：{err}</div> : <div className="tb-empty">加载中…</div>;
  if (data.source === 'none') {
    return (
      <div className="tb-empty">
        <div>尚无任务单。</div>
        <div className="hint">
          {profile === 'team'
            ? '团队负责人会先用 TeamTask 登记 work/team/TASKS.md（id/负责人/目标/交付契约/验收人/依赖/状态），再按职责点名派单。'
            : '此会话不是「团队」类型：把任务类型切到「团队」后，负责人会先写任务单再派数字员工协作。'}
        </div>
      </div>
    );
  }
  const open = data.tasks.filter(t => OPEN.has(t.status)).length;
  return (
    <div className="team-board">
      <div className="tb-head">
        <span>任务单 <b>{data.tasks.length}</b> · 未终态 <b className={open ? 'tb-warn' : 'tb-ok'}>{open}</b></span>
        <span className={`chip ghost ${data.report_ok ? 'tb-ok' : 'tb-warn'}`}>{data.report_ok ? 'REPORT 含评审结论' : 'REPORT 未就绪'}</span>
      </div>
      <div className="tb-cols">
        {COLS.map(c => {
          const items = data.tasks.filter(t => t.status === c.key);
          return (
            <div key={c.key} className="tb-col">
              <div className="tb-col-h">{c.label} <span>{items.length}</span></div>
              {items.map(t => (
                <div key={t.id} className="tb-card" data-status={t.status}>
                  <div className="tb-card-h"><span className="tb-id">{t.id}</span><span className="tb-owner">{t.owner}</span>
                    {t.agent && t.agent.running > 0 && <span className="chip">出勤中</span>}
                    {t.agent && t.agent.running === 0 && t.agent.last && (
                      <span className={`chip ghost ${t.agent.last.status === 'success' ? 'tb-ok' : 'tb-warn'}`}>{t.agent.last.status}</span>)}
                  </div>
                  <div className="tb-title" title={t.title}>{t.title}</div>
                  <div className="tb-meta">验收 {t.reviewer || '周砚'} · 依赖 {t.depends_on || '—'}{(t.retries ?? 0) > 0 && ` · 退回 ${t.retries}`}</div>
                  {t.agent && t.agent.last && t.agent.last.handoff_ok === 0 && <div className="tb-handoff">交接契约未过</div>}
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <div className="hint">真源：work/team/{data.source} · 完工门：任务单全部终态 + REPORT 评审结论 + 评审岗派发</div>
    </div>
  );
}
