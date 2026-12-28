import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      // the browser calls /api/... and Vite silently forwards it to the
      // real FastAPI server — avoids cross-origin requests entirely
      "/api": {
        // BACKEND_PORT lets Trace run beside another app that already uses 8000
        target: `http://127.0.0.1:${process.env.BACKEND_PORT || 8000}`,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ""),
      },
    },
  },
})
