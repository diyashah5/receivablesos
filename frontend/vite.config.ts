import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// The backend has no CORS configuration, so during development the
// Vite server forwards /api/* to FastAPI. The browser only ever talks
// to http://127.0.0.1:5173, which avoids CORS without changing the backend.
export default defineConfig(({ mode }) => {
  // Reads VITE_BACKEND_URL from frontend/.env if present.
  const env = loadEnv(mode, ".", "VITE_");

  return {
    plugins: [react(), tailwindcss()],
    server: {
      host: "127.0.0.1",
      port: 5173,
      proxy: {
        "/api": {
          target: env.VITE_BACKEND_URL || "http://127.0.0.1:8000",
          changeOrigin: true,
          // /api/health -> /health on the backend
          rewrite: (path) => path.replace(/^\/api/, ""),
        },
      },
    },
  };
});
