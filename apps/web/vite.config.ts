import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API_TARGET = process.env.ABT_API_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": { target: API_TARGET, changeOrigin: false } },
  },
});
