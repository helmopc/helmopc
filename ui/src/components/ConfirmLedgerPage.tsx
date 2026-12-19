// 待确认账本页（v0.9.13）：#/confirmations[?sid=] ——全部记录（待回复 / 已回复 / 全部），可按会话过滤。
// 待回复行与首页 widget 同一张卡（写草稿 / 回复并发送 / 忽略；顶部同样有「统一发送」）；
// 已回复行显示回复文本与来源（首页 / 会话内）——这就是「会话内回复与首页回复都要记账」的全量视图。
import { useEffect, useState } from 'react';
import { useConfirmations, type ConfirmItem } from '../stores/confirmations';
import { ConfirmItemCard } from './confirm/ConfirmItem';
import { useStore } from '../stores/sessions';

type Tab = 'pending' | 'replied' | 'all';

export default function ConfirmLedgerPage({ sid, onMenu }: { sid?: string; onMenu: () => void }) {
  const [tab, setTab] = useState<Tab>('pending');
  const [cat, setCat] = useState(0);                                  // 分类过滤（0=全部）
  const [rows, setRows] = useState<ConfirmItem[]>([]);
  const [error, setError] = useState('');
  const [tick, setTick] = useState(0);
  const load = useConfirmations(s => s.load);
  const pendingCount = useConfirmations(s => cat ? s.pending.filter(x => x.category_id === cat).length : s.pendingCount);
  const loadStatus = useConfirmations(s => s.loadStatus);
  const sendAll = useConfirmations(s => s.sendAll);
  const live = useConfirmations(s => s.live);
  const [sendingAll, setSendingAll] = useState(false);
  const sessions = useStore(s => s.sessions);
  const categories = useStore(s => s.categories);
  const sessTitle = sid ? (sessions.find(x => x.id === sid)?.title ?? sid) : '';

  useEffect(() => { void load(); }, [load]);           // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    let stop = false;
    (async () => {
      try {
        const r = await loadStatus(tab === 'all' ? 'all' : tab, sid, cat || undefined);
        if (!stop) { setRows(r); setError(''); }
      } catch (e) { if (!stop && !/^401\b/.test(String(e))) setError(String(e)); }
    })();
    return () => { stop = true; };
  }, [tab, sid, cat, tick, pendingCount]);              // eslint-disable-line react-hooks/exhaustive-deps
  const pendingRows = rows.filter(r => r.status === 'pending');
  const draftedRows = pendingRows.filter(x => (live[x.id] ?? x.draft ?? '').trim());
  const drafted = draftedRows.length;
  const setHash = (h: string) => { location.hash = h; };

  return (
    <div className="home-page cf-page">
      <button className="menu-btn home-menu" title="任务列表" onClick={onMenu}>☰</button>
      <div className="home-head">
        <h2>待确认账本</h2>
        <div className="home-tools">
          <div className="cf-tabs">
            {(['pending', 'replied', 'all'] as Tab[]).map(t => (
              <button key={t} className={`cf-tab ${tab === t ? 'on' : ''}`} onClick={() => setTab(t)}>
                {t === 'pending' ? `待回复 ${pendingCount}` : t === 'replied' ? '已回复' : '全部'}
              </button>
            ))}
          </div>
          {sid && <button className="badge" title="清除会话过滤" onClick={() => setHash('#/confirmations')}>会话：{sessTitle} ✕</button>}
          <select className="cf-cat" value={cat} onChange={e => setCat(Number(e.target.value))} title="按分类过滤">
            <option value={0}>全部分类</option>
            {(categories ?? []).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <button className="btn" onClick={() => setTick(t => t + 1)}>刷新</button>
          <button className="btn primary" disabled={!drafted || sendingAll}
            onClick={() => { setSendingAll(true); void sendAll(draftedRows.map(x => x.id)).finally(() => setSendingAll(false)); }}>
            {sendingAll ? '发送中…' : `统一发送（${drafted} 项草稿）`}
          </button>
        </div>
      </div>
      {error && <div className="admin-msg err">账本加载失败：{error}<button className="link" style={{ marginLeft: 8 }} onClick={() => setTick(t => t + 1)}>重试</button></div>}
      {!error && !rows.length && <div className="panel-empty">{tab === 'pending' ? '没有待你确认的事项' : '没有记录'}</div>}
      <div className="cf-ledger">
        {rows.map(it => <ConfirmItemCard key={`${it.status}-${it.id}`} item={it} />)}
      </div>
    </div>
  );
}
