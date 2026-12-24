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
    systemLogs: vi.fn(async () => ({ enabled: true, entries: [] })),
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
