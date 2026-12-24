/**
 * 工作区文件打开器（v0.9.25）：markdown 面里的「工作区路径」链接 → 主区文件预览 tab。
 *
 * 接线：SessionView 挂载时 setFileOpener(openFile)（它持有 tabs/active 状态）；
 * mdComponents.a / mdCode（行内代码是路径时）统一经 openWorkspaceFile(path) 走过去。
 * 没注册（别的页面）时静默不跳转——绝不放行默认导航（相对路径会把 SPA 带到 404 路由）。
 */
let opener: ((path: string) => void) | null = null;

export function setFileOpener(fn: ((path: string) => void) | null): void {
  opener = fn;
}

export function openWorkspaceFile(path: string): boolean {
  if (!opener) return false;
  opener(path);
  return true;
}

/** 路径规范化：去 ./ 前缀、拒绝 .. 与绝对路径（只开工作区内）。 */
export function normalizeWsPath(p: string): string | null {
  let s = '';
  try { s = decodeURIComponent(p); } catch { s = p; }
  s = s.trim().replace(/^\.\//, '');
  if (!s || s.startsWith('/') || s.startsWith('\\') || s.split('/').includes('..')) return null;
  return s;
}
