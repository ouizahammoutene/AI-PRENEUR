import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// En développement, l'API FastAPI tourne sur 127.0.0.1:8000 (scripts\start_backend.bat).
const api = { target: "http://127.0.0.1:8000", changeOrigin: true };

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: true, port: 5173, proxy: { "/api": api, "/score": api, "/health": api } },
  build: { outDir: "dist", chunkSizeWarningLimit: 1200 },
});
