// 首页布局 store（v0.9.12）：每个用户一份可自定义的 widget 布局。
// 结构 { v: 1|2, template, layout: [{ id, type, w, h, props }] }，落库走
// PUT /api/home/layout（服务端白名单校验，非法 400）；「保存布局」显式落库，
// 未保存改动（dirty）离开首页时由 HomePage 用 askConfirm 拦一下。
import { create } from 'zustand';
import { api } from '../api/client';
import { askConfirm } from './confirm';

export interface HomeWidget { id: string; type: string; w: number; h: number; props: Record<string, unknown> }
export interface HomeLayout { v: number; template: string; layout: HomeWidget[] }   // v: 1 | 2（v2 = 服务端已做过「待确认」widget 迁移，见 routes/home.py）

interface HomeState {
  layout: HomeLayout | null;     // null = 尚未加载 / 服务端无记录（用模板缺省）
  loaded: boolean;
  dirty: boolean;                // 有未保存改动
  editing: boolean;              // 编辑态（拖拽/缩放/删除/属性）
  loadError: string;
  load: () => Promise<void>;
  save: () => Promise<boolean>;
  setEditing: (on: boolean) => void;
  /** 服务端无记录时用模板起步：不算未保存改动（用户没改过就不用保存） */
  initFromTemplate: (name: string, layout: HomeWidget[]) => void;
  /** 应用模板（整份替换布局；template 记最后应用的模板名，之后的手动改动不改名——
   *  「撤销」回到上次保存的快照即可） */
  applyTemplate: (name: string, layout: HomeWidget[]) => void;
  addWidget: (w: HomeWidget) => void;
  move: (id: string, overId: string, pos: 'before' | 'after') => void;
  moveBy: (id: string, delta: -1 | 1) => void;   // 键盘等价：上移/下移一位
  resize: (id: string, w: number, h: number) => void;
  updateProps: (id: string, props: Record<string, unknown>) => void;
  remove: (id: string) => void;
  /** 回到载入时 / 上次保存时的布局（未保存改动撤销） */
  revert: () => void;
}

function clone(l: HomeLayout | null): HomeLayout | null {
  return l ? { ...l, layout: l.layout.map(x => ({ ...x, props: { ...x.props } })) } : l;
}

let _saved: HomeLayout | null = null;   // 载入/保存时的快照（撤销锚点）

export const useHome = create<HomeState>((set, get) => ({
  layout: null, loaded: false, dirty: false, editing: false, loadError: '',
  load: async () => {
    try {
      const d = await api<HomeLayout | null>('/api/home/layout');
      _saved = clone(d);
      set({ layout: clone(d), loaded: true, dirty: false, loadError: '' });
    } catch (e) {
      // 401 交登录门；其余记错误态（首页按全站口径给红字 + 重试）
      const msg = String(e);
      if (!/^401\b/.test(msg)) set({ loadError: msg, loaded: true });
    }
  },
  save: async () => {
    const { layout } = get();
    if (!layout) return false;
    const body = { v: layout.v ?? 1, template: layout.template, layout: layout.layout };   // 保留 v2：否则删掉的「待确认」会被服务端迁移再加回
    await api('/api/home/layout', { method: 'PUT', body: JSON.stringify(body) });
    _saved = clone(layout);
    set({ layout: clone(layout), dirty: false });
    return true;
  },
  setEditing: on => set({ editing: on }),
  initFromTemplate: (name, layout) => set({
    layout: { v: 2, template: name, layout: layout.map(x => ({ ...x, props: { ...x.props } })) }, dirty: false }),
  applyTemplate: (name, layout) => set(() => ({
    layout: { v: 2, template: name, layout: layout.map(x => ({ ...x, props: { ...x.props } })) },
    dirty: true,
  })),
  addWidget: w => set(s => ({
    layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom',
              layout: [...(s.layout?.layout ?? []), w] },
    dirty: true,
  })),
  move: (id, overId, pos) => set(s => {
    const l = s.layout?.layout ?? [];
    const from = l.findIndex(x => x.id === id);
    if (from < 0) return {};
    const rest = l.filter(x => x.id !== id);
    let to = rest.findIndex(x => x.id === overId);
    if (to < 0) return {};
    if (pos === 'after') to += 1;
    rest.splice(to, 0, l[from]);
    return { layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom', layout: rest }, dirty: true };
  }),
  moveBy: (id, delta) => set(s => {
    const l = [...(s.layout?.layout ?? [])];
    const i = l.findIndex(x => x.id === id);
    const j = i + delta;
    if (i < 0 || j < 0 || j >= l.length) return {};
    [l[i], l[j]] = [l[j], l[i]];
    return { layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom', layout: l }, dirty: true };
  }),
  resize: (id, w, h) => set(s => ({
    layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom',
              layout: (s.layout?.layout ?? []).map(x => x.id === id ? { ...x, w, h } : x) },
    dirty: true,
  })),
  updateProps: (id, props) => set(s => ({
    layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom',
              layout: (s.layout?.layout ?? []).map(x => x.id === id ? { ...x, props: { ...x.props, ...props } } : x) },
    dirty: true,
  })),
  remove: id => set(s => ({
    layout: { v: s.layout?.v ?? 2, template: s.layout?.template ?? 'custom',
              layout: (s.layout?.layout ?? []).filter(x => x.id !== id) },
    dirty: true,
  })),
  revert: () => set({ layout: clone(_saved), dirty: false }),
}));

export function newWidgetId(): string {
  try { return crypto.randomUUID().slice(0, 8); } catch { return Math.random().toString(36).slice(2, 10); }
}

/** 离开首页前的守卫（v0.9.12）：在首页且有未保存改动 → 问一句；返回 true=可以离开。
 *  所有离开路径（rail 首页再点 / 管理页 / 组织页 / 定时页 / 侧栏点会话清 hash）都经这里；
 *  刷新/关页不拦（与其它页一致，「未保存」徽标 + 「保存布局」按钮保证状态可见）。 */
export async function confirmLeaveHome(active: boolean): Promise<boolean> {
  if (active && useHome.getState().dirty) {
    return askConfirm({ title: '首页布局有未保存的改动，离开将丢弃。仍要离开？', danger: true });
  }
  return true;
}
