import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser only ever talks to /api on the dev server; Vite forwards it to the API.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" },
  },
});
