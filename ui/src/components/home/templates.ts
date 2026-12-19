// 首页布局模板（v0.9.12）：四套起步布局。w = 12 栅格列跨（3/4/6/8/12），h = 行数（每行 132px）。
// 模板只负责「初始长什么样」；用户改动后 template 字段仍记最后应用的模板名，
// 服务端只校验结构不校验模板名是否已知（前端下拉之外的值原样保存）。
import type { HomeWidget } from '../../stores/home';

export interface HomeTemplate { name: string; title: string; desc: string; layout: HomeWidget[] }

const w = (id: string, type: string, cw: number, ch: number, props: Record<string, unknown> = {}): HomeWidget =>
  ({ id, type, w: cw, h: ch, props });

export const TEMPLATES: HomeTemplate[] = [
  { name: 'default', title: '默认', desc: '待确认 + 快速开始 + 最近任务 + 定时 / 系统状态 / 成本 / 便签',
    layout: [w('t-confirm', 'confirmations', 8, 2, { limit: 12 }), w('t-quick', 'quick', 4, 2),
             w('t-recent', 'recent', 8, 2, { limit: 5 }), w('t-notes', 'notes', 4, 2),
             w('t-sched', 'schedule', 4, 1, { limit: 4 }), w('t-sys', 'system', 4, 1), w('t-cost', 'cost', 4, 1)] },
  { name: 'minimal', title: '极简', desc: '待确认 + 快速开始 + 最近任务',
    layout: [w('t-confirm', 'confirmations', 12, 2, { limit: 12 }), w('t-quick', 'quick', 6, 2), w('t-recent', 'recent', 6, 2, { limit: 5 })] },
  { name: 'ops', title: '运维', desc: '待确认 + 系统状态 / 成本 / 定时 + 团队任务单 + 最近任务',
    layout: [w('t-confirm', 'confirmations', 12, 2, { limit: 12 }),
             w('t-sys', 'system', 4, 1), w('t-cost', 'cost', 4, 1), w('t-sched', 'schedule', 4, 1, { limit: 4 }),
             w('t-team', 'team', 6, 2, { limit: 5 }), w('t-recent', 'recent', 6, 2, { limit: 4 })] },
  { name: 'personal', title: '个人', desc: '待确认 + 便签 + 快捷链接 + 最近任务',
    layout: [w('t-confirm', 'confirmations', 8, 2, { limit: 12 }), w('t-notes', 'notes', 4, 2, { text: '' }),
             w('t-links', 'links', 6, 2, { items: [] }), w('t-recent', 'recent', 6, 2, { limit: 5 })] },
];

export const templateByName = (name: string): HomeTemplate =>
  TEMPLATES.find(t => t.name === name) ?? TEMPLATES[0];

/** 深拷贝一份模板布局（id 加随机后缀，避免与现有 widget 撞 id） */
export function instantiate(t: HomeTemplate, suffix: string): HomeWidget[] {
  return t.layout.map(x => ({ ...x, id: `${x.id}-${suffix}`, props: { ...x.props } }));
}
