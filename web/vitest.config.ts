import { defineConfig } from "vitest/config";

// Kept apart from vite.config.ts, because the React Router plugin expects a running app.
export default defineConfig({ test: { include: ["app/**/*.test.{ts,tsx}"] } });
