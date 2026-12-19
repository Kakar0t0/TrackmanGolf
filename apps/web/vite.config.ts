import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@golf/contracts': fileURLToPath(new URL('../../packages/contracts/index.ts', import.meta.url)) },
  },
  server: {
    host: '127.0.0.1',
    port: Number(process.env.GOLF_WEB_PORT ?? 5173),
    strictPort: true,
    fs: {
      allow: ['.', '../../packages/contracts', '../../packages/simulation-viewer'].map(
        (path) => fileURLToPath(new URL(path, import.meta.url)),
      ),
    },
    proxy: { '/api': `http://127.0.0.1:${process.env.GOLF_API_PORT ?? '8765'}` },
  },
  build: {
    rollupOptions: { output: { manualChunks: { three: ['three'] } } },
  },
});
