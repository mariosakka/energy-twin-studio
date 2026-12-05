import { defineConfig } from '@playwright/test'

// Software GL so the R3F canvas can render in headless Chromium without a GPU.
const GL_ARGS = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']

export default defineConfig({
  testDir: 'e2e',
  workers: 1, // the real-API specs share one backend
  use: { launchOptions: { args: GL_ARGS } },
  projects: [
    { name: 'mock', testMatch: 'studio.spec.ts', use: { baseURL: 'http://localhost:4173' } },
    { name: 'real', testMatch: 'real.spec.ts', use: { baseURL: 'http://localhost:5173' } },
  ],
  webServer: [
    { // real backend; runs/models holds the trained surrogates
      command: '../backend/.venv/Scripts/energytwin serve --port 8000 --runs-root ../runs',
      url: 'http://127.0.0.1:8000/v1/models', reuseExistingServer: true, timeout: 60_000,
    },
    { command: 'npm run dev -- --port 5173 --strictPort', url: 'http://localhost:5173', reuseExistingServer: true },
    { // mock-API build (separate outDir so it never clobbers dist/)
      command: 'npx vite build --outDir dist/mock --emptyOutDir && npx vite preview --outDir dist/mock --port 4173 --strictPort',
      url: 'http://localhost:4173', reuseExistingServer: true, timeout: 120_000, env: { VITE_USE_MOCK: '1' },
    },
  ],
})
