import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  workers: 1,
  use: {
    channel: process.env.PW_CHANNEL || 'chrome',
    baseURL: 'http://127.0.0.1:4287',
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: 'node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 4287 --strictPort',
    url: 'http://127.0.0.1:4287',
  },
});
