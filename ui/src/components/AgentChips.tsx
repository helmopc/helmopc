// Composer 上方的 agent chips 条（设计稿「当前 Task 调用的 Agent」）：
// 当前 live turn 的子代理头像 chips（状态点 + 点击跳子任务标签页）+
// 「＋ 招募」按钮（往输入框注入派发模板——由主代理决定怎么拆）+
// 「切换到主控」按钮（视角筛选挂上时露出：一键清除筛选回主控，
// 免去滚回顶部 agent-filter-bar 手动点「清除视角」）。
import { memo } from 'react';
import { useStore } from '../stores/sessions';
import { AgentAvatar } from './SubtaskTab';
import { Chat, Plus } from './icons';

/** 「新建子任务/招募」共用模板（tab 栏按钮与 chips 尾部 +） */
export const DISPATCH_TEMPLATE =
  '请派一个子代理完成以下子任务（用 Task 工具，给出 description 与 subagent_type）：\n' +
  '- 用途（general=通用 / explore=只读调研 / plan=架构设计）：\n' +
  '- 子任务描述（自包含：目标/边界/交付物路径）：\n';

function AgentChipsBase() {
  const agents = useStore(s => s.agents);
  const liveTurnId = useStore(s => s.live?.turnId ?? null);
  const agentFilter = useStore(s => s.agentFilter);
  const setAgentFilter = useStore(s => s.setAgentFilter);
  const setMainTab = useStore(s => s.setMainTab);
  const setRightTab = useStore(s => s.setRightTab);
  const requestCompose = useStore(s => s.requestCompose);
  // chips 显示当前（或最近）turn 的 agent；跨轮的参与者收进「往轮参与者」入口
  // （2026-12-16 用户反馈「当前 Task 调用的 Agent 似乎也不全」——根因：只渲染焦点轮）
  const focusTurn = liveTurnId
    ?? (agents.length ? agents[agents.length - 1].turnId : null);
  const shown = agents.filter(a => a.turnId === focusTurn);
  const earlierNames = [...new Set(agents.filter(a => a.turnId !== focusTurn).map(a => a.name))];
  // 当前 turn 无 agent 且未挂视角才整条隐藏；挂了视角（哪怕该 agent 在更早
  // turn、chips 列表为空）也保留本条——「切换到主控」是视角的常驻退路
  if (!shown.length && !agentFilter && !earlierNames.length) return null;
  return (
    <div className="agent-chips">
      {shown.length > 0 && (
        <span className="agent-chips-label">当前 Task 调用的 Agent：</span>
      )}
      {shown.map(a => (
        <button key={a.key} className={`chip-agent ${a.status}`}
                title={`${a.name}${a.role ? ` · 负责：${a.role}` : ''}（点击看该 agent 视角）`}
                onClick={() => setAgentFilter(a.name)}>
          <AgentAvatar name={a.name} size={20} />
          <span className="chip-name">{a.name}</span>
          <span className={`chip-dot ${a.status}`} />
        </button>
      ))}
      {earlierNames.length > 0 && (
        <button className="chip-agent earlier" title={`往轮参与者：${earlierNames.join('、')}（点击打开团队协作总览）`}
                onClick={() => setRightTab('team')}>
          <span className="chip-name">往轮参与者 {earlierNames.length}</span>
        </button>
      )}
      {(shown.length > 0 || earlierNames.length > 0) && (
        <button className="chip-all" title="打开团队协作总览（参与者 / 时间线 / 任务单 / 接力）"
                onClick={() => setRightTab('team')}>协作总览</button>
      )}
      {shown.length > 0 && (
        <button className="chip-add" title="招募新子代理（往输入框注入派发模板）"
                onClick={() => requestCompose(DISPATCH_TEMPLATE)}>
          <Plus size={11} />
        </button>
      )}
      {agentFilter && (
        <button className="chip-master"
                title={`清除「${agentFilter}」视角筛选，回到主控视图`}
                onClick={() => { setAgentFilter(null); setMainTab('chat'); }}>
          <Chat size={11} /> 切换到主控
        </button>
      )}
    </div>
  );
}

export const AgentChips = memo(AgentChipsBase);
