import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// En dev (npm run dev), Vite joue le rôle de Nginx : même règle
// /api/<service>/X -> http://localhost:<port>/X  (ports de docker-compose)
const services = { collecte: 8001, blending: 8002, production: 8003, pollution: 8004, energy: 8005, fraicheur: 8006 }

const proxy = Object.fromEntries(
  Object.entries(services).map(([name, port]) => [
    `/api/${name}`,
    { target: `http://localhost:${port}`, changeOrigin: true, rewrite: (p) => p.replace(`/api/${name}`, '') },
  ])
)
proxy['/workforce'] = { target: 'http://localhost:8501', changeOrigin: true, ws: true }

export default defineConfig({ plugins: [react()], server: { port: 5173, proxy } })
