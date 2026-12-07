import { defineConfig, searchForWorkspaceRoot } from 'vite'
import react from '@vitejs/plugin-react'

// The KALX Staff Guide's capture tool (guide/capture/) runs its own backend
// on another port
const backend = process.env.VITE_BACKEND_URL ?? 'http://localhost:8420'

// https://vitejs.dev/config/
export default defineConfig({
  base: '/',
  plugins: [react()],
  server: {
    port: 3000,
    fs: {
      // src/guideCoverage.test.ts reads the KALX Staff Guide's pages
      allow: [searchForWorkspaceRoot(process.cwd()), '../guide/src/content/docs'],
    },
    proxy: {
      '/api': {
        target: backend,
        changeOrigin: true,
      },
      // Short links. A regex, so it doesn't also catch paths like /google
      '^/go/': {
        target: backend,
        changeOrigin: true,
      },
    },
  },
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    // Longer than the wait for findBy* and waitFor in src/test/setup.ts, so a failed
    // wait reports what it couldn't find instead of a plain timeout.
    testTimeout: 15000,
    // Some files import a lazily loaded section in beforeAll (App.test.tsx,
    // PassGiveawayApp.test.tsx), so their tests don't wait on Vitest
    // transforming it. Alone that takes about 2s; in a full run, with every
    // worker transforming modules at once, it has taken over the default 10s.
    hookTimeout: 60000,
    experimental: {
      diagnostics: {
        // Vitest suggests `pool: 'vmThreads'` or `isolate: false` to avoid
        // creating jsdom once per file. Neither made this suite faster when
        // measured, and `isolate: false` would share module mocks across
        // files, so silence the hint.
        environment: false,
      },
    },
  },
})
