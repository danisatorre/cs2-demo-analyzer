import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  build: { outDir: "../src/cs2da/web", emptyOutDir: true },
  // Desarrollo: uv run cs2da-servidor --puerto 8765, y abrir http://localhost:5173/?token=<token>
  server: { proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: true } } },
});
