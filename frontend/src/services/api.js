const API_BASE = '/api';

let authToken = localStorage.getItem('incedo_token') || '';

export function setAuthToken(token) {
  authToken = token;
  if (token) {
    localStorage.setItem('incedo_token', token);
  } else {
    localStorage.removeItem('incedo_token');
  }
}

export function getAuthToken() {
  return authToken;
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (authToken) {
    headers['Authorization'] = `Bearer ${authToken}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const timeoutMs = options.timeoutMs || 60000;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let resp;
  try {
    resp = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timer);
    if (err.name === 'AbortError') {
      throw new Error(`Request to ${path} timed out after ${Math.round(timeoutMs / 1000)}s. Check backend logs.`);
    }
    throw new Error(`Cannot reach backend API (${path}). Ensure FastAPI is running on port 8000.`);
  } finally {
    clearTimeout(timer);
  }

  if (resp.status === 401) {
    setAuthToken('');
    window.dispatchEvent(new Event('incedo-auth-expired'));
  }
  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      detail = err.detail || detail;
    } catch {
      if (resp.status >= 500) {
        detail = `Backend server unreachable (HTTP ${resp.status}). Start FastAPI on port 8000.`;
      }
    }
    throw new Error(detail);
  }
  const contentType = resp.headers.get('content-type') || '';
  if (contentType.includes('application/json')) {
    return resp.json();
  }
  return resp.text();
}

export const api = {
  login: (username, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    }),
  me: () => request('/auth/me'),
  health: () => request('/health'),

  // Documents & Knowledge
  uploadDocuments: (files, { collection, chunkSize, chunkOverlap }) => {
    const formData = new FormData();
    files.forEach((f) => formData.append('files', f));
    formData.append('collection', collection || 'default');
    formData.append('chunk_size', String(chunkSize || 800));
    formData.append('chunk_overlap', String(chunkOverlap || 150));
    return request('/documents/upload', { method: 'POST', body: formData });
  },
  loadSamples: () => request('/documents/load-samples', { method: 'POST' }),
  listDocuments: (params = {}) => {
    const qs = new URLSearchParams();
    if (params.fileType) qs.set('file_type', params.fileType);
    if (params.collection) qs.set('collection', params.collection);
    if (params.dateFrom) qs.set('date_from', params.dateFrom);
    const q = qs.toString();
    return request(`/documents${q ? `?${q}` : ''}`);
  },
  deleteDocument: (id) => request(`/documents/${id}`, { method: 'DELETE' }),
  knowledgeStats: () => request('/knowledge/stats'),
  searchKnowledge: (query, topK = 5, collection = null) =>
    request('/knowledge/search', {
      method: 'POST',
      body: JSON.stringify({ query, top_k: topK, collection }),
    }),

  // Chat
  chat: (payload) =>
    request('/chat', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  chatHistory: (sessionId = 'default-session') =>
    request(`/chat/history?session_id=${encodeURIComponent(sessionId)}`),
  clearChatHistory: (sessionId = 'default-session') =>
    request(`/chat/history?session_id=${encodeURIComponent(sessionId)}`, {
      method: 'DELETE',
    }),

  // Prompts
  listPrompts: () => request('/prompts'),
  createPrompt: (payload) =>
    request('/prompts', { method: 'POST', body: JSON.stringify(payload) }),
  activatePrompt: (versionId) =>
    request(`/prompts/${versionId}/activate`, { method: 'POST' }),
  comparePrompts: (payload) =>
    request('/prompts/compare', { method: 'POST', body: JSON.stringify(payload) }),

  // Evaluation
  getEvaluationDataset: () => request('/evaluation/dataset'),
  runEvaluation: (payload) =>
    request('/evaluation/run', { method: 'POST', body: JSON.stringify(payload) }),
  listEvaluationResults: () => request('/evaluation/results'),
  downloadEvaluation: async (runId, format) => {
    const headers = authToken ? { Authorization: `Bearer ${authToken}` } : {};
    const resp = await fetch(`${API_BASE}/evaluation/results/${runId}/export?format=${format}`, { headers });
    if (!resp.ok) {
      throw new Error(`Export failed (HTTP ${resp.status})`);
    }
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${runId}.${format}`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // Guardrails
  guardrailStats: () => request('/guardrails/stats'),
  guardrailEvents: () => request('/guardrails/events'),
  testGuardrail: (text, checkType = 'input') =>
    request('/guardrails/test', {
      method: 'POST',
      body: JSON.stringify({ text, check_type: checkType }),
    }),

  // Monitoring & Settings
  monitoringMetrics: () => request('/monitoring/metrics'),
  getSettings: () => request('/settings'),
  updateSettings: (payload) =>
    request('/settings', { method: 'PUT', body: JSON.stringify(payload) }),
};
