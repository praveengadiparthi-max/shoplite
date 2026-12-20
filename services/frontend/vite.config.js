import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // in "npm run dev", pass API calls to Traefik on localhost:80
    proxy: {
      '/products': 'http://localhost',
      '/orders': 'http://localhost',
      '/register': 'http://localhost',
      '/login': 'http://localhost',
      '/me': 'http://localhost',
    },
  },
})
