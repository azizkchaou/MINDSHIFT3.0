import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // In dev, the app calls /api/... and Vite forwards it to the Python backend (python run.py).
  // API_URL points it at another backend, e.g. a second one on port 8001.
  server: { proxy: { '/api': process.env.API_URL ?? 'http://localhost:8000' } },
})
