import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = path.dirname(fileURLToPath(import.meta.url))

/* robots.txt, sitemap.xml and 404.html are hand-written but must carry the
   deployment prefix, and Vite only substitutes %BASE_URL% in index.html —
   public/ files are copied verbatim. This rewrites those three as they are
   emitted, so a root deployment and the /hunarlink.0/ Pages deployment both
   get correct URLs from one source. 404.html matters most: it is the file
   GitHub Pages serves for every deep link, and a stale prefix in it bounces
   visitors to a different repository's site. */
function baseUrlInPublicFiles(base, siteOrigin) {
  const files = ['robots.txt', 'sitemap.xml', '404.html']
  return {
    name: 'base-url-in-public-files',
    apply: 'build',
    writeBundle(options) {
      /* Copy and rewrite in the same pass: Vite has not necessarily flushed
         public/ to disk when this hook runs, so rely on the source file. */
      const publicDir = path.join(HERE, 'public')
      const dir = options.dir
      if (!dir) return
      /* Two tokens, deliberately:
         %BASE_URL%  a path prefix ("/", "/hunarlink.0/") for 404.html's asset
                     links, where an absolute URL would be wrong.
         %SITE_ORIGIN% an absolute origin for sitemap.xml and robots.txt. Those
                     are handed to Google as files, and a sitemap <loc> must be
                     a fully qualified URL -- a bare "/artisans" is invalid XML
                     for the sitemaps schema and the whole file is rejected.
                     Absolute URLs also let one sitemap list both hosts. */
      for (const file of files) {
        const source = path.join(publicDir, file)
        if (!fs.existsSync(source)) continue
        let text = fs.readFileSync(source, 'utf8')
        if (file === 'robots.txt') {
          /* robots.txt rules are path prefixes with no wildcard support: a
             root deployment's "/profile" would also disallow "/profile-photo"
             and, worse, "/category/" rules quietly ignore the trailing slash
             distinction. Keep the deployment prefix on Disallow lines only,
             and make the one Allow that matters (the home page) exact. */
          text = text
            .replace(/^Disallow: %BASE_URL%/gm, 'Disallow: ' + base)
            .replace(/^Allow: %BASE_URL%\$$/gm, 'Allow: ' + base + '$')
        }
        text = text
          .replaceAll('%SITE_ORIGIN%%BASE_URL%', siteOrigin + base)
          .replaceAll('%SITE_ORIGIN%', siteOrigin)
          .replaceAll('%BASE_URL%', base)
        fs.writeFileSync(path.join(dir, file), text)
      }
    }
  }
}

/* index.html needs the deployment root in two tags (<link rel=canonical> and
   og:url) where Vite's own %BASE_URL% cannot be used: it resolves a bare
   placeholder to the public/ directory and fails the HTML build with EISDIR.
   __SITE_ROOT__ is our own token, replaced here with the same base Vite is
   about to compile in. */
function siteRootToken(base) {
  const root = base.replace(/\/+$/, '')
  return {
    name: 'site-root-token',
    transformIndexHtml(html) {
      return html.replaceAll('__SITE_ROOT__', root)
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
  /* GitHub Pages serves THIS repository at /hunarlink.0/ — the repository
     name, dots included. It is not /hunarlink/, which is a different
     repository with its own Pages site; pointing here is a blank page,
     because every script resolves to a folder that does not exist.
     `npm run build:root` writes the deployable build to ../dist, and
     sync-build.ps1 copies it to the repo root that Pages publishes. */
  /* Vercel runs the plain `npm run build`, and its URL is the bare root:
     https://<project>.vercel.app/. The GitHub-Pages prefix below must not
     follow the build there, or every script 404s. Detection is automatic --
     Vercel sets VERCEL=1 during a build -- so the same repo keeps deploying to
     Pages unchanged, and VITE_BASE can override the prefix by hand.
     The build writes to app/dist, which is what the Vercel project's Output
     Directory is set to; it must not be ../dist, because Vercel's project root
     here is `app` and rejects output outside it. */
  /* Canonical origin for sitemap.xml and robots.txt. The production host is
     configurable because the site is currently served from two of them (Vercel
     and GitHub Pages) and a real domain is coming; whatever is set here is the
     one Google is told to treat as canonical. */
  const siteOrigin = (process.env.VITE_SITE_ORIGIN || 'https://hunarlink.in').replace(/\/+$/, '')
  const onVercel = !!process.env.VERCEL
  const explicitBase = process.env.VITE_BASE
  const rootBase =
    explicitBase ||
    (adminPreview || isDevServer || onVercel
      ? '/'
      : atRoot
        ? '/hunarlink.0/'
        : '/hunarlink/react/')
  return {
    plugins: [
      react(),
      siteRootToken(rootBase),
      baseUrlInPublicFiles(rootBase, siteOrigin),
      ...(adminPreviewEntry ? [adminPreviewEntry] : []),
    ],
    base: rootBase,
    build: {
      /* Vercel's project root is the `app` folder for these projects, so the
         output has to stay inside it; a repo-root Vercel project picks the
         same files up from app/dist (see the two vercel.json files). */
      outDir: atRoot ? '../dist' : onVercel ? 'dist' : '../react',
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
