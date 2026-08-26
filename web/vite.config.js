import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../survey_ginf/web_dist',
    emptyOutDir: true,
  },
})
