import { useEffect, useState } from 'react';
import { useStore } from './stores/sessions';
import { api, isUnauthorized } from './api/client';
import IconRail from './components/IconRail';
import Sidebar from './components/Sidebar';
import SessionView from './components/SessionView';
import AdminPanel from './components/AdminPanel';
import type { AdminTab } from './components/AdminPanel';
import OrgPage from './components/OrgPage';
import HomePage from './components/HomePage';
import ConfirmLedgerPage from './components/ConfirmLedgerPage';
import { confirmLeaveHome } from './stores/home';
import { useConfirmations } from './stores/confirmations';
import Toasts from './components/Toasts';
import ConfirmDialog from './components/ConfirmDialog';   // BD-2：全局确认框（askConfirm 驱动）
import TokenGate from './components/TokenGate';
import SetupWizard from './components/SetupWizard';
import { Menu, Plus, Flask, Code, FileDoc, RotateCw } from './components/icons';
import { toast } from './stores/toasts';

/** 极简 hash 路由：#/admin（#/admin/<tab> 指定标签，#/cost 为旧链兼容）→
 *  管理页；其余 → 会话/欢迎页（可刷新可收藏） */
function useHash(): [string, (h: string) => void] {
  const [hash, setHash] = useState(() => location.hash);
  useEffect(() => {
    const onHash = () => setHash(location.hash);
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);
  return [hash, (h: string) => { location.hash = h; }];
}

export default function App() {
  const { loadSessions, loadMeta, currentSid, createSession, openSession } = useStore();
  const theme = useStore(s => s.theme);
  const [hash, setHash] = useHash();
  const [stale, setStale] = useState(false);
  // #/cost 为旧深链兼容（等同 #/admin/cost）
  const admin = hash.startsWith('#/admin') || hash.startsWith('#/cost');
  const org = hash.startsWith('#/org');   // DW-3：组织架构页（数字员工）
  const home = hash === '#/home';         // v0.9.12：首页（可自定义 widget 看板）
  const ledger = hash.startsWith('#/confirmations');   // v0.9.13：待确认账本（?sid= 按会话过滤）
  const ledgerSid = ledger ? (new URLSearchParams(hash.split('?')[1] ?? '').get('sid') ?? undefined) : undefined;
  const path = hash.split('?')[0];
  const adminTab: AdminTab | undefined =
    path.startsWith('#/admin/tasks') ? 'tasks'
    : path.startsWith('#/admin/skills') ? 'skills'
    : path.startsWith('#/admin/tools') ? 'tools'
    : path.startsWith('#/admin/settings') ? 'settings'
    : path.startsWith('#/admin/schedules') ? 'schedules'
    : path.startsWith('#/admin/memory') ? 'memory'
    : path.startsWith('#/admin/activity') ? 'activity'
    : path.startsWith('#/admin/webhooks') ? 'webhooks'
    : path.startsWith('#/admin/security') ? 'security'
    : path.startsWith('#/admin/resources') ? 'resources'
    : path.startsWith('#/admin/routines') ? 'routines'
    : path.startsWith('#/admin/system') ? 'system'
    // 'egress' 流量 tab 已并入安全 tab 出口卡（AC-2.3）——旧深链落到安全
    : path.startsWith('#/admin/egress') ? 'security'
    : (path === '#/admin/cost' || path === '#/cost') ? 'cost'
    : undefined;
  // #/admin/schedules?sid=xxx → 管理页定时 tab + 会话过滤（会话头徽章跳转目标）
  const filterSid = adminTab === 'schedules'
    ? new URLSearchParams(hash.split('?')[1] ?? '').get('sid') ?? undefined
    : undefined;
  const [navOpen, setNavOpen] = useState(false);   // 移动端侧栏抽屉（桌面常显不受影响）
  // v0.9.12：离开首页（rail 首页再点 / 管理页 / 组织页 / 定时页）有未保存布局改动先问一句（confirmLeaveHome 单点；
  // 侧栏点会话清 hash 走 Sidebar 的 beforeLeaveOverlay）。取消 → 不动。
  const go = async (h: string) => { if (await confirmLeaveHome(home)) setHash(h); };

  // v0.9.13：待确认记账轮询（30s，页面可见时）——rail 首页红点 / 会话头徽标 / 首页 widget 的数据源
  useEffect(() => {
    const cf = useConfirmations.getState();
    cf.startPolling();
    return () => cf.stopPolling();
  }, []);

  // PERF-1：轮询降频——可见 10s / 失焦暂停 / 回焦立即补一次（此前固定
  // 5s 无脑轮询，列表接口 N+1 时代是持续写锁压力的放大器）
  useEffect(() => {
    void loadSessions();
    void loadMeta();
    const tick = () => { if (!document.hidden) void loadSessions(); };
    let t: number | undefined;
    const start = () => { t = window.setInterval(tick, 10000); };
    const stop = () => { if (t !== undefined) { clearInterval(t); t = undefined; } };
    const onVis = () => {
      if (document.hidden) stop();
      else { void loadSessions(); start(); }
    };
    start();
    document.addEventListener("visibilitychange", onVis);
    return () => { stop(); document.removeEventListener("visibilitychange", onVis); };
  }, []);

  // 发版感知（v0.7.29 修复）：stale-pill 自 workdaddy 迁来后一直缺触发
  // 逻辑（死 UI——发版后长驻页/PWA 无从感知）。60s 轮询 /api/health 的
  // release.version 与首查基线比对，变化即亮「平台已更新 · 点击刷新」。
  // 走 api() 封装（W0 强制认证态下裸 fetch 会 401）；release 字段仅
  // release 构建有 RELEASE.json（dev/git 仓为空 dict——跳过不误报）。
  useEffect(() => {
    let base: string | null = null;
    let alive = true;
    const check = async () => {
      try {
        const d = await api<{ release?: { version?: string } }>('/api/health');
        const v = d?.release?.version;
        if (!alive || !v) return;
        if (base === null) base = v;
        else if (v !== base) setStale(true);
      } catch { /* 瞬断/401 不误报 */ }
    };
    void check();
    const t = window.setInterval(check, 60000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  // 主题同步：<html data-theme> + PWA 状态栏颜色（meta theme-color）
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.querySelector('meta[name="theme-color"]')
      ?.setAttribute('content', theme === 'light' ? '#f8fafc' : '#16181d');
  }, [theme]);

  // 刷新/重开恢复上次会话（PWA 点 Dock 直达 + 任务跑着时刷新不失联）
  useEffect(() => {
    const last = localStorage.getItem('helmopc_sid') ?? localStorage.getItem('loadn_sid') ?? localStorage.getItem('wd_sid');
    if (!last) return;
    // 匿名重开（cookie 过期/服务重启换密钥）：openSession 的 401 同 LB-014——
    // 登录门已由 api() 的 wd-unauthorized 兜底，不冒成未捕获拒绝；其它错误照抛
    void (async () => {
      const st = useStore.getState();
      if (!st.sessions.length) await st.loadSessions();
      if (useStore.getState().currentSid) return;
      if (useStore.getState().sessions.some(s => s.id === last))
        await useStore.getState().openSession(last);
    })().catch(e => { if (!isUnauthorized(e)) throw e; });
  }, []);

  // 前台恢复即拉新：iOS PWA 后台冻结定时器与 SSE 重连退避，回前台不等
  // 5s 轮询周期——立即 resync（列表 + 当前会话 + SSE 死线重建），否则
  // 界面停在后台前的最后一帧（"一直运行中"假象）
  useEffect(() => {
    const wake = () => {
      if (document.visibilityState !== 'visible') return;
      void useStore.getState().resync();
    };
    document.addEventListener('visibilitychange', wake);
    window.addEventListener('focus', wake);
    return () => {
      document.removeEventListener('visibilitychange', wake);
      window.removeEventListener('focus', wake);
    };
  }, []);

  // 版本巡检：正在跑的 bundle hash vs 线上 index.html 引用的 hash——
  // 部署后还开着的旧标签页继续跑旧代码（看着像"修复没生效"），30s 对比一次，
  // 变了就挂出刷新横幅
  useEffect(() => {
    const loaded = document.querySelector('script[src*="/assets/index-"]')
      ?.getAttribute('src')?.match(/index-([A-Za-z0-9_-]+)\.js/)?.[1];
    if (!loaded) return;
    const check = async () => {
      try {
        const html = await (await fetch('/', { cache: 'no-store' })).text();
        const cur = html.match(/index-([A-Za-z0-9_-]+)\.js/)?.[1];
        if (cur && cur !== loaded) setStale(true);
      } catch { /* 网络抖动忽略 */ }
    };
    void check();
    const t = setInterval(() => void check(), 30000);
    return () => clearInterval(t);
  }, []);

  // 零选择新建：一键建会话（标题/角色/skills 全自动），进去直接打字
  const quickNew = async () => {
    setNavOpen(false);
    try {
      const s = await createSession({});
      await openSession(s.id);
    } catch (e) {
      toast(String(e), false);
    }
  };

  return (
    <div className={`app ${navOpen ? 'nav-open' : ''}`}>
      <TokenGate />
      {/* 初始化引导（2026-12-23）：端点未配置时自动开；保存后刷 engines 状态 */}
      <SetupWizard onNew={() => void quickNew()} onApplied={() => { void loadMeta(); }} />
      <Toasts />
      <ConfirmDialog />
      {stale && (
        <button className="stale-pill" title="平台已更新，当前页面还在跑旧版本"
          onClick={() => location.reload()}>
          <RotateCw size={13} /> 平台已更新 · 点击刷新
        </button>
      )}
      {navOpen && <div className="scrim nav" onClick={() => setNavOpen(false)} />}
      <div className="nav-col">
        <IconRail
          onHome={() => { setNavOpen(false); void go(home ? '' : '#/home'); }}
          homeActive={home}
          onAdmin={tab => {
            setNavOpen(false);
            // AC-3.2：统一语义——已在管理页（任意子 tab）点击=退出；不在=进入（tab 参数仅入口快捷）
            void go(admin ? '' : (tab === 'cost' ? '#/admin/cost' : '#/admin'));
          }}
          adminActive={admin}
          onOrg={() => { setNavOpen(false); void go(org ? '' : '#/org'); }}
          orgActive={org}
          // 定时任务直达（rail 归档下方）：已在定时页点击=收起，否则进入既有定时页。
          // adminTab 跟得上 tab 内切换——AdminPanel 切 tab 后补发 hashchange
          onSchedules={() => {
            setNavOpen(false);
            void go(adminTab === 'schedules' ? '' : '#/admin/schedules');
          }}
          schedulesActive={admin && adminTab === 'schedules'} />
        <Sidebar
          onNew={() => void quickNew()}
          onAdmin={tab => {
            setNavOpen(false);
            void go(admin ? '' : (tab === 'cost' ? '#/admin/cost' : '#/admin'));
          }}
          onNav={() => setNavOpen(false)}
          // 首页在场时侧栏同管理页语义：点会话即清 hash 离开首页、不高亮当前会话；有未保存改动先问
          beforeLeaveOverlay={() => confirmLeaveHome(home)}
          adminActive={admin || home || ledger} />
      </div>
      <main className="main">
        {org
          ? <OrgPage onClose={() => setHash('')} />
          : home
          ? <HomePage onNew={() => void quickNew()} onMenu={() => setNavOpen(true)} />
          : ledger
          ? <ConfirmLedgerPage sid={ledgerSid} onMenu={() => setNavOpen(true)} />
          : admin
          ? <AdminPanel onClose={() => { setHash(''); void loadMeta(); }}
              initialTab={adminTab} filterSid={filterSid}
              onClearFilter={() => setHash('#/admin/schedules')} />
          : currentSid
            ? <SessionView onMenu={() => setNavOpen(true)} />
            : <Welcome onNew={() => void quickNew()} onMenu={() => setNavOpen(true)} />}
      </main>
    </div>
  );
}

function Welcome({ onNew, onMenu }: { onNew: () => void; onMenu: () => void }) {
  return (
    <div className="welcome">
      <button className="menu-btn welcome-menu" title="任务列表" onClick={onMenu}><Menu size={18} /></button>
      <div className="welcome-card">
        <img className="welcome-logo" src="/icons/apple-touch-icon.png?v=20251218" alt="HelmOPC" />
        <h1>HelmOPC</h1>
        <p>多 agent 任务平台 · 每个对话一个独立工作区 · 引擎可选（helmopc / Claude Code / opencode）</p>
        <button className="btn primary" onClick={onNew}><Plus size={15} /> 新建任务</button>
        <div className="welcome-hints">
          <span><Flask size={14} /> 深度研究（多轮搜索 + 引用审计）</span>
          <span><Code size={14} /> 编程分析（独立工作区写码执行）</span>
          <span><FileDoc size={14} /> 产物导出（md / html / docx）</span>
        </div>
      </div>
    </div>
  );
}
