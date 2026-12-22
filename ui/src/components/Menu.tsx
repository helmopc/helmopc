// 弹出菜单（侧栏行「…」共用）：portal 到 body 的 fixed 定位，锚点矩形贴边翻折。
// 二级子菜单（「移动到」等带 sub 的项）：鼠标悬停即展开（短暂延时防划过误开），
// 贴父项右侧、越界左翻、贴底收高；键盘 → 展开、← 收起；点击/触屏点父项切换。
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { ComponentType, KeyboardEvent } from 'react';
import { createPortal } from 'react-dom';
import { ChevronRight } from './icons';

export type MenuEntry =
  | { kind?: 'item'; key: string; label: string;
      icon?: ComponentType<{ size?: number }>;
      danger?: boolean; check?: boolean;
      onClick?: () => void; sub?: MenuEntry[]; subTitle?: string }
  | { kind: 'divider'; key: string }
  | { kind: 'caption'; key: string; label: string }
  | { kind: 'input'; key: string; placeholder: string;
      onSubmit: (v: string) => void };

type ItemEntry = Extract<MenuEntry, { kind?: 'item' }>;

const MENU_W = 216;
const VH_PAD = 8;
const FLY_GAP = 2;
/** 悬停展开/收起延时：划过相邻项不闪开；从父项斜着移向子菜单不闪关 */
const OPEN_DELAY_MS = 110;
const CLOSE_DELAY_MS = 240;

type Fly = { key: string; title: string; items: MenuEntry[]; anchor: HTMLElement };

export default function PopupMenu({ anchor, items, onClose }: {
  anchor: HTMLElement; items: MenuEntry[]; onClose: () => void;
}) {
  const [fly, setFly] = useState<Fly | null>(null);
  const [flyPos, setFlyPos] = useState<{ left: number; top: number; maxH: number } | null>(null);
  const [pos, setPos] = useState<{ x: number; y: number; up: boolean } | null>(null);
  const ref = useRef<HTMLDivElement>(null);
  const flyRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const openTimer = useRef<number | null>(null);
  const closeTimer = useRef<number | null>(null);
  const focusFly = useRef(false);          // 键盘展开时：焦点移进子菜单首项
  // 锚点矩形只在挂载瞬间取一次：「…」按钮 :hover 才显示（display:none 时 rect
  // 全零），鼠标早已离开行，live 重读会拿到零矩形 → 菜单飞到视口左上角
  const rectRef = useRef(anchor.getBoundingClientRect());

  // 定位：右对齐锚点，越界左移；高度撑出视口则向上翻折（渲染后量高）
  useLayoutEffect(() => {
    const r = rectRef.current;
    const vw = window.innerWidth, vh = window.innerHeight;
    const h = ref.current?.offsetHeight ?? 0;
    const x = Math.min(Math.max(r.right - MENU_W, VH_PAD), vw - MENU_W - VH_PAD);
    let y = r.bottom + 4;
    if (y + h > vh - VH_PAD) y = Math.max(VH_PAD, r.top - h - 4);
    setPos({ x, y, up: y < r.bottom });
  }, []);

  // 子菜单定位：贴父项右侧，右侧放不下左翻到主面板左侧；顶对齐父项（减主面板
  // 内边距对齐行），底部按视口收高（内容多时自身滚动）
  useLayoutEffect(() => {
    if (!fly || !ref.current) { setFlyPos(null); return; }
    const vw = window.innerWidth, vh = window.innerHeight;
    const pr = fly.anchor.getBoundingClientRect();
    const main = ref.current.getBoundingClientRect();
    let left = pr.right + FLY_GAP;
    if (left + MENU_W > vw - VH_PAD) left = Math.max(VH_PAD, main.left - MENU_W - FLY_GAP);
    const top = Math.max(VH_PAD, Math.min(pr.top - 7, vh - VH_PAD - 48));
    const maxH = Math.max(96, vh - VH_PAD - top);
    setFlyPos(prev => prev && prev.left === left && prev.top === top && prev.maxH === maxH
      ? prev : { left, top, maxH });
  }, [fly]);

  // 键盘展开：子菜单首次渲染出来后焦点移进首项（定位是渲染后量的，须等 flyPos 落定）
  useEffect(() => {
    if (!fly || !flyPos || !focusFly.current) return;
    focusFly.current = false;
    const first = flyRef.current?.querySelector<HTMLElement>('.wd-menu-item, .wd-menu-input');
    first?.focus({ preventScroll: true });
  }, [fly, flyPos]);

  // 顶层有内联输入项时聚焦（preventScroll：autoFocus 会把焦点元素滚进视图，
  // 连带滚动页面里不相关的滚动容器——实测 .chat-stream 跟着滚）
  useEffect(() => {
    inputRef.current?.focus({ preventScroll: true });
  }, []);

  const cancelTimers = () => {
    if (openTimer.current != null) { window.clearTimeout(openTimer.current); openTimer.current = null; }
    if (closeTimer.current != null) { window.clearTimeout(closeTimer.current); closeTimer.current = null; }
  };
  const closeFlySoon = () => {
    cancelTimers();
    closeTimer.current = window.setTimeout(() => { closeTimer.current = null; setFly(null); }, CLOSE_DELAY_MS);
  };
  const mkFly = (it: ItemEntry, el: HTMLElement): Fly =>
    ({ key: it.key, title: it.subTitle ?? it.label, items: it.sub ?? [], anchor: el });
  const openFly = (it: ItemEntry, el: HTMLElement) =>
    setFly(prev => (prev && prev.anchor === el ? prev : mkFly(it, el)));

  // 关闭：外部按压 / Esc / 锚点祖先链滚动（侧栏列表滚动=菜单脱锚该关）/
  // 窗口变化。**不挂全局捕获**：主区聊天流等无关滚动器自己滚不该关菜单
  useEffect(() => {
    const onDown = (e: PointerEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    const onKey = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    const onScroll = () => onClose();
    const chain: (Element | Window)[] = [window];
    for (let el: Element | null = anchor; el; el = el.parentElement) chain.push(el);
    document.addEventListener('pointerdown', onDown, true);
    document.addEventListener('keydown', onKey);
    for (const t of chain) t.addEventListener('scroll', onScroll);
    window.addEventListener('resize', onClose);
    return () => {
      document.removeEventListener('pointerdown', onDown, true);
      document.removeEventListener('keydown', onKey);
      for (const t of chain) t.removeEventListener('scroll', onScroll);
      window.removeEventListener('resize', onClose);
      // 注意：这里不再 cancelTimers()——本 effect 的依赖是 [anchor, onClose]，父组件
      // （SessionRow/ProjectGroup）任意重渲染都会换 onClose 身份 → cleanup 重跑；此前
      // 在 cleanup 里取消计时会把刚排的 110ms「待开」计时杀掉：从同级项移到带子菜单
      // 的项时（leave→enter 派发后紧接着一次父级提交）子菜单第二次悬停永不重开
      // （test_browser_move_to_project 本地 5/5 复现；加钩子改变亚毫秒时序即不复现）。
      // 计时只在卸载时清（见下方独立 effect）。
    };
  }, [anchor, onClose]);

  // 卸载才清计时：挂起的开/关计时落到已卸载组件的 setFly 本就是空操作，但别留句柄
  useEffect(() => () => cancelTimers(), []);  // eslint-disable-line react-hooks/exhaustive-deps

  // 主面板行：悬停带 sub 的项延时展开（已开着别的子菜单则立即换）；悬停普通项
  // 立即收起子菜单（用户在往别的项走）。子菜单内行：只取消待收起的计时。
  // 触屏无悬停：mouseenter 在点按时才来，随后的 click 负责切换（延时开会被
  // click 里的 cancelTimers 取消，不会「开了又关」）
  const onEnter = (it: ItemEntry, el: HTMLElement, inFly: boolean) => {
    cancelTimers();
    if (inFly) return;
    if (it.sub) {
      if (fly) openFly(it, el);
      else openTimer.current = window.setTimeout(() => { openTimer.current = null; openFly(it, el); }, OPEN_DELAY_MS);
    } else {
      setFly(null);
    }
  };
  const onLeave = () => closeFlySoon();

  const onClickItem = (it: ItemEntry, el: HTMLElement) => {
    if (it.sub) {
      cancelTimers();
      setFly(prev => (prev && prev.anchor === el ? null : mkFly(it, el)));
    } else { it.onClick?.(); onClose(); }
  };
  const onKeyItem = (it: ItemEntry, el: HTMLElement, e: KeyboardEvent) => {
    if (it.sub && (e.key === 'ArrowRight' || e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault();
      cancelTimers();
      focusFly.current = true;
      openFly(it, el);
    }
  };
  const onKeyFly = (f: Fly, e: KeyboardEvent) => {
    if (e.key === 'ArrowLeft') {
      e.preventDefault(); e.stopPropagation();
      cancelTimers();
      setFly(null);
      f.anchor.focus({ preventScroll: true });
    }
  };

  const renderEntry = (it: MenuEntry, inFly: boolean) => {
    if (it.kind === 'divider') return <div key={it.key} className="wd-menu-sep" />;
    if (it.kind === 'caption') return <div key={it.key} className="wd-menu-cap">{it.label}</div>;
    if (it.kind === 'input') return (
      <input key={it.key} className="wd-menu-input" maxLength={40}
             placeholder={it.placeholder} aria-label={it.placeholder}
             onClick={e => e.stopPropagation()}
             onKeyDown={e => {
               if (e.key === 'Enter') {
                 const v = e.currentTarget.value.trim();
                 if (v) { it.onSubmit(v); onClose(); }
               }
             }}  autoComplete="off"/>
    );
    const Icon = it.icon;
    const isOpen = !!fly && fly.key === it.key;
    return (
      <button key={it.key} className={`wd-menu-item ${it.danger ? 'danger' : ''}`}
              aria-haspopup={it.sub ? 'menu' : undefined} aria-expanded={it.sub ? isOpen : undefined}
              onMouseEnter={e => onEnter(it, e.currentTarget, inFly)}
              onMouseLeave={onLeave}
              onClick={e => onClickItem(it, e.currentTarget)}
              onKeyDown={e => onKeyItem(it, e.currentTarget, e)}>
        {Icon && <Icon size={14} />}
        <span className="wd-menu-label">{it.label}</span>
        {it.sub ? <ChevronRight size={13} className="wd-menu-sub" />
          : it.check ? <span className="wd-menu-check" aria-hidden="true" /> : null}
      </button>
    );
  };

  return createPortal(
    // 面板内的点击/双击不得沿 React 树冒泡回锚点所在行：portal 只改 DOM 挂点，合成事件
    // 仍按组件树冒泡——此前点「改名/置顶/移动到…」会同时触发行 onClick（打开该会话；
    // 项目行则切换折叠、双击进改名），与 /move 搬目录并发时 openSession 的
    // skill-suggest 读到「DB 旧路径、目录已搬走」404（test_browser_move_to_project 的
    // 控制台零 error 断言在快慢机上偶发红）。
    <div className="wd-menu" ref={ref} role="menu" style={pos
      ? { left: pos.x, top: pos.y, width: MENU_W, maxHeight: `calc(100vh - ${2 * VH_PAD}px)` }
      : { visibility: 'hidden' }}
      onClick={e => e.stopPropagation()} onDoubleClick={e => e.stopPropagation()}>
      {items.map(it => renderEntry(it, false))}
      {fly && flyPos && (
        <div className="wd-menu wd-menu-fly" role="menu" ref={flyRef} aria-label={fly.title}
             style={{ left: flyPos.left, top: flyPos.top, width: MENU_W, maxHeight: flyPos.maxH }}
             onMouseEnter={cancelTimers} onMouseLeave={onLeave}
             onKeyDown={e => onKeyFly(fly, e)}>
          <div className="wd-menu-cap" aria-hidden="true">{fly.title}</div>
          {fly.items.map(it => renderEntry(it, true))}
        </div>
      )}
    </div>,
    document.body);
}
