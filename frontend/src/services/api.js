// A small client for the JARVIS backend. Plain JavaScript (no React) so it is easy to test.

export class ApiError extends Error {
  constructor(status, code, message, details = null) {
    super(message);
    this.name = "ApiError";
    this.status = status; // HTTP status, or 0 when the server could not be reached
    this.code = code; // machine-readable, e.g. "authentication_required"
    this.details = details;
  }
}

function buildQuery(query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null) params.set(key, String(value));
  }
  const text = params.toString();
  return text ? `?${text}` : "";
}

export function createApi({
  fetchImpl = (...args) => fetch(...args),
  getToken = () => null,
  onUnauthorized = () => {},
} = {}) {
  async function request(path, { method = "GET", body, query, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    const token = auth ? getToken() : null;
    if (token) headers.Authorization = `Bearer ${token}`;
    let payload;
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }

    let response;
    try {
      response = await fetchImpl(`${path}${buildQuery(query)}`, { method, headers, body: payload });
    } catch {
      throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?");
    }

    if (response.status === 204) return null;
    let data = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    if (response.ok) return data;

    const problem = data?.error;
    const error = new ApiError(
      response.status,
      problem?.code ?? `http_${response.status}`,
      problem?.message ?? `The request failed (${response.status}).`,
      problem?.details ?? null,
    );
    // A 401 on a call that sent a token means that login is no longer valid.
    if (response.status === 401 && token) onUnauthorized(error);
    throw error;
  }

  async function voiceRequest(path, { body, audioFile, responseAudio = false } = {}) {
    const headers = { Accept: responseAudio ? "audio/wav" : "application/json" };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let payload = body;
    if (audioFile) {
      payload = new FormData();
      payload.append("audio", audioFile, "recording.webm");
    } else if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      payload = JSON.stringify(body);
    }
    let response;
    try {
      response = await fetchImpl(path, { method: "POST", headers, body: payload });
    } catch {
      throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?");
    }
    if (!response.ok) {
      let data = null;
      try { data = await response.json(); } catch { data = null; }
      const problem = data?.error;
      const error = new ApiError(response.status, problem?.code ?? `http_${response.status}`, problem?.message ?? `The request failed (${response.status}).`, problem?.details ?? null);
      if (response.status === 401 && token) onUnauthorized(error);
      throw error;
    }
    return responseAudio ? response.blob() : response.json();
  }

  async function uploadDocument(file) {
    const headers = { Accept: "application/json" };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const form = new FormData();
    form.append("document", file, file.name);
    let response;
    try {
      response = await fetchImpl("/api/documents", { method: "POST", headers, body: form });
    } catch {
      throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?");
    }
    const data = await response.json().catch(() => null);
    if (response.ok) return data;
    const error = new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "The upload failed.");
    if (response.status === 401 && token) onUnauthorized(error);
    throw error;
  }

  async function exportData({ format = "markdown", scopes = ["conversations", "research", "memories"], startDate, endDate } = {}) {
    const headers = { Accept: format === "pdf" ? "application/pdf" : "text/markdown" };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let response;
    try {
      response = await fetchImpl(`/api/exports${buildQuery({ format, scopes: scopes.join(","), start_date: startDate, end_date: endDate })}`, { headers });
    } catch {
      throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?");
    }
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "The export failed.");
    }
    return response.blob();
  }

  async function exportFullData(password) {
    const headers = { Accept: "application/zip", "Content-Type": "application/json" };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let response;
    try { response = await fetchImpl("/api/data/bundle", { method: "POST", headers, body: JSON.stringify({ password }) }); }
    catch { throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?"); }
    if (response.ok) return response.blob();
    const data = await response.json().catch(() => null);
    const error = new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "The export failed.");
    if (response.status === 401 && token) onUnauthorized(error);
    throw error;
  }

  async function restoreFullData(password, bundle) {
    const headers = {};
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const form = new FormData();
    form.append("password", password);
    form.append("bundle", bundle, bundle.name);
    let response;
    try { response = await fetchImpl("/api/data/restore", { method: "POST", headers, body: form }); }
    catch { throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?"); }
    const data = await response.json().catch(() => null);
    if (response.ok) return data;
    const error = new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "The restore failed.");
    if (response.status === 401 && token) onUnauthorized(error);
    throw error;
  }

  async function importNotes(files) {
    const headers = {};
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const form = new FormData();
    for (const file of files) {
      form.append("files", file, file.name);
      form.append("relative_paths", file.webkitRelativePath || file.name);
    }
    let response;
    try { response = await fetchImpl("/api/import/notes", { method: "POST", headers, body: form }); }
    catch { throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?"); }
    const data = await response.json().catch(() => null);
    if (response.ok) return data;
    throw new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "The note import failed.");
  }

  async function askImage(image, question) {
    const headers = { Accept: "application/json" };
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    const form = new FormData();
    form.append("image", image, image.name);
    form.append("question", question);
    let response;
    try { response = await fetchImpl("/api/vision/ask", { method: "POST", headers, body: form }); }
    catch { throw new ApiError(0, "network_error", "Cannot reach the JARVIS server. Is it running?"); }
    const data = await response.json().catch(() => null);
    if (response.ok) return data;
    throw new ApiError(response.status, data?.error?.code ?? `http_${response.status}`, data?.error?.message ?? "Image analysis failed.");
  }

  const id = encodeURIComponent;
  return {
    request,
    // accounts
    authStatus: () => request("/api/auth/status", { auth: false }),
    register: (username, password) =>
      request("/api/auth/register", { method: "POST", body: { username, password }, auth: false }),
    login: (username, password) =>
      request("/api/auth/login", { method: "POST", body: { username, password }, auth: false }),
    me: () => request("/api/auth/me"),
    logout: () => request("/api/auth/logout", { method: "POST" }),
    wsTicket: () => request("/api/auth/ws-ticket", { method: "POST" }),
    // conversations
    listConversations: ({ limit = 50, offset = 0 } = {}) =>
      request("/api/conversations", { query: { limit, offset } }),
    createConversation: (title) =>
      request("/api/conversations", { method: "POST", body: title ? { title } : {} }),
    renameConversation: (conversationId, title) =>
      request(`/api/conversations/${id(conversationId)}`, { method: "PATCH", body: { title } }),
    deleteConversation: (conversationId) =>
      request(`/api/conversations/${id(conversationId)}`, { method: "DELETE" }),
    listMessages: (conversationId, { limit = 100, beforeId } = {}) =>
      request(`/api/conversations/${id(conversationId)}/messages`, {
        query: { limit, before_id: beforeId },
      }),
    searchMessages: (q, limit = 20) => request("/api/search/messages", { query: { q, limit } }),
    searchAll: ({ q, startDate, endDate, limit = 30 }) => request("/api/search", { query: { q, start_date: startDate, end_date: endDate, limit } }),
    exportData,
    exportFullData,
    restoreFullData,
    deleteAccountData: (body) => request("/api/data", { method: "DELETE", body }),
    listPlugins: () => request("/api/plugins"),
    reviewPlugin: (name, body) => request(`/api/plugins/${id(name)}/review`, { method: "PUT", body }),
    pluginTools: (name) => request(`/api/plugins/${id(name)}/tools`),
    executePlugin: (name, tool, body) => request(`/api/plugins/${id(name)}/tools/${id(tool)}/execute`, { method: "POST", body }),
    importNotes,
    listDecisions: () => request("/api/decisions"),
    createDecision: (body) => request("/api/decisions", { method: "POST", body }),
    deleteDecision: (decisionId) => request(`/api/decisions/${id(decisionId)}`, { method: "DELETE" }),
    graphData: ({ mode = "overview", sourceId, targetId } = {}) => request("/api/graph", { query: { mode, source_id: sourceId, target_id: targetId } }),
    indexGraph: (documentId = null) => request("/api/graph/index", { method: "POST", body: { document_id: documentId } }),
    updateGraphEntity: (entityId, body) => request(`/api/graph/entities/${id(entityId)}`, { method: "PATCH", body }),
    mergeGraphEntities: (keepId, mergeId) => request("/api/graph/entities/merge", { method: "POST", body: { keep_id: keepId, merge_id: mergeId } }),
    deleteGraphEntity: (entityId) => request(`/api/graph/entities/${id(entityId)}`, { method: "DELETE" }),
    listWatchFolders: () => request("/api/watch-folders"),
    addWatchFolder: (path) => request("/api/watch-folders", { method: "POST", body: { path } }),
    deleteWatchFolder: (watchId) => request(`/api/watch-folders/${id(watchId)}`, { method: "DELETE" }),
    retryWatchFolder: (watchId) => request(`/api/watch-folders/${id(watchId)}/retry`, { method: "POST" }),
    // models
    listModels: () => request("/api/models"),
    setCurrentModel: (model) => request("/api/models/current", { method: "PUT", body: { model } }),
    listPersonas: () => request("/api/personas"),
    createPersona: (body) => request("/api/personas", { method: "POST", body }),
    setActivePersona: (personaId) => request("/api/personas/active", { method: "PUT", body: { persona_id: personaId } }),
    rateMessage: (messageId, body) => request(`/api/messages/${id(messageId)}/feedback`, { method: "PUT", body }),
    feedbackAnalytics: () => request("/api/feedback/analytics"),
    exportFeedback: () => request("/api/feedback/export"),
    messageTrace: (messageId) => request(`/api/messages/${id(messageId)}/trace`),
    systemOverview: () => request("/api/system/overview"),
    capabilities: () => request("/api/system/capabilities"),
    askImage,
    listSuggestions: () => request("/api/suggestions"),
    getSuggestionSettings: () => request("/api/suggestions/settings"),
    setSuggestionSettings: (body) => request("/api/suggestions/settings", { method: "PUT", body }),
    updateSuggestion: (suggestionId, status) => request(`/api/suggestions/${id(suggestionId)}?status=${encodeURIComponent(status)}`, { method: "PATCH" }),
    systemLogs: ({ limit = 100, level = "ALL" } = {}) =>
      request("/api/system/logs", { query: { limit, level } }),
    resourceStatus: () => request("/api/system/resources"),
    voiceStatus: () => request("/api/voice/status"),
    transcribeAudio: (audio) => voiceRequest("/api/voice/transcribe", { audioFile: audio }),
    synthesizeSpeech: (text, { voiceId = null, speed = 1 } = {}) => voiceRequest("/api/voice/synthesize", {
      body: { text, voice_id: voiceId, speed }, responseAudio: true,
    }),
    executeTool: (tool, arguments_, approvalId = null) =>
      request("/api/agents/tools/execute", {
        method: "POST",
        body: { tool, arguments: arguments_, approval_id: approvalId },
      }),
    decideApproval: (approvalId, decision) =>
      request(`/api/approvals/${id(approvalId)}/decision`, {
        method: "POST",
        body: { decision },
      }),
    listDocuments: () => request("/api/documents"),
    uploadDocument,
    deleteDocument: (documentId) => request(`/api/documents/${id(documentId)}`, { method: "DELETE" }),
    listMemories: () => request("/api/memory"),
    createMemory: (content) => request("/api/memory", { method: "POST", body: { content } }),
    updateMemory: (memoryId, content) => request(`/api/memory/${id(memoryId)}`, { method: "PATCH", body: { content } }),
    deleteMemory: (memoryId) => request(`/api/memory/${id(memoryId)}`, { method: "DELETE" }),
    clearMemories: () => request("/api/memory", { method: "DELETE" }),
    setMemoryEnabled: (enabled) => request(`/api/memory/enabled?enabled=${enabled}`, { method: "PUT" }),
    getMemoryEnabled: () => request("/api/memory/enabled"),
    research: (query) => request("/api/research", { method: "POST", body: { query } }),
    latestNews: () => request("/api/research/news"),
    listTasks: () => request("/api/tasks"),
    todayTasks: () => request("/api/tasks/today"),
    createTask: (body) => request("/api/tasks", { method: "POST", body }),
    updateTask: (taskId, completed) => request(`/api/tasks/${id(taskId)}`, { method: "PATCH", body: { completed } }),
    previewOrganize: (root) => request("/api/automation/organize/preview", { method: "POST", body: { root } }),
  };
}
