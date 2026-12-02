import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

/* robots.txt and sitemap.xml are hand-written but must carry the deployment
   prefix, and Vite only substitutes %BASE_URL% in index.html — public/ files
   are copied verbatim. This rewrites the two files as they are emitted, so a
   root deployment and the /hunarlink/ Pages deployment both get correct URLs
   from one source. */
function baseUrlInPublicFiles(base) {
  const files = ['robots.txt', 'sitemap.xml']
  return {
    name: 'base-url-in-public-files',
    apply: 'build',
    writeBundle(options) {
      /* Copy and rewrite in the same pass: Vite has not necessarily flushed
         public/ to disk when this hook runs, so rely on the source file. */
      const publicDir = path.join(HERE, 'public')
      const dir = options.dir
      if (!dir) return
      for (const file of files) {
        const source = path.join(publicDir, file)
        if (!fs.existsSync(source)) continue
        const text = fs.readFileSync(source, 'utf8').replaceAll('%BASE_URL%', base)
        fs.writeFileSync(path.join(dir, file), text)
      }
    }
  }
}

export default defineConfig(({ command, mode }) => {
  const atRoot = mode === 'root'
  const isDevServer = command === 'serve'
  const adminPreview = process.env.HUNARLINK_ADMIN_PREVIEW === '1'
  const adminPreviewEntry = adminPreview ? {
    name: 'admin-login-preview-entry',
    configureServer(server) {
      /* This review server opens at /; show the user sign-in page immediately
         so its new Admin Login link is visible and clickable in the preview. */
      server.middlewares.use((req, res, next) => {
        const path = (req.url || '').split('?')[0]
        if (path === '/' || path === '/index.html') {
          res.statusCode = 302
          res.setHeader('Location', '/login')
          res.end()
          return
        }
        next()
      })
    }
  } : null
  return {
    plugins: [react(), baseUrlInPublicFiles(adminPreview || isDevServer ? '/' : mode === 'root' ? '/hunarlink/' : '/hunarlink/react/'), ...(adminPreviewEntry ? [adminPreviewEntry] : [])],
    base: adminPreview || isDevServer ? '/' : atRoot ? '/hunarlink/' : '/hunarlink/react/',
    build: {
      outDir: atRoot ? '../dist' : '../react',
      emptyOutDir: true,
      chunkSizeWarningLimit: 1200,
      rollupOptions: {
        output: {
          /* React and the router change far less often than the app, so they
             get their own long-lived chunks. Leave @clerk (and its internal
             query/dequal deps) unassigned so they stay inside the lazy
             ClerkBoundary chunk and never pull into vendor-react or index
             preloads. */
          manualChunks(id) {
            if (id.includes('node_modules')) {
              if (id.includes('@clerk') || id.includes('@tanstack') || id.includes('dequal')) {
                return undefined
              }
              if (id.includes('react-router')) return 'vendor-router'
              if (/[\\/]node_modules[\\/](react|react-dom|scheduler)[\\/]/.test(id)) {
                return 'vendor-react'
              }
              return 'vendor'
            }
            return undefined
          }
        }
      }
    },
    server: {
      host: '0.0.0.0',
      port: 5173,
      allowedHosts: true,
      proxy: {
        /* HunarSathi AI Buyer Chatbot (:5050) — matched before /api -> FastAPI (:8000) */
        '/api/chat': { target: 'http://127.0.0.1:5050', changeOrigin: true },
        '/api/session': { target: 'http://127.0.0.1:5050', changeOrigin: true },
        '/api/health': { target: 'http://127.0.0.1:5050', changeOrigin: true },
        '/api/warmup': { target: 'http://127.0.0.1:5050', changeOrigin: true },
        '/api/reset': { target: 'http://127.0.0.1:5050', changeOrigin: true },
        /* HunarLink FastAPI Marketplace Backend (:8000) */
        '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
        '/healthz': { target: 'http://127.0.0.1:8000', changeOrigin: true },
        '/readyz': { target: 'http://127.0.0.1:8000', changeOrigin: true }
      }
    }
  }
})
