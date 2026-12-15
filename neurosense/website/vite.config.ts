import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// One address for everything, in dev and in `vite preview` (no CORS): `/api/*` goes to FastAPI on 8000, and
// `/evidence/*` to the evidence plan app (`python -m rehab.app`) on 8765, which sees the path without the prefix.
const proxy = {
  '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
  '/evidence/': {
    target: 'http://127.0.0.1:8765',
    changeOrigin: true,
    rewrite: (path: string) => path.replace(/^\/evidence/, ''),
  },
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy },
  // `vite preview` serves the built app; the tunnel host is allowed so a demo link can point at it
  preview: { proxy, allowedHosts: ['.trycloudflare.com'] },
})
