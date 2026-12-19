import { useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import { useStore } from '../stores/sessions';
import { AgentAvatar } from './SubtaskTab';

// 日历（2026-12-16 协作展示批）：超长任务按天回看——GET /api/team/calendar 按天聚合
// turns / agent runs / artifacts / 消息数，点某天看条目；条目可跳：turn→对话定位
// （focusTurnId）、run→该 agent 视角、artifact→文件。范围默认最近 42 天，可前后翻月。
type Day = { day: string; turns: number; runs: number; artifacts: number; msgs: number;
  agents: string[]; titles: string[]; activity: number };
type Entry = { kind: 'turn' | 'run' | 'artifact'; day: string; ts: string | null; id: number;
  status?: string; dur?: number | null; title?: string | null; agent?: string | null;
  turn_id?: number | null; task?: string | null; handoff?: number | null; path?: string };
type Cal = { from: string; to: string; days: Day[]; entries: Entry[] };

const WEEK = ['一', '二', '三', '四', '五', '六', '日'];
const fmtDur = (s: number | null | undefined) => s == null ? '' : s >= 3600 ? `${(s / 3600).toFixed(1)}h` : s >= 60 ? `${Math.round(s / 60)}m` : `${Math.round(s)}s`;
// 库里时间戳口径混合（webui=UTC 带时区 / 引擎=本地时区）：显示与排序都走 Date 解析，
// 不能再切字符串（此前 UTC 行显示的是 UTC 时间，和本地时区的派单条目排序也错）
const toMs = (ts: string | null | undefined) => { const m = ts ? Date.parse(ts) : NaN; return Number.isNaN(m) ? null : m; };
const fmtTime = (ts: string | null | undefined) => {
  const m = toMs(ts);
  if (m == null) return (ts ?? '').slice(11, 16);
  const d = new Date(m);
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};

export default function CalendarTab({ sid, onOpenFile }: { sid: string; onOpenFile?: (p: string) => void }) {
  const [cal, setCal] = useState<Cal | null>(null);
  const [err, setErr] = useState('');
  const [month, setMonth] = useState(() => { const d = new Date(); return { y: d.getFullYear(), m: d.getMonth() }; });
  const [sel, setSel] = useState<string>(() => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; });
  const setFocusTurnId = useStore(s => s.setFocusTurnId);
  const setAgentFilter = useStore(s => s.setAgentFilter);
  const setMainTab = useStore(s => s.setMainTab);

  useEffect(() => {
    if (!sid) return;
    let stop = false;
    const first = new Date(month.y, month.m, 1);
    const last = new Date(month.y, month.m + 1, 0);
    const lo = new Date(first); lo.setDate(lo.getDate() - 6);           // 周一前置
    const hi = new Date(last); hi.setDate(hi.getDate() + 6);
    const f = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    api<Cal>(`/api/team/calendar?sid=${encodeURIComponent(sid)}&from=${f(lo)}&to=${f(hi)}`)
      .then(d => { if (!stop) { setCal(d); setErr(''); } })
      .catch(e => { if (!stop) setErr(String(e)); });
    // 开着不动也要跟上新活动（此前只在切月/重挂载时拉一次）
    const timer = setInterval(() => {
      api<Cal>(`/api/team/calendar?sid=${encodeURIComponent(sid)}&from=${f(lo)}&to=${f(hi)}`)
        .then(d => { if (!stop) setCal(d); }).catch(() => { /* 保持旧数据 */ });
    }, 60000);
    return () => { stop = true; clearInterval(timer); };
  }, [sid, month.y, month.m]);

  const grid = useMemo(() => {
    if (!cal) return [];
    const first = new Date(month.y, month.m, 1);
    const start = new Date(first); start.setDate(start.getDate() - ((first.getDay() + 6) % 7));
    const map = new Map(cal.days.map(d => [d.day, d]));
    const cells: ({ date: Date; key: string; d?: Day } | null)[] = [];
    for (let i = 0; i < 42; i++) {
      const date = new Date(start); date.setDate(start.getDate() + i);
      if (date.getMonth() !== month.m && i > 6 && i < 35) { cells.push(null); continue; }
      const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
      cells.push({ date, key, d: map.get(key) });     // API 按本地日期归日（服务端 _local_day），这里按本地日期取格子
    }
    return cells;
  }, [cal, month]);
  const maxAct = Math.max(1, ...(cal?.days.map(d => d.activity) ?? [1]));
  const entries = (cal?.entries ?? []).filter(e => e.day === sel)
    .sort((a, b) => (toMs(a.ts) ?? 0) - (toMs(b.ts) ?? 0));

  // 翻月同步重置选中日（LB-028）：此前 ‹/› 只 setMonth、sel 不动——翻到别的月后
  // 月历无选中格、条目区仍停在翻月前的日期。新月含今天 → 今天，否则新月的 1 日
  const goMonth = (delta: number) => {
    const first = new Date(month.y, month.m + delta, 1);
    const now = new Date();
    const sameMonth = now.getFullYear() === first.getFullYear() && now.getMonth() === first.getMonth();
    const d = sameMonth ? now : first;
    setMonth({ y: first.getFullYear(), m: first.getMonth() });
    setSel(`${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`);
  };

  const jump = (e: Entry) => {
    if (e.kind === 'turn') { setFocusTurnId(e.id); setMainTab('chat'); }
    else if (e.kind === 'run' && e.agent) { setAgentFilter(e.agent); setMainTab('chat'); }
    else if (e.kind === 'artifact' && e.path && onOpenFile) onOpenFile(e.path);
  };

  return (
    <div className="cal">
      <div className="cal-head">
        <button className="icon-btn" onClick={() => goMonth(-1)}>‹</button>
        <b>{month.y} 年 {month.m + 1} 月</b>
        <button className="icon-btn" onClick={() => goMonth(1)}>›</button>
        <span className="hint">条目：轮次 / 派单 / 产物；点条目跳转</span>
      </div>
      {err && <div className="tb-empty">日历不可用：{err}</div>}
      {!cal && !err && <div className="tb-empty">加载中…</div>}
      {cal && (
        <>
          <div className="cal-grid">
            {WEEK.map(w => <div key={w} className="cal-wd">{w}</div>)}
            {grid.map((c, i) => c ? (
              <button key={i} className={`cal-cell ${sel === c.key ? 'on' : ''} ${c.date.getMonth() !== month.m ? 'out' : ''}`}
                      style={{ background: c.d ? `rgba(99,102,241,${0.08 + 0.5 * c.d.activity / maxAct})` : undefined }}
                      onClick={() => setSel(c.key)}
                      title={c.d ? `${c.d.turns} 轮 · ${c.d.runs} 次派单 · ${c.d.artifacts} 产物` : ''}>
                <span className="cal-d">{c.date.getDate()}</span>
                {c.d && c.d.activity > 0 && (
                  <span className="cal-flags">
                    {c.d.turns > 0 && <i title="轮次">T{c.d.turns}</i>}
                    {c.d.runs > 0 && <i title="派单" className="run">R{c.d.runs}</i>}
                    {c.d.artifacts > 0 && <i title="产物" className="art">A{c.d.artifacts}</i>}
                  </span>)}
              </button>
            ) : <div key={i} className="cal-cell blank" />)}
          </div>
          <div className="cal-entries">
            <div className="cal-entries-h">{sel} · {entries.length} 条</div>
            {entries.length === 0 && <div className="hint">当天无活动</div>}
            {entries.map(e => (
              <button key={`${e.kind}-${e.id}`} className={`cal-entry ${e.kind}`} onClick={() => jump(e)}>
                <span className="cal-time">{fmtTime(e.ts)}</span>
                {e.kind === 'turn' && <span className="cal-kind">轮次 #{e.id}</span>}
                {e.kind === 'run' && <><AgentAvatar name={e.agent ?? ''} size={16} /><span className="cal-kind">{e.agent}</span>
                  {e.task && <span className="chip ghost">{e.task}</span>}</>}
                {e.kind === 'artifact' && <span className="cal-kind">产物</span>}
                <span className="cal-title">{e.kind === 'turn' ? e.title : e.kind === 'artifact' ? (e.title || e.path) : e.status}</span>
                {e.dur != null && <span className="cal-dur">{fmtDur(e.dur)}</span>}
                {e.status && e.kind !== 'run' && <span className={`chip ghost ${e.status === 'done' ? 'tb-ok' : ''}`}>{e.status}</span>}
                {e.kind === 'run' && <span className={`chip ghost ${e.status === 'success' ? 'tb-ok' : 'tb-warn'}`}>{e.status}</span>}
              </button>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
