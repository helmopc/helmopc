// 初始化引导（2026-12-23，用户：「新环境 LLM endpoint 填写非常不友好，在后台页配置了半天也没成功」）：
// 首次打开且端点未配置时弹出的全屏向导——内置常用端点预设（与 CLI `loadn setup` 同一张表）
// → 粘 API Key → 一键测试（列模型零 token / 可选发一句）→ 保存即生效（模型库默认行 + config.json）。
// 可选第二步：把 Claude Code 引擎也指到 Z.AI Coding Plan。
// 挂载/触发：App 常驻；/api/setup/status 的 helmopc.configured=false 且未「稍后再说」时自动开；
// 「稍后再说」记 localStorage；模型库页「初始化引导」与发消息 400「未配端点」按钮经
// window 事件 helmopc-open-setup 唤起。非 admin 只读（写操作服务端 403，这里直接不给按钮）。
import { useEffect, useState } from 'react';
import { api } from '../api/client';
import { toast } from '../stores/toasts';
import { Check, ExternalLink, Key, Zap, Sparkles } from './icons';

interface Preset {
  id: string; name: string; provider: string; base_url: string; model: string;
  desc: string; key_url: string; custom?: boolean;
}
interface Status {
  helmopc: { configured: boolean; missing_hint: string | null; provider: string; base_url: string;
    model: string; key_masked: string };
  claude: { configured: boolean; base_url: string; model: string; key_masked: string; engine_ok: boolean };
  default_engine: string; is_admin: boolean; models_count: number;
}
interface TestResult {
  ok: boolean; latency_ms?: number; models?: { id: string; name: string }[];
  error?: string; chat?: { ok: boolean; reply?: string; error?: string; model?: string; latency_ms?: number };
}

const SKIP_KEY = 'helmopc_setup_skipped';
const OPEN_EVENT = 'helmopc-open-setup';

export function openSetupWizard() {
  window.dispatchEvent(new Event(OPEN_EVENT));
}

export default function SetupWizard({ onNew, onApplied }: { onNew: () => void; onApplied?: () => void }) {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<'pick' | 'key' | 'done'>('pick');
  const [presets, setPresets] = useState<Preset[]>([]);
  const [presetId, setPresetId] = useState('glm');
  const [apiKey, setApiKey] = useState('');
  const [baseUrl, setBaseUrl] = useState('');
  const [model, setModel] = useState('');
  const [adv, setAdv] = useState(false);
  const [busy, setBusy] = useState<'' | 'test' | 'chat' | 'apply'>('');
  const [test, setTest] = useState<TestResult | null>(null);
  const [err, setErr] = useState('');
  const [status, setStatus] = useState<Status | null>(null);
  const [ccKey, setCcKey] = useState('');
  const [ccMsg, setCcMsg] = useState('');
  const preset = presets.find(p => p.id === presetId);

  useEffect(() => {
    void (async () => {
      try {
        const p = await api<{ presets: Preset[] }>('/api/setup/presets');
        setPresets(p.presets);
      } catch { /* 列表拿不到时仍可走「自定义」 */ }
    })();
    // force=false（挂载时）：只在「未配置且未稍后再说」时自动开；force=true（事件唤起）：
    // 无视「稍后再说」——已配置给完成页（可改 Claude Code），未配置回第一步
    const show = async (force: boolean) => {
      try {
        const st = await api<Status>('/api/setup/status');
        setStatus(st);
        if (force) {
          setStep(st.helmopc.configured ? 'done' : 'pick'); setErr(''); setTest(null); setOpen(true);
        } else if (!st.helmopc.configured && !localStorage.getItem(SKIP_KEY)) {
          setStep('pick'); setErr(''); setOpen(true);
        }
      } catch (e) { toast(`读取端点状态失败：${String(e)}`, false); }
    };
    void show(false);
    const onOpen = () => { void show(true); };
    window.addEventListener(OPEN_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_EVENT, onOpen);
  }, []);

  function pick(p: Preset) {
    setPresetId(p.id);
    setBaseUrl(p.base_url);
    setModel(p.model);
    setTest(null); setErr('');
    setStep('key');
  }

  async function runTest(chat: boolean) {
    if (!baseUrl.trim()) { setErr('先填端点地址（base_url）'); return; }
    setBusy(chat ? 'chat' : 'test'); setErr('');
    try {
      const d = await api<TestResult>('/api/setup/test', {
        method: 'POST',
        body: JSON.stringify({ provider: preset?.provider ?? 'openai_compat', base_url: baseUrl.trim(),
          api_key: apiKey.trim(), model, chat }),
      });
      setTest(d);
      if (d.ok && d.models?.length && !d.models.some(m => m.id === model)) {
        setModel(d.models[0].id);   // 预设模型不在列表 → 默认选第一个可用的
      }
    } catch (e) { setErr(String(e)); }
    setBusy('');
  }

  async function apply() {
    setBusy('apply'); setErr('');
    try {
      await api('/api/setup/apply', {
        method: 'POST',
        body: JSON.stringify({ preset_id: preset?.custom ? undefined : presetId,
          provider: preset?.provider ?? 'openai_compat', base_url: baseUrl.trim(),
          api_key: apiKey.trim(), model }),
      });
      const st = await api<Status>('/api/setup/status');
      setStatus(st);
      localStorage.removeItem(SKIP_KEY);
      onApplied?.();
      toast(`已启用 ${model}——新任务将直接使用这个模型`, true);
      setStep('done');
    } catch (e) { setErr(String(e)); }
    setBusy('');
  }

  async function applyClaude() {
    setBusy('apply'); setCcMsg('');
    try {
      const d = await api<{ status: Status }>('/api/setup/apply-claude', {
        method: 'POST',
        body: JSON.stringify({ base_url: 'https://api.z.ai/api/anthropic',
          api_key: ccKey.trim(), model: 'glm-4.6' }),
      });
      setStatus(d.status);
      setCcMsg('✓ Claude Code 引擎已指向 Z.AI Coding Plan（原 settings.json 已备份）');
      onApplied?.();
    } catch (e) { setCcMsg(`失败：${String(e)}`); }
    setBusy('');
  }

  function skip() {
    if (!status?.helmopc.configured) localStorage.setItem(SKIP_KEY, '1');
    setOpen(false);
  }

  if (!open) return null;
  const canWrite = status?.is_admin !== false;
  const configured = !!status?.helmopc.configured;

  return (
    <div className="modal-mask sw-mask" role="dialog" aria-modal="true" aria-label="模型端点初始化引导">
      <div className="modal sw-card">
        <div className="sw-head">
          <span className="sw-ico"><Sparkles size={18} /></span>
          <div>
            <div className="kicker">初始化引导 · SETUP</div>
            <h3>{step === 'pick' ? '选一个模型端点' : step === 'key' ? '填密钥并测试' : '模型端点已就绪'}</h3>
          </div>
          <button className="btn ghost sm" onClick={skip}>{configured ? '关闭' : '稍后再说'}</button>
        </div>
        <ol className="sw-steps" aria-label="步骤">
          {['选端点', '填密钥·测试', '完成'].map((t, i) => (
            <li key={t} className={i === (step === 'pick' ? 0 : step === 'key' ? 1 : 2) ? 'on' : ''}>{i + 1}. {t}</li>))}
        </ol>

        {step === 'pick' && (
          <>
            <p className="sw-lead">端点是你任务实际调用的 LLM 服务。选一家，我们预填好地址和模型名，你只需要粘一个 API Key。</p>
            {!canWrite && <p className="sw-note">当前账号不是管理员——只能查看状态，请联系管理员在此配置。</p>}
            <div className="profile-grid sw-grid">
              {presets.map(p => (
                <button key={p.id} className="profile-card sw-preset" onClick={() => pick(p)}
                  disabled={!canWrite}>
                  <b>{p.name}</b>
                  <span>{p.desc}</span>
                  <span className="sw-badge">{p.provider === 'anthropic' ? 'Anthropic 形态' : 'OpenAI 兼容'}{p.custom ? ' · 手填' : ''}</span>
                </button>
              ))}
            </div>
            {configured && status && (
              <p className="sw-current">当前：{status.helmopc.provider} · {status.helmopc.model || '（默认模型）'} · {status.helmopc.base_url} · 密钥 {status.helmopc.key_masked || '（无）'}</p>)}
          </>
        )}

        {step === 'key' && preset && (
          <>
            <div className="sw-preset-line"><b>{preset.name}</b>
              {preset.key_url && <a href={preset.key_url} target="_blank" rel="noreferrer">获取密钥 <ExternalLink size={12} /></a>}
            </div>
            <label>API Key{preset.id === 'ollama' && <span className="muted">（本地 Ollama 可留空）</span>}</label>
            <div className="sw-key-row">
              <Key size={15} />
              <input type="password" value={apiKey} autoComplete="new-password" spellCheck={false}
                placeholder="粘贴在这里（只写不读，落盘 0600）" onChange={e => { setApiKey(e.target.value); setTest(null); }} />
            </div>
            <details className="sw-adv" open={adv || preset.custom} onToggle={e => setAdv((e.target as HTMLDetailsElement).open)}>
              <summary>高级：端点地址与模型</summary>
              <label>base_url</label>
              <input value={baseUrl} spellCheck={false} autoComplete="off"
                placeholder="https://… （OpenAI 兼容通常带 /v1；智谱是 /api/paas/v4）" onChange={e => { setBaseUrl(e.target.value); setTest(null); }} />
              <label>模型</label>
              <input value={model} spellCheck={false} autoComplete="off" list="sw-model-list"
                placeholder="先「测试连接」从列表选，或手填模型 ID" onChange={e => setModel(e.target.value)} />
              <datalist id="sw-model-list">
                {(test?.models ?? []).map(m => <option key={m.id} value={m.id}>{m.name && m.name !== m.id ? `${m.name}（${m.id}）` : m.id}</option>)}
              </datalist>
            </details>

            <div className="sw-actions">
              <button className="btn ghost" onClick={() => setStep('pick')}>← 换一家</button>
              <span className="sw-spacer" />
              <button className="btn" disabled={busy !== ''} onClick={() => void runTest(false)}>
                <Zap size={14} /> {busy === 'test' ? '测试中…' : '测试连接（列模型，零 token）'}</button>
              <button className="btn" disabled={busy !== '' || !test?.ok || !model} title="真发一句话验证模型名与计费链路（耗极少 token）"
                onClick={() => void runTest(true)}>{busy === 'chat' ? '发送中…' : '发一句测试'}</button>
              <button className="btn primary" disabled={busy !== '' || !baseUrl.trim() || !model || !apiKey.trim() && preset.id !== 'ollama'}
                onClick={() => void apply()}>{busy === 'apply' ? '保存中…' : '保存并启用'}</button>
            </div>

            {test && (
              <div className={`sw-test ${test.ok ? 'ok' : 'err'}`} role="status">
                {test.ok ? (
                  <>
                    <div><Check size={14} /> 连接成功 · {test.latency_ms} ms · {test.models?.length ?? 0} 个可用模型</div>
                    {test.models && test.models.length > 0 && (
                      <>
                        <label>选择模型</label>
                        <select value={model} onChange={e => setModel(e.target.value)}>
                          {test.models.map(m => <option key={m.id} value={m.id}>{m.name && m.name !== m.id ? `${m.name}（${m.id}）` : m.id}</option>)}
                        </select>
                      </>)}
                    {test.chat && <div className="sw-chat">{test.chat.ok ? `模型回复「${test.chat.reply}」· ${test.chat.latency_ms} ms` : `发一句失败：${test.chat.error}`}</div>}
                  </>
                ) : <div>连接失败：{test.error}</div>}
              </div>
            )}
            {err && <div className="sw-test err" role="alert">{err}</div>}
            <p className="sw-hint">密钥只写不读：落盘到 <code>$HELMOPC_HOME/config.json</code>（0600），页面与服务端日志不回显明文。</p>
          </>
        )}

        {step === 'done' && status && (
          <>
            <div className="sw-done">
              <div className="sw-done-row"><Check size={14} /> 内置引擎（helmopc）已配置</div>
              <div className="sw-done-kv"><span>服务</span><b>{status.helmopc.provider}</b>
                <span>地址</span><b>{status.helmopc.base_url}</b>
                <span>模型</span><b>{status.helmopc.model || '（引擎默认）'}</b>
                <span>密钥</span><b>{status.helmopc.key_masked}</b></div>
              <p className="muted">新任务会自动使用这个端点。换端点：管理页 → 设置 → 模型库，或再打开本引导。</p>
            </div>
            <div className="sw-cc">
              <div className="sw-cc-head"><b>可选：Claude Code 引擎也指到 Z.AI Coding Plan？</b>
                <span className="muted">{status.claude.configured ? `（当前 ${status.claude.base_url} · ${status.claude.model}）` : '（当前未配置 / 用 Claude 官方登录态）'}</span></div>
              {status.claude.configured && !ccMsg
                ? <p className="sw-hint">已配置——如需改密钥，粘贴新密钥后点「应用」。</p>
                : <p className="sw-hint">只影响 claude 内核（写 <code>~/.claude/settings.json</code> env，原文件自动备份）；内置引擎不受影响。</p>}
              {canWrite && (
                <div className="sw-key-row">
                  <Key size={15} />
                  <input type="password" value={ccKey} autoComplete="new-password" spellCheck={false}
                    placeholder="Z.AI API Key" onChange={e => setCcKey(e.target.value)} />
                  <button className="btn sm" disabled={busy !== '' || !ccKey.trim()} onClick={() => void applyClaude()}>应用</button>
                </div>)}
              {ccMsg && <div className={`sw-test ${ccMsg.startsWith('✓') ? 'ok' : 'err'}`}>{ccMsg}</div>}
            </div>
            <div className="sw-actions">
              <span className="sw-hint">没有 Claude Code 也没关系——直接开始。</span>
              <span className="sw-spacer" />
              <button className="btn ghost" onClick={() => setOpen(false)}>完成</button>
              <button className="btn primary" onClick={() => { setOpen(false); onNew(); }}>新建第一个任务</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
