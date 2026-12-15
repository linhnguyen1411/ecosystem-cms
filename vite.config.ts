import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import { defineConfig } from 'vite';

const apiTarget = process.env.VITE_API_TARGET || 'http://127.0.0.1:3101';

export default defineConfig(() => ({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, '.'),
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes('node_modules')) {
            if (id.includes('/src/App.tsx')) return 'admin-app';
            return undefined;
          }
          if (id.includes('lucide-react')) return 'vendor-icons';
          if (id.includes('react-dom') || id.includes('react-router')) return 'vendor-react';
          if (id.includes('react-markdown') || id.includes('remark-')) {
            return 'vendor-markdown';
          }
          return 'vendor';
        },
      },
    },
  },
  server: {
    proxy: {
      '/api': { target: apiTarget, changeOrigin: true },
      '/property-images': { target: apiTarget, changeOrigin: true },
      '/blog-covers': { target: apiTarget, changeOrigin: true },
      '/content-images': { target: apiTarget, changeOrigin: true },
      '/agent-avatars': { target: apiTarget, changeOrigin: true },
    },
  },
}));
