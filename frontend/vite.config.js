import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Los datos de prueba viven en ../contracts/examples (una sola fuente de verdad).
    fs: { allow: ['..'] },
  },
})
