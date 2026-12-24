import { useEffect, useRef, useState } from 'react';
import type { ComponentType, ReactNode } from 'react';
import { useStore } from '../stores/sessions';
import type { ProjectInfo, CategoryInfo, MoveDest } from '../stores/sessions';
import { fmtTokens } from '../api/client';
import PopupMenu from './Menu';
import type { MenuEntry } from './Menu';
import {
  Flask, Code, Chat, Bot, Plus, Star, Pencil, Undo, Trash,
  Folder, ChevronDown, ChevronRight, Box, MoreVertical, Pin, Archive, Clock,
  ArrowRight, Settings, Shield, MessageSquare, Sparkles,
} from './icons';
import CategoryIcon from './CategoryIcon';
import { askConfirm } from '../stores/confirm';
import { toast } from '../stores/toasts';
import { useCodingPlanQuota, quotaLevel, quotaShortLabel, quotaTitle } from '../lib/quota';

const PROFILE_ICON: Record<string, ComponentType<{ size?: number }>> = {
  researcher: Flask, coder: Code, assistant: Chat,
};

/** 「最近」分区默认展开条数（「更多」每次再加一页）。
 *  2026-10-26 用户定调：40/页（时间线全量列出，「更多」渐进展开类似分页） */
const PAGE = 40;

/** 分区桶：置顶 > 收藏 > 自定义分类 > 最近（归档走 status 单列） */
type RowBucket = 'pinned' | 'starred' | 'recent' | number;
const bucketOf = (x: { pinned?: number; starred?: number; category_id?: number | null }): RowBucket =>
  x.pinned ? 'pinned' : x.starred ? 'starred' : (x.category_id ?? 'recent');

type Attn = { approvals: number; approvals_expires_in_s?: number | null; confirmations: number; plan: number };

/** 关注点胶囊（v0.9.23，用户：「会话多了经常忽略其它会话——待审批的没及时看审批码就失效了」）：
 *  待审批（带最近到期分钟）/ 待裁决 / 规划待确认；数据源 = /api/sessions 的 attention（10s 轮询即巡检）。
 *  多行汇总（项目组头）传 title；点击胶囊=打开会话（不阻止冒泡，行本身可点）。 */
function AttnChips({ a, title }: { a?: Attn | null; title?: string }) {
  if (!a) return null;
  const mins = a.approvals_expires_in_s != null ? Math.max(0, Math.round(a.approvals_expires_in_s / 60)) : null;
  const base = title ? `${title}：` : '';
  return (
    <>
      {a.approvals > 0 && (
        <span className="row-attn appr" data-kind="approvals" data-n={a.approvals}
          title={`${base}待审批 ${a.approvals} 张${mins != null ? `，最近一张约 ${mins} 分钟后失效` : ''}——点开处理`}>
          <Shield size={11} /><span className="row-attn-name">审批</span>{a.approvals}{mins != null && <span className="row-attn-exp"> {mins}′</span>}
        </span>)}
      {a.confirmations > 0 && (
        <span className="row-attn confirm" data-kind="confirmations" data-n={a.confirmations}
          title={`${base}待裁决 ${a.confirmations} 项——点开处理`}>
          <MessageSquare size={11} /><span className="row-attn-name">裁决</span>{a.confirmations}
        </span>)}
      {a.plan > 0 && (
        <span className="row-attn plan" data-kind="plan" title={`${base}规划卡待确认——点开批准/打回`}>
          <Sparkles size={11} /><span className="row-attn-name">规划</span>
        </span>)}
    </>
  );
}

/** 项目组头汇总：子任务关注点求和（折叠时也能看到组里有事待办） */
function sumAttn(kids: { attention?: Attn }[]): Attn | null {
  let approvals = 0, confirmations = 0, plan = 0, exp: number | null = null;
  for (const k of kids) {
    const a = k.attention;
    if (!a) continue;
    approvals += a.approvals; confirmations += a.confirmations; plan += a.plan ? 1 : 0;
    if (a.approvals && a.approvals_expires_in_s != null) exp = exp == null ? a.approvals_expires_in_s : Math.min(exp, a.approvals_expires_in_s);
  }
  if (!approvals && !confirmations && !plan) return null;
  return { approvals, approvals_expires_in_s: exp, confirmations, plan };
}

type TopRow =
  | { kind: 'session'; s: { id: string; updated_at: string;
      pinned?: number; starred?: number; category_id?: number | null;
      active_turn?: { status: string } | null } }
  | { kind: 'project'; p: ProjectInfo };
const rowBucket = (r: TopRow): RowBucket => r.kind === 'session' ? bucketOf(r.s) : bucketOf(r.p);
/** 子任务最新活动时刻（project_id → ms）：项目行排序键的数据源之一。
 *  projects store 只在侧栏挂载/项目 CRUD 时刷新（loadProjects 不随 10s 会话轮询
 *  / turn 收尾），而列表排序随 sessions 刷新——项目行只看 p.updated_at 会停在页面
 *  加载时的快照：子任务跑完、前端 kidsRunning 置顶解除后回落到陈旧时间 = 「回原位」
 *  （2026-12-22 用户报障：项目里的 task 运行时带着项目前置，停止后项目回到原位；
 *  刷新页面才对——后端在子任务排队/收尾触碰 projects.updated_at）。子任务
 *  updated_at（排队/收尾/20s 活动心跳都触碰）与 projects.updated_at 同源语义，
 *  项目行取 max(自身, 子任务) 即与刷新后的服务端排序一致。 */
const childTsByProject = (sessions: { project_id?: string | null; updated_at: string }[]) => {
  const m = new Map<string, number>();
  for (const s of sessions) {
    if (!s.project_id) continue;
    const t = new Date(s.updated_at).getTime();
    if (t > (m.get(s.project_id) ?? 0)) m.set(s.project_id, t);
  }
  return m;
};
const rowTsOf = (childTs: Map<string, number>) => (r: TopRow) => r.kind === 'session'
  ? new Date(r.s.updated_at).getTime()
  : Math.max(new Date(r.p.updated_at ?? 0).getTime(), childTs.get(r.p.id) ?? 0);
/** 排序键：在跑任务恒置顶（含跑着子任务的项目组——活跃优先于最近完成，
 *  长跑任务期间 updated_at 不动也不被后来完成的旧任务压下去）；其余按最近动作
 *  倒序，项目组跟随其子任务的最新动作落位、收尾后不回落。 */
const mkRowOrder = (kidsRunning: Set<string>, rowTs: (r: TopRow) => number) => (a: TopRow, b: TopRow) => {
  const run = (r: TopRow) => r.kind === 'session'
    ? r.s.active_turn?.status === 'running'
    : kidsRunning.has(r.p.id);
  return Number(run(b)) - Number(run(a)) || rowTs(b) - rowTs(a);
};

/** 「移动到」二级面板：置顶/最近/收藏/自定义分类（含内联新建），当前分区打勾；
 *  任务行再带「项目」分组（v0.9.22）：移入已有项目 / 移出为独立任务 / 新建项目并移入。
 *  proj 省略（项目组行的菜单）= 不出项目分组——项目本身不能装进项目。 */
type ProjectBlock = {
  current: string | null;                 // 任务当前所属项目（null = 独立任务）
  list: ProjectInfo[];                    // 可移入的活跃项目（不含当前）
  onMove: (pid: string | null) => void;   // null = 移出为独立任务
  onCreate: (title: string) => void;      // 新建项目并移入
};
function moveEntries(cur: RowBucket, onMove: (d: MoveDest) => void,
                     categories: CategoryInfo[],
                     createCategory: (n: string, icon?: string) => Promise<CategoryInfo | null>,
                     proj?: ProjectBlock): MenuEntry[] {
  const item = (key: string, label: string,
                icon: ComponentType<{ size?: number }>, dest: MoveDest): MenuEntry => ({
    kind: 'item', key, label, icon,
    check: cur === (typeof dest === 'object' ? dest.cat : dest),
    onClick: () => onMove(dest),
  });
  const projEntries: MenuEntry[] = !proj ? [] : [
    { kind: 'divider', key: 'sep-proj' },
    { kind: 'caption', key: 'cap-proj', label: '项目' },
    ...(proj.current ? ([{
      kind: 'item', key: 'proj-out', label: '移出项目（独立任务）', icon: ArrowRight,
      onClick: () => proj.onMove(null),
    }] as MenuEntry[]) : []),
    ...proj.list.map((p): MenuEntry => ({
      kind: 'item', key: `proj-${p.id}`, label: p.title, icon: Folder,
      check: proj.current === p.id,
      onClick: () => proj.onMove(p.id),
    })),
    { kind: 'input', key: 'new-proj', placeholder: '新建项目并移入…',
      onSubmit: v => proj.onCreate(v.slice(0, 80)) },
  ];
  return [
    item('pinned', '置顶', Pin, 'pinned'),
    item('starred', '收藏', Star, 'starred'),
    item('recent', '最近（默认）', Clock, 'recent'),
    ...(categories.length ? [
      { kind: 'divider', key: 'sep-cat' } as MenuEntry,
      ...categories.map((c): MenuEntry => {
        // 分类图标与 rail 同源渲染（自定义 icon 或按名推断），不再是通用 Tag
        const CatIco = (p: { size?: number }) =>
          <CategoryIcon icon={c.icon} name={c.name} size={p.size} />;
        return {
          kind: 'item', key: `cat-${c.id}`, label: c.name, icon: CatIco,
          check: cur === c.id, onClick: () => onMove({ cat: c.id }),
        };
      }),
    ] : []),
    { kind: 'input', key: 'new-cat', placeholder: '新建分类并移入…',
      onSubmit: v => { void (async () => {
        const cat = await createCategory(v.slice(0, 40));
        if (cat) onMove({ cat: cat.id });
      })(); } },
    ...projEntries,
  ];
}

/** 空间元信息：activeSpace → 标题/副题/图标 */
function spaceMeta(activeSpace: string, categories: CategoryInfo[]): {
  title: string; sub: string; icon?: ReactNode;
} {
  if (activeSpace === 'pinned') return { title: '置顶关注', sub: '钉住的重要任务' };
  if (activeSpace === 'starred') return { title: '收藏', sub: '打过星标的任务与项目' };
  if (activeSpace === 'archive') return { title: '归档', sub: '已收起的任务（可恢复）' };
  const cat = categories.find(c => `cat:${c.id}` === activeSpace);
  if (cat) return { title: cat.name, sub: '自定义空间', icon: <CategoryIcon icon={cat.icon} name={cat.name} size={13} /> };
  return { title: '最近', sub: '全部进行中的任务与项目' };
}

export default function Sidebar({ onNew, onAdmin, onNav, adminActive, beforeLeaveOverlay }: {
  onNew: () => void; onAdmin: (tab?: 'cost') => void;
  onNav?: () => void; adminActive?: boolean;
  /** 离开覆盖页（管理页 / 首页）前的守卫：返回 false 则不离开（v0.9.12 首页未保存改动） */
  beforeLeaveOverlay?: () => Promise<boolean>;
}) {
  // 字段级订阅（整店订阅会在 live delta 风暴下全列表重渲染）
  const sessions = useStore(s => s.sessions);
  const currentSid = useStore(s => s.currentSid);
  const openSession = useStore(s => s.openSession);
  const projects = useStore(s => s.projects);
  const categories = useStore(s => s.categories);
  const activeSpace = useStore(s => s.activeSpace);
  const listError = useStore(s => s.listError);   // LB-027：列表接口失败 → 红字+重试，不伪装空态
  // A5/T2：首屏条数按视口高度自适应（高屏不再 20 条就停+留白一片「更多」）。
  // 行高 ~34px + 余量：1500px 高屏 ≈ 42 条首屏；「更多」每次仍加一页。
  const fitLimit = () => Math.max(PAGE, Math.ceil((window.innerHeight - 220) / 34) + 8);
  const [limit, setLimit] = useState(fitLimit);
  // 窗口尺寸显著变化（跨档）时重算下限，避免矮窗拉太多
  useEffect(() => {
    const onResize = () => setLimit(l => Math.max(l, fitLimit()));
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);
  const [q, setQ] = useState('');
  // 自动填充修复②：readOnly 直到用户点进来（pointerdown/focus 翻成可输入）
  const [searchLive, setSearchLive] = useState(false);
  const [newProj, setNewProj] = useState(false);
  const [projTitle, setProjTitle] = useState('');

  useEffect(() => {
    void useStore.getState().loadProjects();
    void useStore.getState().loadCategories();
  }, []);

  // ---- 分区归桶 ----
  const activeSessions = sessions.filter(s => s.status === 'active');
  const archivedSessions = sessions.filter(s => s.status === 'archived');
  // 顶层任务行：独立会话 + 被置顶/收藏/分类「抽出」的项目子任务（项目内只留默认桶的）
  const topSessions = activeSessions.filter(s => !s.project_id || bucketOf(s) !== 'recent');
  const activeProjects = projects.filter(p => p.status === 'active');
  const archivedProjects = projects.filter(p => p.status === 'archived');
  const byProject = new Map<string, typeof activeSessions>();
  for (const s of activeSessions) {
    if (!s.project_id || bucketOf(s) !== 'recent') continue;
    if (!byProject.has(s.project_id)) byProject.set(s.project_id, []);
    byProject.get(s.project_id)!.push(s);
  }
  const kidsRunning = new Set(
    activeSessions
      .filter(s => s.project_id && s.active_turn?.status === 'running')
      .map(s => s.project_id!));
  const rowTs = rowTsOf(childTsByProject(sessions));   // 项目组随子任务最新动作落位
  const topRows: TopRow[] = [
    ...topSessions.map(s => ({ kind: 'session', s }) as TopRow),
    ...activeProjects.map(p => ({ kind: 'project', p }) as TopRow),
  ].sort(mkRowOrder(kidsRunning, rowTs));
  const rowsIn = (rows: TopRow[], b: RowBucket) => rows.filter(r => rowBucket(r) === b);

  // 归档：独立任务平铺；归档项目成组（子任务收进组里不重复平铺）
  const archivedByProject = new Map<string, typeof archivedSessions>();
  for (const s of archivedSessions) {
    if (!s.project_id) continue;
    if (!archivedByProject.has(s.project_id)) archivedByProject.set(s.project_id, []);
    archivedByProject.get(s.project_id)!.push(s);
  }
  const archivedTop: TopRow[] = [
    ...archivedSessions
      .filter(s => !s.project_id || !archivedProjects.some(p => p.id === s.project_id))
      .map(s => ({ kind: 'session', s }) as TopRow),
    ...archivedProjects.map(p => ({ kind: 'project', p }) as TopRow),
  ].sort((a, b) => rowTs(b) - rowTs(a));

  // ---- 当前空间的行（单桶渲染） ----
  // 「最近」= 跨分类时间线（2026-10-26 用户定调：点最近不区分分类，全部按
  // 最近列出）：全部独立会话（含置顶/收藏/带分类的——不再被桶抽走）+ 活跃
  // 项目组；项目子任务仍收组内（时间线不展开分类维度，避免组内外双份）。
  // 其余空间维持单桶视图（置顶/收藏/分类各自过滤）。
  const timelineRows: TopRow[] = [
    ...activeSessions.filter(s => !s.project_id)
      .map(s => ({ kind: 'session', s }) as TopRow),
    ...activeProjects.map(p => ({ kind: 'project', p }) as TopRow),
  ].sort(mkRowOrder(kidsRunning, rowTs));
  const cat = categories.find(c => `cat:${c.id}` === activeSpace);
  const spaceRows: TopRow[] = activeSpace === 'archive' ? archivedTop
    : activeSpace === 'pinned' ? rowsIn(topRows, 'pinned')
    : activeSpace === 'starred' ? rowsIn(topRows, 'starred')
    : cat ? rowsIn(topRows, cat.id)
    : timelineRows;
  const shownRows = activeSpace === 'recent'
    ? spaceRows.slice(0, limit) : spaceRows;
  const meta = spaceMeta(activeSpace, categories);

  // 真实口径：z.ai API 按量价（旧数据无该键时回落 CLI 口径）；total_all 含 cache read
  const allCost = sessions.reduce(
    (a, s) => a + (s.usage?.cost_api_usd ?? s.usage?.cost_usd ?? 0), 0);
  const allTokens = sessions.reduce(
    (a, s) => a + (s.usage?.total_all ?? s.usage?.total ?? 0), 0);

  // 搜索：标题子串（不分大小写），跨全部分区匹配，不受分页限制
  const query = q.trim().toLowerCase();
  const matches = query
    ? sessions.filter(s =>
        s.title.toLowerCase().includes(query)
        || (s.project_title ?? '').toLowerCase().includes(query))
    : [];
  const searching = query.length > 0;
  const overlay = !!adminActive;
  // 清 hash 离开覆盖页前的守卫（首页有未保存改动时问一句）；返回 false = 用户取消
  const leaveOverlay = async (): Promise<boolean> => {
    if (!overlay) return true;
    if (beforeLeaveOverlay && !(await beforeLeaveOverlay())) return false;
    location.hash = '';
    return true;
  };

  // 点会话即离开管理页/首页（清 hash 回到聊天视图）；移动端顺带收抽屉
  const openAndLeaveAdmin = async (sid: string) => {
    onNav?.();
    if (!(await leaveOverlay())) return;
    void openSession(sid);
  };

  // 分类内直接新建：任务零选择建完即进（title 自动），项目走内联输入
  const addTaskInSpace = async () => {
    try {
      const s = await useStore.getState().createSession(
        cat ? { category_id: cat.id } : {});
      if (!(await leaveOverlay())) return;
      void useStore.getState().openSession(s.id);
    } catch (e) {
      toast(`新建任务失败：${e instanceof Error ? e.message : e}`, false);
    }
  };
  const addProjectInSpace = async (title: string) => {
    try {
      await useStore.getState().createProject(title.slice(0, 80), cat?.id);
    } catch (e) {
      toast(`新建项目失败：${e instanceof Error ? e.message : e}`, false);
    }
  };

  const renderRow = (r: TopRow, archived = false) => r.kind === 'session'
    ? <SessionRow key={r.s.id} sid={r.s.id} archived={archived} hideCatId={cat?.id}
        onClick={() => openAndLeaveAdmin(r.s.id)} current={r.s.id === currentSid && !overlay} />
    : <ProjectGroup key={r.p.id} project={r.p}
        kids={(archived ? archivedByProject.get(r.p.id) : byProject.get(r.p.id)) ?? []}
        collapsed={archivedByProject.has(r.p.id) && archived ? true : undefined}
        onToggle={() => {}}
        onOpen={openAndLeaveAdmin} currentSid={currentSid} overlay={overlay} archived={archived} hideCatId={cat?.id}
        beforeLeave={leaveOverlay} />;

  return (
    <aside className="sidebar">
      <div className="space-head">
        <div className="space-title-row">
          <span className="space-ico">{meta.icon ?? <Clock size={13} />}</span>
          <div className="space-names">
            <span className="space-kicker">当前空间</span>
            <span className="space-name">{meta.title}</span>
          </div>
        </div>
        {activeSpace !== 'archive' && (
          <div className="space-actions">
            <button className="btn primary space-new" onClick={() => (cat ? void addTaskInSpace() : onNew())}>
              <Plus size={14} /> 新任务
            </button>
            <button className="btn ghost sm" onClick={() => setNewProj(v => !v)}>
              <Folder size={13} /> {newProj ? '收起' : '新建项目'}
            </button>
          </div>
        )}
        {newProj && (
          <input className="new-project-input" value={projTitle} autoFocus maxLength={80}
                 placeholder="项目名（回车创建，共享工作区的任务容器）"
                 onChange={e => setProjTitle(e.target.value)}
                 onKeyDown={async e => {
                   if (e.key === 'Escape') { setNewProj(false); setProjTitle(''); }
                   else if (e.key === 'Enter') {
                     const t = projTitle.trim();
                     if (!t) return;
                     setNewProj(false); setProjTitle('');
                     await addProjectInSpace(t);
                   }
                 }} />
        )}
      </div>
      {/* 搜索框曾触发浏览器密码自动填充（用户 12-19 15:1x 报障）。旧注释假设「Chrome 把 search 框
          排除在用户名候选外」不成立：Chromium 把 type=search 也算文本类输入；登录后登录门已卸载，
          页面只剩它一个文本类输入 → 被当成「仅用户名表单」，站点有已存凭据时聚焦就弹账号/密码建议，
          autocomplete=off 对密码管理器无效是 Chromium 既定策略（iOS Safari 同理）。三层修法：
          ① 诱饵登录表单：密码管理器以 <form> 为聚类单位，一对 username/current-password 把凭据
             绑定进这个表单，不再溢出到页面其它输入；不可见但不用 display:none / readonly（解析器会忽略）；
          ② 搜索框挂载时 readOnly，pointerdown（先于 focus）摘掉——挡「页面加载即自动填充」，
             iOS 上 readOnly 不弹键盘所以要在 focus 前翻；补 search 语义与无障碍属性；
          ③ 第三方密码管理器忽略属性（LastPass / 1Password / Bitwarden）。 */}
      <form className="pw-decoy" aria-hidden="true" tabIndex={-1} autoComplete="on">
        <input type="text" name="decoy-user" autoComplete="username" tabIndex={-1} readOnly={false} />
        <input type="password" name="decoy-pass" autoComplete="current-password" tabIndex={-1} readOnly={false} />
      </form>
      <div className="sidebar-search" role="search">
        <input type="search" name="search" value={q} placeholder="搜索任务…" maxLength={80}
          autoComplete="off" enterKeyHint="search" inputMode="search" autoCapitalize="off" spellCheck={false}
          role="searchbox" aria-label="搜索任务"
          data-lpignore="true" data-1p-ignore data-bwignore
          readOnly={!searchLive}
          onPointerDown={() => setSearchLive(true)}
          onFocus={() => setSearchLive(true)}
          onChange={e => setQ(e.target.value)}
          onKeyDown={e => { if (e.key === 'Escape') setQ(''); }} />
        {q && <button type="button" className="search-clear" title="清空"
          onClick={() => setQ('')}>×</button>}
      </div>
      <div className="sidebar-list">
        {listError && (
          <div className="sidebar-empty admin-msg err sidebar-list-error" role="alert">
            会话列表加载失败：{listError}
            <button className="link" style={{ marginLeft: 8 }}
                    onClick={() => void useStore.getState().loadSessions()}>重试</button>
          </div>
        )}
        {searching ? (
          <>
            {matches.map(s => (
              <div key={s.id} className="search-hit">
                {s.project_title && <span className="hit-project">{s.project_title} / </span>}
                <SessionRow sid={s.id} archived={s.status === 'archived'}
                  onClick={() => openAndLeaveAdmin(s.id)} current={s.id === currentSid && !overlay} />
              </div>
            ))}
            {matches.length === 0 && <div className="sidebar-empty">没有匹配的任务</div>}
          </>
        ) : (
          <>
            {shownRows.map(r => renderRow(r, activeSpace === 'archive'))}
            {activeSpace === 'recent' && shownRows.length < spaceRows.length && (
              <button className="more-btn" onClick={() => setLimit(l => l + PAGE)}>
                更多（还有 {spaceRows.length - shownRows.length} 个）
              </button>
            )}
            {activeSpace === 'recent' && shownRows.length >= spaceRows.length && limit > fitLimit() && (
              <button className="more-btn" onClick={() => setLimit(fitLimit())}>收起</button>
            )}
            {!searching && spaceRows.length === 0 && !listError && (
              <div className="sidebar-empty">
                {activeSpace === 'archive' ? '没有归档任务' : '这个空间还没有任务'}
              </div>
            )}
          </>
        )}
      </div>
      <div className="sidebar-foot">
        <UsageFoot allTokens={allTokens} allCost={allCost} onCost={() => onAdmin('cost')} />
      </div>
    </aside>
  );
}

/** 底栏用量按钮：累计 tokens / 真实成本；配置用了 GLM Coding Plan 时每 30s 与
 *  「额度剩余（5h / 周 / 月）」轮换（2026-12-21 用户需求）。额度拿不到（端点不是
 *  Coding Plan 站 / 无套餐 / 接口失败）只显示 token——与轮换前完全一致。悬停时
 *  暂停轮换（让人读完、点得中）；点击仍进成本分析。 */
function UsageFoot({ allTokens, allCost, onCost }: {
  allTokens: number; allCost: number; onCost: () => void;
}) {
  const quota = useCodingPlanQuota();
  const showQuota = !!quota?.ok && quota.windows.length > 0;
  const [phase, setPhase] = useState<'tokens' | 'quota'>('tokens');
  const hoverRef = useRef(false);           // 悬停态只给定时器看：不触发重渲染
  useEffect(() => {
    if (!showQuota) return;
    const t = setInterval(() => {
      if (hoverRef.current) return;         // 悬停暂停：读完 / 点得中再轮换
      setPhase(p => (p === 'tokens' ? 'quota' : 'tokens'));
    }, 30_000);
    return () => clearInterval(t);
  }, [showQuota]);
  const asQuota = showQuota && phase === 'quota';
  return (
    <button className="sidebar-usage" onClick={onCost}
            onMouseEnter={() => { hoverRef.current = true; }} onMouseLeave={() => { hoverRef.current = false; }}
            title={asQuota ? quotaTitle(quota!) : '真实成本（z.ai API 按量价）· 点击到管理中心的成本分析'}>
      <span key={asQuota ? 'quota' : 'tokens'} className="usage-swap">
        {asQuota ? (
          <>
            <span className="usage-kicker">额度</span>
            {quota!.windows.map((w, i) => (
              <span key={`${w.kind}-${w.number}-${i}`} className={`usage-win ${quotaLevel(w.remaining_pct)}`}>
                {quotaShortLabel(w)} <b>{Math.round(w.remaining_pct)}%</b>
              </span>
            ))}
          </>
        ) : (
          <>累计 <b>{fmtTokens(allTokens)}</b> tokens · <b>${allCost.toFixed(2)}</b></>
        )}
      </span>
    </button>
  );
}

/** 项目组行：折叠箭头 + 标题 + 计数 + 「…」菜单（子任务/改名/移动/归档）。
 *  子任务行缩进渲染在组内；归档项目在归档分区成组展示。 */
function ProjectGroup({ project, kids, collapsed: collapsedProp, onToggle, onOpen, currentSid, overlay, archived = false, hideCatId, beforeLeave }: {
  beforeLeave?: () => Promise<boolean>;
  project: ProjectInfo; kids: any[];
  collapsed?: boolean; onToggle: () => void;
  onOpen: (sid: string) => void; currentSid: string | null; overlay: boolean;
  archived?: boolean;
  /** 当前空间自身就是该分类时，子行不再重复显示分类标签 */
  hideCatId?: number;
}) {
  const categories = useStore(st => st.categories);
  const renameProject = useStore(s => s.renameProject);
  const archiveProject = useStore(s => s.archiveProject);
  const restoreProject = useStore(s => s.restoreProject);
  const purgeProject = useStore(s => s.purgeProject);
  const createSubtask = useStore(s => s.createSubtask);
  const moveProject = useStore(s => s.moveProject);
  const createCategory = useStore(s => s.createCategory);
  const setProjectRepo = useStore(s => s.setProjectRepo);
  const [editing, setEditing] = useState(false);
  const [repoEdit, setRepoEdit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [menuEl, setMenuEl] = useState<HTMLElement | null>(null);
  const [collapsedLocal, setCollapsedLocal] = useState(false);
  const collapsed = collapsedProp ?? collapsedLocal;
  const toggle = () => {
    if (collapsedProp === undefined) setCollapsedLocal(v => !v);
    else onToggle();
  };
  const commit = (v: string) => {
    const t = v.trim();
    if (t && t !== project.title) void renameProject(project.id, t.slice(0, 80));
    setEditing(false);
  };
  // rev11 项目规则遵循：绑定代码仓——任务目录落 <repo>/tasks/，仓内
  // CLAUDE.md/AGENTS.md 经宪法祖先链自动并入任务上下文（绑定即信任）
  const commitRepo = async (v: string) => {
    const r = v.trim();
    setRepoEdit(false);
    if (r === (project.repo ?? '')) return;
    try {
      const hint = await setProjectRepo(project.id, r);
      if (hint) toast(`代码仓绑定提示：${hint}`, false);
    } catch (e) { toast(`绑定失败：${e instanceof Error ? e.message : e}`, false); }
  };
  const addSub = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const s = await createSubtask(project.id);
      if (overlay && beforeLeave && !(await beforeLeave())) return;
      void useStore.getState().openSession(s.id);
    } catch (e) {
      toast(`新建任务失败：${e instanceof Error ? e.message : e}`, false);
    } finally { setBusy(false); }
  };
  const purge = async () => {
    if (!await askConfirm({ title: `彻底删除项目「${project.title}」？\n全部子任务与工作区文件一并删除，不可恢复。`, danger: true })) return;
    try { await purgeProject(project.id); }
    catch (e) { toast(`删除失败：${e instanceof Error ? e.message : e}`, false); }
  };
  const items: MenuEntry[] = archived ? [
    { key: 'restore', label: '恢复项目（子任务一并恢复）', icon: Undo,
      onClick: () => void restoreProject(project.id) },
    { key: 'purge', label: '彻底删除项目（含子任务）', icon: Trash, danger: true,
      onClick: () => void purge() },
  ] : [
    { key: 'move', label: '移动到…', icon: ArrowRight, subTitle: '移动到',
      sub: moveEntries(bucketOf(project), d => void moveProject(project.id, d),
                       categories, createCategory) },
    { key: 'sub', label: '新建任务（共享工作区）', icon: Plus, onClick: () => void addSub() },
    { key: 'rename', label: '改名', icon: Pencil, onClick: () => setEditing(true) },
    { key: 'repo', label: project.repo ? '改绑/解绑代码仓…' : '绑定代码仓（遵循仓内规则）…',
      icon: Code, onClick: () => setRepoEdit(true) },
    { kind: 'divider', key: 'sep-arch' } as MenuEntry,
    { key: 'archive', label: '归档项目（子任务一并归档）', icon: Archive,
      onClick: () => void archiveProject(project.id) },
    { key: 'purge', label: '删除项目（含全部子任务与工作区）', icon: Trash, danger: true,
      onClick: () => void purge() },
  ];
  return (
    <div className={`project-group ${collapsed ? 'collapsed' : ''}`}>
      <div className={`project-row ${menuEl ? 'menu-open' : ''}`} title="项目：同工作区多任务容器（双击改名）"
           onClick={toggle}
           onDoubleClick={e => { e.stopPropagation(); if (!archived) setEditing(true); }}>
        <span className="proj-chevron">{collapsed ? <ChevronRight size={12} /> : <ChevronDown size={12} />}</span>
        <Folder size={13} />
        {editing
          ? <input className="row-edit" defaultValue={project.title} autoFocus maxLength={80}
              onClick={e => e.stopPropagation()}
              onKeyDown={e => {
                if (e.key === 'Enter') commit((e.target as HTMLInputElement).value);
                else if (e.key === 'Escape') setEditing(false);
              }}
              onBlur={e => commit(e.target.value)}  autoComplete="off"/>
          : <span className="row-title">{project.title}</span>}
        {!editing && !archived && project.pinned ? <Pin size={11} className="row-flag pin" /> : null}
        {!editing && !archived && project.starred ? <Star size={11} filled className="row-flag star" /> : null}
        {!editing && project.repo
          ? <span className="row-flag" title={`已绑代码仓：${project.repo}（任务目录落仓内 tasks/，仓规则自动并入宪法）`}>
              <Code size={11} />
            </span> : null}
        {!editing && <span className="proj-count">{kids.length}</span>}
        {!editing && <AttnChips a={sumAttn(kids)} title="项目内任务" />}
        {!editing && (
          <span className="row-ops">
            <button className="row-op" title="更多操作"
                    onClick={e => { e.stopPropagation(); setMenuEl(e.currentTarget); }}>
              <MoreVertical size={14} />
            </button>
          </span>
        )}
      </div>
      {repoEdit && !archived && (
        <div className="proj-repo-row">
          <Code size={12} />
          <input className="row-edit" defaultValue={project.repo ?? ''} autoFocus
                 placeholder="代码仓绝对路径（如 /data/code/foo；清空=解绑）回车确认"
                 onClick={e => e.stopPropagation()}
                 onKeyDown={e => {
                   if (e.key === 'Enter') void commitRepo((e.target as HTMLInputElement).value);
                   else if (e.key === 'Escape') setRepoEdit(false);
                 }}
                 onBlur={e => void commitRepo(e.target.value)}  autoComplete="off"/>
        </div>
      )}
      {!collapsed && kids.map(k => (
        <div className="proj-kid" key={k.id}>
          <SessionRow sid={k.id} onClick={() => onOpen(k.id)} current={k.id === currentSid && !overlay} hideCatId={hideCatId} />
        </div>
      ))}
      {!collapsed && !archived && kids.length === 0 && (
        <button className="proj-empty-add" onClick={() => void addSub()}>
          <Plus size={12} /> 还没有任务，点这里开一个
        </button>
      )}
      {menuEl && <PopupMenu anchor={menuEl} items={items} onClose={() => setMenuEl(null)} />}
    </div>
  );
}

function SessionRow({ sid, onClick, current, archived = false, hideCatId }: {
  sid: string; onClick: () => void; current: boolean; archived?: boolean;
  /** 当前空间自身就是该分类时不重复显示分类标签（2026-12-19 用户：加入了分组的任务在左侧列表要展示分组标签） */
  hideCatId?: number;
}) {
  const s = useStore(st => st.sessions.find(x => x.id === sid))!;
  const categories = useStore(st => st.categories);
  const setActiveSpace = useStore(s => s.setActiveSpace);
  // 分类标签：任务所属分类仍存在才显示（分类被删后后端连坐清 category_id，这里兑底不见）
  const catChip = s.category_id != null ? categories.find(c => c.id === s.category_id) : undefined;
  const archiveSession = useStore(s => s.archiveSession);
  const restoreSession = useStore(s => s.restoreSession);
  const purgeSession = useStore(s => s.purgeSession);
  const renameSession = useStore(s => s.renameSession);
  const promoteSession = useStore(s => s.promoteSession);
  const moveSession = useStore(s => s.moveSession);
  const moveSessionToProject = useStore(s => s.moveSessionToProject);
  const createProject = useStore(s => s.createProject);
  const projects = useStore(s => s.projects);
  const openProps = useStore(s => s.openProps);
  const createCategory = useStore(s => s.createCategory);
  const [editing, setEditing] = useState(false);
  const [menuEl, setMenuEl] = useState<HTMLElement | null>(null);
  const running = s.active_turn?.status === 'running' || s.active_turn?.status === 'queued';

  // v0.9.22 移动到项目：后端搬目录（守卫在服务端），成功/失败都 toast
  const moveToProject = async (pid: string | null) => {
    try {
      const d = await moveSessionToProject(sid, pid);
      const name = pid ? (projects.find(p => p.id === pid)?.title ?? '项目') : '';
      toast(pid
        ? `已移入项目「${name}」${d.inputs_merged ? `（${d.inputs_merged} 个附件并入项目共享输入）` : ''}`
        : '已移出项目，成为独立任务', true);
    } catch (e) {
      toast(`移动失败：${e instanceof Error ? e.message : e}`, false);
    }
  };
  const createProjectAndMove = async (title: string) => {
    try {
      const p = await createProject(title);
      await moveToProject(p.id);
    } catch (e) {
      toast(`新建项目失败：${e instanceof Error ? e.message : e}`, false);
    }
  };

  const commit = (v: string) => {
    const t = v.trim();
    if (t && t !== s.title) void renameSession(sid, t.slice(0, 80));
    setEditing(false);
  };

  const purge = async () => {
    if (!await askConfirm({ title: `彻底删除「${s.title}」？\n工作区文件将一并删除，不可恢复。`, danger: true })) return;
    try {
      await purgeSession(sid);
    } catch (e) {
      toast(`删除失败：${e instanceof Error ? e.message : e}`, false);
    }
  };

  const items: MenuEntry[] = archived ? [
    { key: 'props', label: '属性', icon: Settings,
      onClick: () => void openProps(s.id) },
    { key: 'restore', label: '恢复为进行中', icon: Undo,
      onClick: () => void restoreSession(s.id) },
    { key: 'purge', label: '彻底删除（含工作区）', icon: Trash, danger: true,
      onClick: () => void purge() },
  ] : [
    { key: 'props', label: '属性（参数/安全/挂接）', icon: Settings,
      onClick: () => void openProps(s.id) },
    { key: 'move', label: '移动到…', icon: ArrowRight, subTitle: '移动到',
      sub: moveEntries(bucketOf(s), d => void moveSession(s.id, d), categories, createCategory, {
        current: s.project_id ?? null,
        list: projects.filter(p => p.status === 'active' && p.id !== s.project_id),
        onMove: pid => void moveToProject(pid),
        onCreate: title => void createProjectAndMove(title),
      }) },
    { key: 'rename', label: '改名', icon: Pencil, onClick: () => setEditing(true) },
    ...(!s.project_id ? [{
      key: 'promote', label: '升级为项目（共享工作区容器）', icon: Box,
      onClick: () => void promoteSession(s.id),
    }] : []),
    // v0.9.15：定时唤醒不置顶——周期性任务的唤醒 turn 不把会话顶到「最近」最上（用户手动消息照常置顶）
    { key: 'nobump', label: '定时唤醒不置顶', icon: Clock, check: !!s.no_bump_wake,
      onClick: () => void useStore.getState().patchSession(s.id, { no_bump_wake: s.no_bump_wake ? 0 : 1 }) },
    { kind: 'divider', key: 'sep-arch' } as MenuEntry,
    { key: 'archive', label: '归档', icon: Archive,
      onClick: () => void archiveSession(s.id) },
    { key: 'purge', label: '删除（含工作区，不可恢复）', icon: Trash, danger: true,
      onClick: () => void purge() },
  ];

  const ProfIcon = PROFILE_ICON[s.profile] ?? Bot;
  return (
    <div className={`session-row ${current ? 'current' : ''} ${editing ? 'editing' : ''} ${menuEl ? 'menu-open' : ''}`}
      title={s.project_title ? `${s.project_title} / ${s.title}（双击改名）` : `${s.title}（双击改名）`}
      onClick={editing ? undefined : onClick}
      onDoubleClick={e => { e.stopPropagation(); if (!archived) setEditing(true); }}>
      <span className="row-icon"><ProfIcon size={14} /></span>
      {editing
        ? <input className="row-edit" defaultValue={s.title} autoFocus maxLength={80}
            onClick={e => e.stopPropagation()}
            onKeyDown={e => {
              if (e.key === 'Enter') commit((e.target as HTMLInputElement).value);
              else if (e.key === 'Escape') setEditing(false);
            }}
            onBlur={e => commit(e.target.value)}  autoComplete="off"/>
        : <span className="row-title">{s.title}</span>}
      {!editing && catChip && catChip.id !== hideCatId && (
        <span className="row-cat" title={`分类：${catChip.name}（点击切到该空间）`}
              data-cat-id={catChip.id}
              onClick={e => { e.stopPropagation(); setActiveSpace(`cat:${catChip.id}`); }}>
          <CategoryIcon icon={catChip.icon} name={catChip.name} size={11} />
          <span className="row-cat-name">{catChip.name}</span>
        </span>
      )}
      {!editing && !archived && <AttnChips a={s.attention} />}
      {!editing && !archived && s.pinned ? <Pin size={11} className="row-flag pin" /> : null}
      {!editing && !archived && s.starred ? <Star size={11} filled className="row-flag star" /> : null}
      {running && !editing && <span className="row-status run" title={s.active_turn!.status} />}
      {!editing && (
        <span className="row-ops">
          <button className="row-op" title="更多操作"
            onClick={e => { e.stopPropagation(); setMenuEl(e.currentTarget); }}>
            <MoreVertical size={14} />
          </button>
        </span>
      )}
      {menuEl && <PopupMenu anchor={menuEl} items={items} onClose={() => setMenuEl(null)} />}
    </div>
  );
}
