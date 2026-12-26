import { describe, expect, it, vi } from "vitest";
import { ApiError, createApi } from "./api.js";

function reply(status, body) {
  const text = body === undefined ? "" : typeof body === "string" ? body : JSON.stringify(body);
  return new Response(status === 204 ? null : text, { status });
}

function setup({ token = "jv_token", response = reply(200, { ok: true }), onUnauthorized } = {}) {
  const fetchImpl = vi.fn(async () => response);
  const api = createApi({ fetchImpl, getToken: () => token, onUnauthorized });
  return { api, fetchImpl };
}

describe("requests", () => {
  it("keeps voice endpoints local and sends speech text with the session token", async () => {
    const { api, fetchImpl } = setup({ response: reply(200, { enabled: true }) });
    await api.voiceStatus();
    const [, options] = fetchImpl.mock.calls[0];
    expect(fetchImpl.mock.calls[0][0]).toBe("/api/voice/status");
    expect(options.headers.Authorization).toBe("Bearer jv_token");
    expect(options.headers.Accept).toBe("application/json");
  });

  it("sends installed voice and playback speed to local synthesis", async () => {
    const wav = {
      ok: true,
      status: 200,
      blob: vi.fn(async () => "wav"),
    };
    const { api, fetchImpl } = setup({ response: wav });

    const result = await api.synthesizeSpeech("Hello there.", {
      voiceId: "en_US-ljspeech-medium",
      speed: 1.2,
    });

    const [url, options] = fetchImpl.mock.calls[0];
    expect(result).toBe("wav");
    expect(wav.blob).toHaveBeenCalledOnce();
    expect(url).toBe("/api/voice/synthesize");
    expect(JSON.parse(options.body)).toEqual({
      text: "Hello there.",
      voice_id: "en_US-ljspeech-medium",
      speed: 1.2,
    });
    expect(options.headers.Accept).toBe("audio/wav");
  });

  it("sends the login token as a Bearer header", async () => {
    const { api, fetchImpl } = setup();
    await api.me();
    const [url, options] = fetchImpl.mock.calls[0];
    expect(url).toBe("/api/auth/me");
    expect(options.method).toBe("GET");
    expect(options.headers.Authorization).toBe("Bearer jv_token");
  });

  it("sends JSON bodies with the right content type", async () => {
    const { api, fetchImpl } = setup();
    await api.createConversation("Plans");
    const [, options] = fetchImpl.mock.calls[0];
    expect(options.method).toBe("POST");
    expect(options.headers["Content-Type"]).toBe("application/json");
    expect(JSON.parse(options.body)).toEqual({ title: "Plans" });
  });

  it("never sends a token on login, register or status calls", async () => {
    const { api, fetchImpl } = setup();
    await api.login("ada", "pw");
    await api.register("ada", "pw");
    await api.authStatus();
    for (const [, options] of fetchImpl.mock.calls) {
      expect(options.headers.Authorization).toBeUndefined();
    }
  });

  it("builds query strings and skips missing values", async () => {
    const { api, fetchImpl } = setup();
    await api.listMessages(7, { limit: 20 });
    await api.listMessages(7, { limit: 20, beforeId: 55 });
    expect(fetchImpl.mock.calls[0][0]).toBe("/api/conversations/7/messages?limit=20");
    expect(fetchImpl.mock.calls[1][0]).toBe("/api/conversations/7/messages?limit=20&before_id=55");
  });

  it("encodes ids and search text safely", async () => {
    const { api, fetchImpl } = setup();
    await api.deleteConversation("a/b");
    await api.searchMessages("hash map & more");
    expect(fetchImpl.mock.calls[0][0]).toBe("/api/conversations/a%2Fb");
    expect(fetchImpl.mock.calls[1][0]).toBe("/api/search/messages?q=hash+map+%26+more&limit=20");
  });

  it("returns null for 204 responses", async () => {
    const { api } = setup({ response: reply(204) });
    expect(await api.logout()).toBeNull();
  });
});

describe("errors", () => {
  it("turns the server's error format into an ApiError", async () => {
    const body = { error: { code: "not_found", message: "Conversation not found.", request_id: "x" } };
    const { api } = setup({ response: reply(404, body) });
    await expect(api.listMessages(1)).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      code: "not_found",
      message: "Conversation not found.",
    });
  });

  it("keeps validation details such as password problems", async () => {
    const body = { error: { code: "invalid_input", message: "Bad password.", details: { problems: ["Too short."] } } };
    const { api } = setup({ response: reply(422, body) });
    const error = await api.register("ada", "x").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.details.problems).toEqual(["Too short."]);
  });

  it("copes with error responses that are not JSON", async () => {
    const { api } = setup({ response: reply(502, "<html>Bad gateway</html>") });
    await expect(api.me()).rejects.toMatchObject({ status: 502, code: "http_502" });
  });

  it("reports an unreachable server in plain words", async () => {
    const api = createApi({ fetchImpl: vi.fn(async () => { throw new TypeError("failed"); }) });
    const error = await api.me().catch((e) => e);
    expect(error.status).toBe(0);
    expect(error.code).toBe("network_error");
    expect(error.message).toContain("Is it running");
  });
});

describe("expired logins", () => {
  const unauthorized = { error: { code: "authentication_required", message: "Your session is invalid." } };

  it("tells the app when a logged-in request gets 401", async () => {
    const onUnauthorized = vi.fn();
    const { api } = setup({ response: reply(401, unauthorized), onUnauthorized });
    await expect(api.me()).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).toHaveBeenCalledTimes(1);
  });

  it("does not treat a wrong password as an expired login", async () => {
    const onUnauthorized = vi.fn();
    const { api } = setup({ token: null, response: reply(401, unauthorized), onUnauthorized });
    await expect(api.login("ada", "wrong")).rejects.toMatchObject({ status: 401 });
    expect(onUnauthorized).toHaveBeenCalledTimes(0);
  });

  it("ignores other error statuses", async () => {
    const onUnauthorized = vi.fn();
    const { api } = setup({ response: reply(403, { error: { code: "permission_denied", message: "No." } }), onUnauthorized });
    await expect(api.me()).rejects.toMatchObject({ status: 403 });
    expect(onUnauthorized).toHaveBeenCalledTimes(0);
  });
});
