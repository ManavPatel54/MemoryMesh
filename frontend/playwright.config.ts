import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:5174',
    channel: process.platform === 'win32' ? 'msedge' : 'chromium',
  },
  webServer: [
    {
      cwd: '../backend',
      command: process.platform === 'win32'
        ? '.\\.venv\\Scripts\\python.exe -m tests.serve_browser'
        : '.venv/bin/python -m tests.serve_browser',
      url: 'http://127.0.0.1:8101/api/health',
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 5174',
      url: 'http://127.0.0.1:5174',
      env: { VITE_API_BASE_URL: 'http://127.0.0.1:8101/api' },
      reuseExistingServer: false,
    },
  ],
})
