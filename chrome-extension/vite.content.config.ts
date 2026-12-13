// Content script build: one self-contained IIFE file (no imports at runtime).
import { resolve } from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => ({
  plugins: [react()],
  define: { "process.env.NODE_ENV": JSON.stringify(mode === "development" ? "development" : "production") },
  build: {
    outDir: "dist",
    emptyOutDir: false, // keep the pages built by vite.config.ts
    sourcemap: mode === "development",
    target: "es2022",
    lib: {
      entry: resolve(__dirname, "src/content/index.tsx"),
      name: "TeluguConnectContent",
      formats: ["iife"],
      fileName: () => "content.js",
    },
  },
}));
