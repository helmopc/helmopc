// 左侧 icon rail（60px 空间条）：品牌 + 内置空间（最近/收藏）+ 自定义分类
// （CategoryIcon 渲染，悬停 tooltip）+ 新建分类 + 归档 + 定时任务直达；底部设置与用户。
// 空间选择驱动第二栏（Sidebar）的单桶渲染。
import { useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { useStore } from '../stores/sessions';
import type { CategoryInfo } from '../stores/sessions';
import CategoryIcon, { BUILTIN_ICONS } from './CategoryIcon';
import CategoryEditor from './CategoryEditor';
import PopupMenu from './Menu';
import type { MenuEntry } from './Menu';
import { Settings, Plus, Pencil, Trash, Archive, Star, Clock, Pin, Users, CalendarClock, Home } from './icons';
import { api } from '../api/client';
import { askConfirm } from '../stores/confirm';
import { useConfirmations } from '../stores/confirmations';

export default function IconRail({ onAdmin, adminActive, onOrg, orgActive, onSchedules, schedulesActive, onHome, homeActive }: {
  onAdmin: (tab?: 'cost') => void; adminActive?: boolean;
  /** 首页直达（v0.9.12）：在「最近」之上；已在首页点击=收起回会话页（与定时任务/组织页同款语义） */
  onHome?: () => void; homeActive?: boolean;
  onOrg?: () => void; orgActive?: boolean;
  /** 定时任务直达（2026-12-13：入口原在管理中心二级 tab，太深）——链到既有定时页 */
  onSchedules?: () => void; schedulesActive?: boolean;
}) {
  const activeSpace = useStore(s => s.activeSpace);
  const setActiveSpace = useStore(s => s.setActiveSpace);
  const categories = useStore(s => s.categories);
  // 渲染纪律：selector 必须返回稳定引用（sessions.filter 每次新数组 =
  // useSyncExternalStore 无限重渲染，React #185）——选原数组，组件内过滤
  const sessions = useStore(s => s.sessions);
  const runningSessions = sessions.filter(
    x => x.status === 'active' && x.active_turn?.status === 'running');
  // v0.9.13：有待确认条目 → 首页按钮红点（布尔选择器，引用稳定）
  const hasPending = useConfirmations(s => s.pendingCount > 0);
  const [editor, setEditor] = useState<null | { mode: 'new' } | {
    mode: 'edit'; cat: CategoryInfo }>(null);
  const [menu, setMenu] = useState<{ cat: CategoryInfo; el: HTMLElement } | null>(null);

  const catRunning = (cid: number) => runningSessions.some(
    s => s.category_id === cid && (!s.project_id));

  const commitNew = async (name: string, icon: string | null) => {
    setEditor(null);
    const cat = await useStore.getState().createCategory(name, icon ?? undefined);
    if (cat) setActiveSpace(`cat:${cat.id}`);
  };
  const commitEdit = async (name: string, icon: string | null) => {
    if (!editor || editor.mode !== 'edit') return;
    const { cat } = editor;
    setEditor(null);
    await useStore.getState().updateCategory(cat.id, name, icon);
  };

  const catMenuItems = (cat: CategoryInfo): MenuEntry[] => [
    { key: 'edit', label: '编辑（改名/图标）', icon: Pencil,
      onClick: () => setEditor({ mode: 'edit', cat }) },
    { key: 'del', label: '删除空间（成员回「最近」）', icon: Trash, danger: true,
      onClick: async () => {
        if (activeSpace === `cat:${cat.id}`) setActiveSpace('recent');
        if (await askConfirm({ title: `删除分类「${cat.name}」？分类内的任务/项目回到「最近」，本身不受影响。`, danger: true }))
          void useStore.getState().deleteCategory(cat.id);
      } },
  ];

  return (
    <div className="icon-rail">
      <div className="rail-brand" title="HelmOPC">
        <img src="/icons/apple-touch-icon.png?v=20251218" alt="HelmOPC" />
      </div>
      <div className="rail-spaces">
        <RailBtn iconKey="home" title="首页" Icon={Home}
          active={!!homeActive}
          dot={hasPending} dotTitle={hasPending ? '有会话在等你确认（首页「待确认」可逐项回复）' : undefined}
          onClick={() => onHome?.()} />
        <RailBtn iconKey="recent" title="最近" Icon={BUILTIN_ICONS.recent ?? Clock}
          active={activeSpace === 'recent'} dot={runningSessions.some(
            s => !s.pinned && !s.starred && !s.category_id && !s.project_id)}
          onClick={() => setActiveSpace('recent')} />
        <RailBtn iconKey="pinned" title="置顶关注" Icon={Pin}
          active={activeSpace === 'pinned'}
          onClick={() => setActiveSpace('pinned')} />
        <RailBtn iconKey="starred" title="收藏" Icon={BUILTIN_ICONS.starred ?? Star}
          active={activeSpace === 'starred'}
          onClick={() => setActiveSpace('starred')} />
        <div className="rail-sep" />
        {categories.map(cat => (
          <RailBtn key={cat.id} iconKey={`cat-${cat.id}`} title={cat.name}
            icon={<CategoryIcon icon={cat.icon} name={cat.name} size={16} />}
            active={activeSpace === `cat:${cat.id}`} dot={catRunning(cat.id)}
            onClick={() => setActiveSpace(`cat:${cat.id}`)}
            onContextMenu={e => {
              e.preventDefault();
              setMenu({ cat, el: e.currentTarget as HTMLElement });
            }} />
        ))}
        <button className={`rail-btn add ${editor?.mode === 'new' ? 'on' : ''}`}
                title="新建分类空间"
                onClick={() => setEditor(editor?.mode === 'new' ? null : { mode: 'new' })}>
          <Plus size={15} />
          <span className="rail-tip">新建分类空间</span>
        </button>
        <div className="rail-sep" />
        <RailBtn iconKey="archive" title="归档" Icon={BUILTIN_ICONS.archive ?? Archive}
          active={activeSpace === 'archive'}
          onClick={() => setActiveSpace('archive')} />
        {/* 归档下方：定时任务直达（不另做页面，链到既有「管理中心 · 定时」）；
            图标 calendar-clock（日历+表盘）——原 calendar 读不出「定时」（2026-12-13 用户反馈） */}
        <RailBtn iconKey="schedules" title="定时任务" Icon={CalendarClock}
          active={!!schedulesActive}
          onClick={() => onSchedules?.()} />
      </div>
      <div className="rail-foot">
        {onOrg && (
          <button className={`rail-btn ${orgActive ? 'on' : ''}`} title="组织架构（数字员工）"
                  onClick={onOrg}>
            <Users size={16} />
            <span className="rail-tip">组织架构（数字员工）</span>
          </button>
        )}
        <button className={`rail-btn ${adminActive ? 'on' : ''}`} title="管理中心"
                onClick={() => onAdmin()}>
          <Settings size={16} />
          <span className="rail-tip">管理中心</span>
        </button>
        <UserBadge />
      </div>
      {editor?.mode === 'new' && (
        <div className="rail-editor">
          <CategoryEditor onCommit={(n, i) => void commitNew(n, i)} onCancel={() => setEditor(null)} />
        </div>
      )}
      {editor?.mode === 'edit' && (
        <div className="rail-editor">
          <CategoryEditor initialName={editor.cat.name} initialIcon={editor.cat.icon}
            onCommit={(n, i) => void commitEdit(n, i)} onCancel={() => setEditor(null)} />
        </div>
      )}
      {menu && (
        <PopupMenu anchor={menu.el} items={catMenuItems(menu.cat)}
                   onClose={() => setMenu(null)} />
      )}
    </div>
  );
}

function RailBtn({ iconKey, title, Icon, icon, active, dot, dotTitle, onClick, onContextMenu }: {
  iconKey: string; title: string;
  Icon?: typeof Clock; icon?: ReactNode;
  active: boolean; dot?: boolean; dotTitle?: string;
  onClick: () => void; onContextMenu?: (e: React.MouseEvent) => void;
}) {
  return (
    <button key={iconKey} className={`rail-btn space ${active ? 'on' : ''}`}
            title={dot && dotTitle ? `${title}：${dotTitle}` : title} onClick={onClick} onContextMenu={onContextMenu}>
      {Icon ? <Icon size={16} /> : icon}
      {dot && <span className="rail-dot" title={dotTitle} />}
      <span className="rail-tip">{title}{dot && dotTitle ? ` · ${dotTitle}` : ''}</span>
    </button>
  );
}

/** 用户徽标（自 Sidebar 挪入 rail 底部） */
function UserBadge() {
  const [me, setMe] = useState<{ username: string; role: string } | null>(null);
  useEffect(() => {
    void api<{ logged_in: boolean; user: { username: string; role: string } | null }>(
      '/api/auth/status')
      .then(d => setMe(d.logged_in ? d.user : null))
      .catch(() => setMe(null));
  }, []);
  if (!me) return null;
  const initial = me.username.slice(0, 1).toUpperCase();
  return (
    <button className="rail-user" title={`${me.username}${me.role === 'admin' ? ' · 管理员' : ''}（点击登出）`}
            onClick={async () => {
              if (!await askConfirm({ title: `退出登录 ${me.username}？`, danger: false })) return;
              await api('/api/auth/logout', { method: 'POST' });
              location.reload();
            }}>
      {initial}
    </button>
  );
}
