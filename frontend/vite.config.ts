/// <reference types="vitest/config" />
// Settings for Vite (the development server and build tool) and Vitest (the test runner).
// npm run dev starts the server on http://localhost:5173 with instant reload; npm run build bundles the app into dist/; npm test runs the tests in a fake browser.
// Plugins: react() understands JSX/TSX; tailwindcss() generates the CSS for the Tailwind class names used in the components.

// Vite's function that builds the configuration object.
import { defineConfig } from 'vite';
// The React plugin: understands JSX and TSX files and enables fast refresh.
import react from '@vitejs/plugin-react';
// The Tailwind plugin: generates the CSS for the class names used.
import tailwindcss from '@tailwindcss/vite';

// The configuration exported to Vite and Vitest.
// In development the Vite server forwards /api to the Flask backend (port 8000), so the browser sees a single origin.
export default defineConfig({
  // The plugins to use.
  plugins: [react(), tailwindcss()],
  // Settings for the development server.
  server: {
    // The port the development server listens on.
    port: 5173,
    // VITE_BACKEND_URL can point to another backend address; by default the local Flask server.
    proxy: { '/api': { target: process.env.VITE_BACKEND_URL ?? 'http://localhost:8000', changeOrigin: true } },
  },
  // Settings for the production build.
  build: {
    // Options for the bundler (Rollup).
    rollupOptions: {
      // Third-party code changes less often than the app: a separate file stays cached between app releases.
      output: { manualChunks: { vendor: ['recharts', 'react', 'react-dom'] } },
    },
    // That vendor file (React, recharts and its d3 modules) is ~550 kB minified, ~160 kB gzipped.
    chunkSizeWarningLimit: 600,
  },
  // Settings for the Vitest test runner.
  test: {
    environment: 'jsdom',                      // a fake browser inside Node, so components can be rendered in tests
    include: ['src/**/*.test.{ts,tsx}'],       // which files are tests
    setupFiles: ['src/test/setup.ts'],         // runs before every test file
  },
});
