import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

const backend = "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Always serve on 127.0.0.1 so the page's origin matches what the backend allows.
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // The browser talks only to this server; it forwards API and WebSocket traffic to the
    // backend. Same origin means no CORS to configure and no tokens sent to a second site.
    proxy: {
      "/api": backend,
      "/health": backend,
      "/ws": { target: backend, ws: true },
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.js"],
    css: false,
  },
});
