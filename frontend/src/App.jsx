import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Sparkles, Lock } from 'lucide-react';
import Sidebar from './components/Sidebar';
import OverviewPage from './pages/OverviewPage';
import IngestionPage from './pages/IngestionPage';
import RepositoryPage from './pages/RepositoryPage';
import ChatPage from './pages/ChatPage';
import PromptsPage from './pages/PromptsPage';
import EvaluationPage from './pages/EvaluationPage';
import GuardrailsPage from './pages/GuardrailsPage';
import MonitoringPage from './pages/MonitoringPage';
import SettingsPage from './pages/SettingsPage';
import { api, getAuthToken, setAuthToken } from './services/api';

function LoginView({ onLogin }) {
  const [username, setUsername] = useState('admin');
  const [password, setPassword] = useState('incedo-admin-2026');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await api.login(username, password);
      setAuthToken(res.access_token);
      onLogin({
        username: res.username,
        role: res.role,
        allowed_collections: res.allowed_collections,
      });
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#090D16] flex items-center justify-center p-4">
      <div className="w-full max-w-md enterprise-card p-8 space-y-6">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-blue-600 to-violet-600 flex items-center justify-center">
            <Sparkles className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-white">Incedo Enterprise GenAI</h1>
            <p className="text-xs text-slate-400">Knowledge Assistant & RAG Platform</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Username</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="enterprise-input w-full"
              required
            />
          </div>
          <div>
            <label className="text-xs text-slate-400 block mb-1.5">Password</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="enterprise-input w-full"
              required
            />
          </div>
          {error && <div className="text-xs text-rose-400">{error}</div>}
          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            <Lock className="w-4 h-4" />
            {loading ? 'Signing in...' : 'Sign In to Workspace'}
          </button>
        </form>

        <div className="p-3 rounded-lg bg-[#090D16] border border-slate-800/80 text-[11px] text-slate-400 space-y-1">
          <div className="font-medium text-slate-300">Demo RBAC Accounts:</div>
          <div>Admin: <span className="font-mono text-slate-200">admin / incedo-admin-2026</span></div>
          <div>Analyst: <span className="font-mono text-slate-200">analyst / incedo-analyst-2026</span></div>
          <div>Viewer: <span className="font-mono text-slate-200">viewer / incedo-viewer-2026</span></div>
        </div>
      </div>
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activePage, setActivePage] = useState('overview');
  const [health, setHealth] = useState(null);

  useEffect(() => {
    const handleExpired = () => setUser(null);
    window.addEventListener('incedo-auth-expired', handleExpired);

    const init = async () => {
      try {
        const h = await api.health();
        setHealth(h);
        if (getAuthToken()) {
          const me = await api.me();
          setUser(me);
        }
      } catch {
        setUser(null);
      } finally {
        setCheckingAuth(false);
      }
    };
    init();

    return () => window.removeEventListener('incedo-auth-expired', handleExpired);
  }, []);

  const handleLogout = () => {
    setAuthToken('');
    setUser(null);
  };

  if (checkingAuth) {
    return (
      <div className="min-h-screen bg-[#090D16] flex items-center justify-center text-sm text-slate-400">
        Initializing Incedo GenAI Platform...
      </div>
    );
  }

  if (!user) {
    return <LoginView onLogin={setUser} />;
  }

  const renderPage = () => {
    switch (activePage) {
      case 'overview':
        return <OverviewPage onNavigate={setActivePage} />;
      case 'ingestion':
        return <IngestionPage />;
      case 'repository':
        return <RepositoryPage />;
      case 'chat':
        return <ChatPage />;
      case 'prompts':
        return <PromptsPage />;
      case 'evaluation':
        return <EvaluationPage />;
      case 'guardrails':
        return <GuardrailsPage />;
      case 'monitoring':
        return <MonitoringPage />;
      case 'settings':
        return <SettingsPage user={user} />;
      default:
        return <OverviewPage onNavigate={setActivePage} />;
    }
  };

  return (
    <div className="flex min-h-screen bg-[#090D16] text-slate-100">
      <Sidebar
        activePage={activePage}
        onNavigate={setActivePage}
        user={user}
        onLogout={handleLogout}
        health={health}
      />
      <main className="flex-1 min-w-0 p-6 lg:p-8 overflow-y-auto">
        <AnimatePresence mode="wait">
          <motion.div
            key={activePage}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.15 }}
          >
            {renderPage()}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
}
