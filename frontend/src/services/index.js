import { createApi } from "./api.js";
import { createChatSocket } from "./chatSocket.js";
import { createSessionStore } from "./session.js";

/** The real services. Tests pass fakes instead (see ServicesContext). */
export function createDefaultServices() {
  const sessionStore = createSessionStore();
  const api = createApi({
    getToken: () => sessionStore.load()?.token ?? null,
    onUnauthorized: () => sessionStore.clear(),
  });
  return { api, sessionStore, createChatSocket };
}
