/**
 * 工作区路径自动链接（v0.9.25，用户 12-25「对话里出现的工作区文件，加个超链接点击直接打开，不必再去工作区翻」）。
 *
 * 只认**工作区内**的相对路径：约定目录 artifacts/ work/ notes/ logs/ inputs/ 下的文件，以及根目录的
 * PROGRESS.md / state.json / CLAUDE.md / AGENTS.md / README.md。不做存在性探测（点开由预览 tab 报「不存在」，
 * 比把不存在的路径画成链接更糟的是把存在的路径画成纯文本）。
 *
 * 不碰：围栏代码块、行内代码（行内代码由 mdCode 单独做成可点）、已是 markdown 链接目标的路径。
 */
import { normalizeWsPath } from './fileOpener';

const DIRS = '(?:artifacts|work|notes|logs|inputs|site-v9)';
const ROOT_FILES = '(?:PROGRESS\\.md|state\\.json|CLAUDE\\.md|AGENTS\\.md|README\\.md)';
const TOKEN = new RegExp(
  `(${DIRS}/[^\\s\`"'()（）\\[\\]【】「」『』《》<>|，。；：,;:…]+|${ROOT_FILES})(?=$|[\\s）)」』】》"'\`，。；：,;:…])`,
  'g',
);
/** 代码段（围栏或行内）——整段跳过 */
const CODE = /(```[\s\S]*?```|`[^`\n]*`)/g;

/** 是不是工作区内的相对路径（href 用；去 #锚、规范化、拒 ..） */
export function isWorkspaceRef(href: string | undefined): string | null {
  if (!href || /^(https?:|mailto:|#|data:|javascript:)/i.test(href)) return null;
  const raw = href.split('#')[0];
  const p = normalizeWsPath(raw);
  if (!p) return null;
  const re = new RegExp(`^(?:${DIRS}/|${ROOT_FILES}$)`);
  return re.test(p) ? p : null;
}

/** 把裸路径包成 [path](path)；代码段与既有链接目标不动 */
export function linkifyWorkspacePaths(md: string): string {
  if (!md || !/(artifacts|work|notes|logs|inputs|site-v9|PROGRESS\.md|state\.json|CLAUDE\.md|AGENTS\.md)\b/.test(md)) return md;
  const parts = md.split(CODE);
  // split 带捕获组：奇数下标是代码段，原样保留
  for (let i = 0; i < parts.length; i += 2) {
    parts[i] = parts[i].replace(TOKEN, (m, path: string, off: number, whole: string) => {
      const prev = off > 0 ? whole[off - 1] : '';
      if (prev === '(' || prev === '[') return m;                 // 已是链接目标 [x](path) / [path](…)
      const rest = whole.slice(off + m.length);
      if (/^\s*\]\(/.test(rest)) return m;                        // 链接文本就是路径本身
      const p = normalizeWsPath(path);
      if (!p) return m;
      return `[${m}](${m.split('#')[0]})`;
    });
  }
  return parts.join('');
}
