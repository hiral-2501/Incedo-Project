import React from 'react';
import {
  LayoutDashboard,
  FileUp,
  Database,
  MessageSquare,
  Sliders,
  FlaskConical,
  ShieldCheck,
  Activity,
  Settings,
  LogOut,
  Sparkles,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'ingestion', label: 'Document Ingestion', icon: FileUp },
  { id: 'repository', label: 'Knowledge Repository', icon: Database },
  { id: 'chat', label: 'AI Knowledge Assistant', icon: MessageSquare },
  { id: 'prompts', label: 'Prompt Management', icon: Sliders },
  { id: 'evaluation', label: 'Evaluation Center', icon: FlaskConical },
  { id: 'guardrails', label: 'Guardrails & Security', icon: ShieldCheck },
  { id: 'monitoring', label: 'Observability', icon: Activity },
  { id: 'settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ activePage, onNavigate, user, onLogout, health }) {
  return (
    <aside className="w-64 shrink-0 bg-[#0B101B] border-r border-slate-800/80 flex flex-col h-screen sticky top-0">
      <div className="px-5 py-5 border-b border-slate-800/80 flex items-center gap-3">
        <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-blue-600 to-violet-600 flex items-center justify-center shadow-sm">
          <Sparkles className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="text-sm font-semibold tracking-tight text-white">Incedo GenAI</div>
          <div className="text-[11px] text-slate-400">Knowledge Platform</div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activePage === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onNavigate(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
                active
                  ? 'bg-blue-600/15 text-blue-400 border border-blue-500/25'
                  : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/40 border border-transparent'
              }`}
            >
              <Icon className={`w-4 h-4 ${active ? 'text-blue-400' : 'text-slate-500'}`} />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800/80 space-y-3">
        {health && (
          <div className="px-3 py-2 rounded-lg bg-slate-900/80 border border-slate-800/80 text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-slate-400">System</span>
              <span className="inline-flex items-center gap-1.5 text-emerald-400 font-medium">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                {health.status}
              </span>
            </div>
            <div className="flex items-center justify-between text-slate-500">
              <span>LLM</span>
              <span className="text-slate-300 font-mono text-[11px] truncate max-w-[120px]">
                {health.llm_provider}
              </span>
            </div>
          </div>
        )}

        {user && (
          <div className="flex items-center justify-between px-2">
            <div>
              <div className="text-xs font-medium text-slate-200">{user.username}</div>
              <div className="text-[11px] text-slate-500 uppercase tracking-wider">{user.role}</div>
            </div>
            <button
              onClick={onLogout}
              title="Sign out"
              className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800/60 transition-colors"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}
