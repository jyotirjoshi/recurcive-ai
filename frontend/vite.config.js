import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const apiUrl = env.VITE_API_URL || 'http://localhost:8000';

  return {
    plugins: [react()],
    server: {
      port: 5173,
      host: '0.0.0.0',
      proxy: {
        // In dev: proxy /api and /health to local backend
        '/api': {
          target: apiUrl,
          changeOrigin: true,
          secure: false,
        },
        '/health': {
          target: apiUrl,
          changeOrigin: true,
        },
      },
    },
    build: {
      outDir: 'dist',
      sourcemap: false,   // disable in production for smaller bundle
      rollupOptions: {
        output: {
          manualChunks: {
            vendor:  ['react', 'react-dom', 'react-router-dom'],
            query:   ['@tanstack/react-query'],
            charts:  ['recharts'],
            icons:   ['lucide-react'],
            window:  ['react-window'],
          },
        },
      },
    },
    define: {
      // Make API URL available at build time for production
      __API_URL__: JSON.stringify(env.VITE_API_URL || ''),
    },
  };
});
