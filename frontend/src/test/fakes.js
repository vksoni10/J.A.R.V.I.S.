import { vi } from "vitest";
import { createSessionStore } from "../services/session.js";

export function memoryStorage() {
  const data = new Map();
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => void data.set(key, String(value)),
    removeItem: (key) => void data.delete(key),
  };
}

export const ADA = { id: 1, username: "ada", role: "admin", is_active: true };

export function loggedInSession() {
  return { token: "jv_test", expires_at: new Date(Date.now() + 3600_000).toISOString(), user: ADA };
}

export function createFakeApi(overrides = {}) {
  return {
    authStatus: vi.fn(async () => ({ has_users: true, registration_open: false })),
    login: vi.fn(async () => ({ token: "jv_new", expires_at: loggedInSession().expires_at, user: ADA })),
    register: vi.fn(async () => ({ token: "jv_new", expires_at: loggedInSession().expires_at, user: ADA })),
    me: vi.fn(async () => ADA),
    logout: vi.fn(async () => null),
    wsTicket: vi.fn(async () => ({ ticket: "ticket", expires_in_seconds: 30 })),
    listConversations: vi.fn(async () => []),
    listMessages: vi.fn(async () => []),
    searchAll: vi.fn(async () => ({ results: [] })),
    latestNews: vi.fn(async () => []),
    exportData: vi.fn(async () => new Blob(["# export"])),
    exportFullData: vi.fn(async () => new Blob()),
    restoreFullData: vi.fn(async () => ({ restored: true, documents: 0, memories: 0, records: 0 })),
    deleteAccountData: vi.fn(async () => ({ verified: true })),
    listPlugins: vi.fn(async () => ({ enabled_by_config: false, plugins: [] })),
    reviewPlugin: vi.fn(async (name, body) => ({ name, ...body })),
    pluginTools: vi.fn(async () => []),
    executePlugin: vi.fn(async () => ({ status: "approval_required", approval_id: 1 })),
    decideApproval: vi.fn(async (approvalId, decision) => ({ id: approvalId, status: decision })),
    importNotes: vi.fn(async () => ({ imported: [], errors: [] })),
    listDecisions: vi.fn(async () => ({ decisions: [] })),
    createDecision: vi.fn(async (body) => ({ id: 1, ...body })),
    deleteDecision: vi.fn(async () => null),
    graphData: vi.fn(async () => ({ entities: [], relations: [], analysis: { nodes: 0, edges: 0, low_confidence: 0 } })),
    indexGraph: vi.fn(async () => ({ indexed: [], errors: [] })),
    updateGraphEntity: vi.fn(async (_id, body) => body),
    mergeGraphEntities: vi.fn(async (keepId) => ({ id: keepId })),
    deleteGraphEntity: vi.fn(async () => null),
    listWatchFolders: vi.fn(async () => ({ enabled: false, approved_roots: [], folders: [] })),
    addWatchFolder: vi.fn(async (path) => ({ id: 1, path, enabled: true })),
    deleteWatchFolder: vi.fn(async () => null),
    retryWatchFolder: vi.fn(async () => ({ queued: 0 })),
    resourceStatus: vi.fn(async () => ({
      total_bytes: 16_000_000_000,
      available_bytes: 8_000_000_000,
      used_percent: 50,
      warning: false,
      warning_threshold_percent: 80,
    })),
    voiceStatus: vi.fn(async () => ({
      enabled: true,
      speech_to_text: true,
      text_to_speech: false,
      local_only: true,
    })),
    transcribeAudio: vi.fn(async () => ({ text: "" })),
    synthesizeSpeech: vi.fn(async () => new Blob()),
    systemOverview: vi.fn(async () => ({
      health: { database: "online", model_service: "online", model: "qwen2.5:3b", model_installed: true },
      uptime_seconds: 120,
      metrics: { cpu_percent: 24, memory_percent: 50, memory_used_bytes: 8_000_000_000, memory_total_bytes: 16_000_000_000, disk_percent: 40, disk_used_bytes: 40_000_000_000, disk_total_bytes: 100_000_000_000 },
      model_stats: {},
      traces: [],
    })),
    capabilities: vi.fn(async () => ({ internet: false, vision_enabled: false })),
    askImage: vi.fn(async () => ({ answer: "Image answer", mode: "vision" })),
    listSuggestions: vi.fn(async () => []),
    getSuggestionSettings: vi.fn(async () => ({ enabled: true, kinds: ["task_due", "daily_summary"] })),
    setSuggestionSettings: vi.fn(async (body) => body),
    updateSuggestion: vi.fn(async () => null),
    systemLogs: vi.fn(async () => ({ enabled: true, entries: [] })),
    listPersonas: vi.fn(async () => ({ personas: [{ id: 1, name: "JARVIS", instructions: "", model_name: "qwen2.5:3b", voice_id: null, voice_speed: 1 }], active_id: 1 })),
    createPersona: vi.fn(async (body) => ({ id: 2, ...body })),
    setActivePersona: vi.fn(async (personaId) => ({ id: personaId, name: personaId === 2 ? "Tutor" : "JARVIS", instructions: "", model_name: "qwen2.5:3b", voice_id: null, voice_speed: 1 })),
    rateMessage: vi.fn(async (_messageId, body) => body),
    feedbackAnalytics: vi.fn(async () => ({ total: 0, ratings: { up: 0, down: 0 }, by_model: [] })),
    exportFeedback: vi.fn(async () => ({ records: [] })),
    messageTrace: vi.fn(async (messageId) => ({ message_id: messageId, model: "qwen2.5:3b", persona_name: "JARVIS", route: { intent: "chat" }, agents: ["router", "chat"], tools: [], chunks: [], memory_count: 0, latency_ms: 1000, first_token_ms: 100 })),
    listModels: vi.fn(async () => ({ available: true, current: "qwen2.5:3b", models: [{ name: "qwen2.5:3b", size_mb: 2000 }] })),
    setCurrentModel: vi.fn(async (model) => ({ available: true, current: model, models: [{ name: model, size_mb: 2000 }] })),
    getMemoryEnabled: vi.fn(async () => ({ enabled: true })),
    setMemoryEnabled: vi.fn(async () => null),
    deleteConversation: vi.fn(async () => null),
    ...overrides,
  };
}

/** Stands in for the live connection. Tests call socket.emit(frame) to play the server. */
export function createFakeSockets() {
  const sockets = [];
  const create = (options) => {
    const socket = {
      options,
      connect: vi.fn(),
      close: vi.fn(),
      sendMessage: vi.fn(() => true),
      cancel: vi.fn(() => true),
      emit: (frame) => options.onFrame(frame),
      setStatus: (status) => options.onStatus(status),
    };
    sockets.push(socket);
    return socket;
  };
  return { create, sockets, latest: () => sockets.at(-1) };
}

export function createServices({ api = createFakeApi(), session, sockets = createFakeSockets() } = {}) {
  const sessionStore = createSessionStore(memoryStorage());
  if (session) sessionStore.save(session);
  return { api, sessionStore, createChatSocket: sockets.create, sockets };
}
