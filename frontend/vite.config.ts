import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import path from 'path';
import { readFileSync } from 'node:fs';
import type { Plugin } from 'vite';

// Keep recognition assets on the same origin in development and deployment.
function recognition(): Plugin {
  const assets = new Map([
    ['ocr/worker.js', 'tesseract.js/dist/worker.min.js'],
    ['ocr/core.js', 'tesseract.js-core/tesseract-core-lstm.wasm.js'],
    ['ocr/eng.traineddata.gz', '@tesseract.js-data/eng/4.0.0_best_int/eng.traineddata.gz'],
  ]);
  const read = (file: string) => readFileSync(path.resolve(__dirname, 'node_modules', file));
  return {
    name: 'local-recognition',
    configureServer(server) {
      server.middlewares.use((req,res,next) => {
        const key = req.url?.slice(1) ?? '';
        const file = assets.get(key);
        if (!file) return next();
        res.setHeader('Content-Type', key.endsWith('.js') ? 'text/javascript' : 'application/gzip');
        res.end(read(file));
      });
    },
    generateBundle() {
      for (const [fileName,file] of assets) {
        this.emitFile({ type:'asset', fileName, source:read(file) });
      }
    },
  };
}

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react(), recognition()],
  resolve: {
    alias: {
      '@': path.resolve(__dirname, './src'),
    },
  },
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
});
