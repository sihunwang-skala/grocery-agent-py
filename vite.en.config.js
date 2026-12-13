import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  root: 'frontend-en',
  plugins: [react()],
  server: { port: 5174, proxy: { '/api': 'http://localhost:8787' } },
  build: { outDir: 'dist' },
});
