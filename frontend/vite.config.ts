import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  publicDir: '../samples',
  server: { port: 5173 },
  build: {
    rollupOptions: {
      input: {
        main: './index.html',
        redirect: './redirect.html',
      },
    },
  },
  test: { environment: 'jsdom' },
})
