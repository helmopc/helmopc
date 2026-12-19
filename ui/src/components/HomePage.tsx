// 首页（v0.9.12，用户 15:1x 插话）：rail 的「首页」入口 → #/home，主区换成可自定义的 widget 看板。
// 12 栅格布局（w=3/4/6/8/12 列跨，h=1..4 行 ×132px），≤700px 单列；编辑态支持 HTML5 拖拽排序
// （按指针落在目标前/后半段算插入位）、右下角把手缩放（吸附允许的列跨）、上移/下移（键盘等价）、
// 删除、内联属性编辑、模板切换、添加组件；「保存布局」显式落库（PUT /api/home/layout），
// 未保存改动离开首页时由 App 层 askConfirm 拦一下；「撤销」回到上次保存的快照。
// 不引新依赖：拖拽 = 原生 draggable + dragover/drop，缩放 = pointer events + setPointerCapture。
import { useEffect, useMemo, useRef, useState } from 'react';
import { useHome, newWidgetId, type HomeWidget } from '../stores/home';
import { useStore } from '../stores/sessions';
import { HomeHubCtx, WIDGETS, widgetByType, type WidgetDef } from './home/widgets';
import { TEMPLATES, instantiate, templateByName } from './home/templates';
import { toast } from '../stores/toasts';
import { askConfirm } from '../stores/confirm';
import { Home, Plus, Settings, X, ArrowUp, Undo, Save, MoreVertical } from './icons';

const WIDTHS = [3, 4, 6, 8, 12];
const ROW_PX = 132;
const GAP = 12;

function snapW(x: number, minW: number, maxW: number): number {
  const allowed = WIDTHS.filter(v => v >= minW && v <= maxW);
  if (!allowed.length) return minW;
  return allowed.reduce((best, v) => (Math.abs(v - x) < Math.abs(best - x) ? v : best), allowed[0]);
}

export default function HomePage({ onNew, onMenu }: { onNew: () => void; onMenu: () => void }) {
  const layout = useHome(s => s.layout);
  const loaded = useHome(s => s.loaded);
  const loadError = useHome(s => s.loadError);
  const dirty = useHome(s => s.dirty);
  const editing = useHome(s => s.editing);
  const load = useHome(s => s.load), save = useHome(s => s.save), setEditing = useHome(s => s.setEditing);
  const applyTemplate = useHome(s => s.applyTemplate), addWidget = useHome(s => s.addWidget), move = useHome(s => s.move);
  const moveBy = useHome(s => s.moveBy), resize = useHome(s => s.resize), remove = useHome(s => s.remove);
  const revert = useHome(s => s.revert), updateProps = useHome(s => s.updateProps), initFromTemplate = useHome(s => s.initFromTemplate);
  const [adding, setAdding] = useState(false);
  const [dragId, setDragId] = useState<string | null>(null);
  const [dropHint, setDropHint] = useState<{ id: string; pos: 'before' | 'after' } | null>(null);
  const [saving, setSaving] = useState(false);
  const gridRef = useRef<HTMLDivElement>(null);

  // 首挂：拉布局；服务端无记录 → 默认模板起步（不算未保存改动）
  useEffect(() => {
    if (!loaded) { void load(); return; }
    if (!useHome.getState().layout && !loadError) initFromTemplate('default', instantiate(templateByName('default'), newWidgetId()));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loaded, loadError]);

  const gridW = () => (gridRef.current?.clientWidth ?? 1200);
  const colW = () => (gridW() - GAP * 11) / 12;
  const rowH = ROW_PX + GAP;

  const onDragStart = (e: React.DragEvent, id: string) => {
    setDragId(id);
    e.dataTransfer.effectAllowed = 'move';
    e.dataTransfer.setData('text/plain', id);
  };
  const onDragOver = (e: React.DragEvent, id: string) => {
    if (!dragId || dragId === id) return;
    e.preventDefault();
    const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
    const pos: 'before' | 'after' = (e.clientX - r.left) < r.width / 2 ? 'before' : 'after';
    setDropHint({ id, pos });
  };
  const onDrop = (e: React.DragEvent, id: string) => {
    e.preventDefault();
    if (dragId && dragId !== id && dropHint) move(dragId, id, dropHint.pos);
    setDragId(null); setDropHint(null);
  };

  const doSave = async () => {
    setSaving(true);
    try { await save(); toast('首页布局已保存'); }
    catch (e) { toast(`保存失败：${e instanceof Error ? e.message : e}`, false); }
    finally { setSaving(false); }
  };

  const hub = useMemo(() => ({ updateProps }), []);

  if (!loaded) return <div className="home-page"><div className="panel-empty">加载中…</div></div>;
  if (loadError) {
    return (
      <div className="home-page">
        <button className="menu-btn home-menu" title="任务列表" onClick={onMenu}>☰</button>
        <div className="admin-msg err">首页布局加载失败：{loadError}
          <button className="link" style={{ marginLeft: 8 }} onClick={() => void load()}>重试</button>
        </div>
      </div>
    );
  }
  const tpl = templateByName(layout?.template ?? 'default');
  return (
    <div className={`home-page ${editing ? 'editing' : ''}`}>
      <button className="menu-btn home-menu" title="任务列表" onClick={onMenu}>☰</button>
      <div className="home-head">
        <h2><Home size={16} /> 首页</h2>
        <div className="home-tools">
          {dirty && <span className="home-dirty" title="有未保存的布局改动">未保存</span>}
          {editing && (
            <>
              <label className="home-tpl">模板
                <select value={tpl.name} onChange={e => { applyTemplate(e.target.value, instantiate(templateByName(e.target.value), newWidgetId())); setAdding(false); }}>
                  {TEMPLATES.map(t => <option key={t.name} value={t.name}>{t.title} — {t.desc}</option>)}
                </select>
              </label>
              <button className="btn" onClick={() => setAdding(a => !a)} title="添加组件"><Plus size={14} /> 添加组件</button>
            </>
          )}
          {dirty && <button className="btn" onClick={() => { revert(); toast('已撤销未保存的改动'); }} title="回到上次保存的布局"><Undo size={14} /> 撤销</button>}
          {dirty && <button className="btn primary" disabled={saving} onClick={() => void doSave()}><Save size={14} /> {saving ? '保存中…' : '保存布局'}</button>}
          <button className="btn" onClick={() => setEditing(!editing)} title={editing ? '退出编辑态' : '编辑布局'}><Settings size={14} /> {editing ? '完成' : '编辑'}</button>
          <button className="btn primary" onClick={onNew}><Plus size={14} /> 新建任务</button>
        </div>
      </div>
      {adding && (
        <div className="home-add">
          <div className="home-add-head">添加组件 <button className="link" onClick={() => setAdding(false)}>关闭</button></div>
          <div className="home-add-list">
            {WIDGETS.map(d => (
              <button key={d.type} className="home-add-item" onClick={() => {
                addWidget({ id: newWidgetId(), type: d.type, w: d.defaultSize.w, h: d.defaultSize.h, props: { ...d.defaultProps } });
              }}>
                <b>{d.title}</b><span>{d.desc}</span>
              </button>))}
          </div>
        </div>
      )}
      <HomeHubCtx.Provider value={hub}>
        <div className="home-grid" ref={gridRef}>
          {(layout?.layout ?? []).map(w => {
            const def = widgetByType(w.type);
            return (
              <WidgetFrame key={w.id} w={w} def={def} editing={editing} dragging={dragId === w.id}
                dropHint={dropHint?.id === w.id ? dropHint.pos : null}
                onDragStart={onDragStart} onDragOver={onDragOver} onDrop={onDrop}
                onDragEnd={() => { setDragId(null); setDropHint(null); }}
                onMoveBy={d => moveBy(w.id, d)} onRemove={async () => {
                  const hasContent = (w.type === 'notes' && String(w.props.text ?? '').trim()) || (w.type === 'links' && Array.isArray(w.props.items) && (w.props.items as unknown[]).length);
                  if (hasContent && !await askConfirm({ title: '删除这个组件？其中的内容会一起丢失。', danger: true })) return;
                  remove(w.id);
                }}
                onResize={(nw, nh) => resize(w.id, nw, nh)} colW={colW()} rowH={rowH} />
            );
          })}
          {!(layout?.layout ?? []).length && <div className="panel-empty home-empty">首页是空的——点「编辑」→「添加组件」或选一个模板</div>}
        </div>
      </HomeHubCtx.Provider>
    </div>
  );
}

function WidgetFrame({ w, def, editing, dragging, dropHint, onDragStart, onDragOver, onDrop, onDragEnd, onMoveBy, onRemove, onResize, colW, rowH }: {
  w: HomeWidget; def: WidgetDef | undefined; editing: boolean; dragging: boolean; dropHint: 'before' | 'after' | null;
  onDragStart: (e: React.DragEvent, id: string) => void; onDragOver: (e: React.DragEvent, id: string) => void;
  onDrop: (e: React.DragEvent, id: string) => void; onDragEnd: () => void;
  onMoveBy: (d: -1 | 1) => void; onRemove: () => void; onResize: (w: number, h: number) => void;
  colW: number; rowH: number;
}) {
  const [propsOpen, setPropsOpen] = useState(false);
  const start = useRef<{ x: number; y: number; w: number; h: number } | null>(null);
  const onHandleDown = (e: React.PointerEvent) => {
    if (!editing || !def) return;
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    start.current = { x: e.clientX, y: e.clientY, w: w.w, h: w.h };
  };
  const onHandleMove = (e: React.PointerEvent) => {
    const s = start.current;
    if (!s || !def) return;
    const dx = e.clientX - s.x, dy = e.clientY - s.y;
    const wantW = s.w + dx / colW;
    const wantH = s.h + dy / rowH;
    const nw = snapW(wantW, def.minW, def.maxW);
    const nh = Math.max(def.minH, Math.min(def.maxH, Math.round(wantH)));
    if (nw !== w.w || nh !== w.h) onResize(nw, nh);
  };
  const onHandleUp = () => { start.current = null; };
  return (
    <section className={`widget ${dragging ? 'dragging' : ''} ${dropHint ? `drop-${dropHint}` : ''}`}
      style={{ gridColumn: `span ${w.w}`, gridRow: `span ${w.h}` }}
      onDragOver={e => onDragOver(e, w.id)} onDrop={e => onDrop(e, w.id)} onDragLeave={() => { /* dropHint 由 dragover 覆盖 */ }}>
      <header className="widget-head" draggable={editing}
        onDragStart={e => onDragStart(e, w.id)} onDragEnd={onDragEnd}>
        {editing && <span className="widget-grip" title="拖拽排序"><MoreVertical size={14} /></span>}
        <h3>{def?.title ?? w.type}</h3>
        {editing && (
          <span className="widget-tools">
            <button className="widget-btn" title="上移" onClick={() => onMoveBy(-1)}><ArrowUp size={13} /></button>
            <button className="widget-btn flip" title="下移" onClick={() => onMoveBy(1)}><ArrowUp size={13} /></button>
            <button className={`widget-btn ${propsOpen ? 'on' : ''}`} title="属性" onClick={() => setPropsOpen(o => !o)}><Settings size={13} /></button>
            <button className="widget-btn danger" title="删除" onClick={() => void onRemove()}><X size={13} /></button>
          </span>
        )}
      </header>
      {editing && propsOpen && <PropsEditor w={w} />}
      <div className="widget-body">
        {def ? <def.Component id={w.id} props={w.props} editing={editing} /> : <div className="panel-empty">未知组件类型：{w.type}</div>}
      </div>
      {editing && <span className="widget-resize" title="拖动缩放" onPointerDown={onHandleDown} onPointerMove={onHandleMove} onPointerUp={onHandleUp} />}
    </section>
  );
}

/** 内联属性编辑：limit（数字）/ text（便签）/ items（快捷链接）/ templates（快速开始入口） */
function PropsEditor({ w }: { w: HomeWidget }) {
  const updateProps = useHome(s => s.updateProps);
  const p = w.props;
  if (w.type === 'confirmations') {
    const categories = useStore.getState().categories ?? [];
    const cat = Number(p.category) || 0;
    return (
      <div className="widget-props">
        <label>只看分类
          <select value={cat} onChange={e => updateProps(w.id, { category: Number(e.target.value) || undefined })}>
            <option value={0}>全部分类</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label>显示条数 <input type="number" min={1} max={50} value={Number(p.limit) || 12}
          onChange={e => updateProps(w.id, { limit: Math.max(1, Math.min(50, Number(e.target.value) || 1)) })} /></label>
      </div>
    );
  }
  if ('limit' in p || w.type === 'recent' || w.type === 'schedule' || w.type === 'artifacts' || w.type === 'team') {
    return (
      <div className="widget-props">
        <label>显示条数 <input type="number" min={1} max={20} value={Number(p.limit) || 5}
          onChange={e => updateProps(w.id, { limit: Math.max(1, Math.min(20, Number(e.target.value) || 1)) })} /></label>
      </div>
    );
  }
  if (w.type === 'links') {
    const items = Array.isArray(p.items) ? (p.items as { label: string; url: string }[]) : [];
    return (
      <div className="widget-props">
        {items.map((l, i) => (
          <div className="widget-prop-row" key={i}>
            <input placeholder="标签" value={l.label} onChange={e => updateProps(w.id, { items: items.map((x, j) => j === i ? { ...x, label: e.target.value } : x) })} />
            <input placeholder="https://" value={l.url} onChange={e => updateProps(w.id, { items: items.map((x, j) => j === i ? { ...x, url: e.target.value } : x) })} />
            <button className="widget-btn danger" onClick={() => updateProps(w.id, { items: items.filter((_, j) => j !== i) })}><X size={12} /></button>
          </div>))}
        <button className="btn" onClick={() => updateProps(w.id, { items: [...items, { label: '', url: '' }] })}><Plus size={12} /> 添加链接</button>
      </div>
    );
  }
  return null;
}

