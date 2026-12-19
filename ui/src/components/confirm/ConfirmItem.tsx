// 待确认条目卡（v0.9.13）：首页 widget 与 #/confirmations 账本页共用。
// pending：问题文本 + 回复框（草稿防抖落服务端，刷新/换设备不丢）+「回复并发送」/「忽略」；
// replied/dismissed：回复文本 + 来源徽标（首页 / 会话内）+ 时间——这就是「记账」的可视面。
import { askConfirm } from '../../stores/confirm';
import { useConfirmations, plainQuestion, fmtWhen } from '../../stores/confirmations';
import { useStore } from '../../stores/sessions';
import type { ConfirmItem } from '../../stores/confirmations';

function openSession(sid: string) { void useStore.getState().openSession(sid); }

export function SessionLink({ sid, title }: { sid: string; title?: string | null }) {
  return (
    <button className="cf-sess" onClick={() => openSession(sid)} title="打开会话">
      <span className="hw-dot" data-status="review" />
      <span className="cf-sess-title">{title || sid}</span>
    </button>
  );
}

export function ConfirmItemCard({ item, showSession = true }: { item: ConfirmItem; showSession?: boolean }) {
  const live = useConfirmations(s => s.live[item.id]);
  const savedAt = useConfirmations(s => s.savedAt[item.id]);
  const sending = !!useConfirmations(s => s.sending[item.id]);
  const setDraft = useConfirmations(s => s.setDraft);
  const flushDraft = useConfirmations(s => s.flushDraft);
  const sendOne = useConfirmations(s => s.sendOne);
  const dismiss = useConfirmations(s => s.dismiss);
  const value = live !== undefined ? live : (item.draft ?? '');
  const pending = item.status === 'pending';
  return (
    <div className="cf-item" data-status={item.status}>
      {showSession && <SessionLink sid={item.session_id} title={item.session_title} />}
      <div className="cf-q" title={plainQuestion(item.question)}>{plainQuestion(item.question)}</div>
      {item.note && <div className="cf-note">{plainQuestion(item.note)}</div>}
      <div className="cf-meta">
        {(item.seen_count ?? 1) > 1 && <span className="cf-seen" title="同一问题被重复提出的次数">重提 {item.seen_count} 次</span>}
        <span className="cf-time">{fmtWhen(item.last_seen_at || item.created_at)}</span>
      </div>
      {pending ? (
        <>
          <textarea className="cf-draft" value={value} rows={1} placeholder="写答复…（草稿自动保存；可攒着之后「统一发送」）"
            onChange={e => setDraft(item.id, e.target.value)} onBlur={() => void flushDraft(item.id)} />
          <div className="cf-actions">
            <button className="btn primary" disabled={sending || !value.trim()} onClick={() => void sendOne(item.id)}>
              {sending ? '发送中…' : '回复并发送'}
            </button>
            <button className="btn ghost" disabled={sending} onClick={() => void askConfirm(
              { title: '把这条标为已过时？不会给会话发任何消息。', danger: true }).then(ok => { if (ok) void dismiss(item.id); })}>忽略</button>
            <span className="cf-saved" data-state={savedAt ? 'saved' : value.trim() ? 'typing' : 'empty'}>
              {savedAt ? '草稿已存' : value.trim() ? '草稿输入中…' : ''}
            </span>
          </div>
        </>
      ) : (
        <div className="cf-reply">
          <span className={`cf-via ${item.via ?? 'none'}`}>{item.via === 'home' ? '首页回复' : item.via === 'session' ? '会话内回复' : '已忽略'}</span>
          <span className="cf-reply-text">{item.reply || '—'}</span>
          <span className="cf-time">{fmtWhen(item.replied_at)}</span>
        </div>
      )}
    </div>
  );
}
