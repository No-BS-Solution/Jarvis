import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

export default defineConfig({
  // Emit relative asset URLs (./assets/…) so the packaged Electron app can load
  // them over file://. With the default base '/', assets resolve to the drive
  // root under file:// and never load — leaving a blank (black) window.
  base: './',
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
      },
      '/health': {
        target: 'http://localhost:8000',
      },
    },
  },
});
