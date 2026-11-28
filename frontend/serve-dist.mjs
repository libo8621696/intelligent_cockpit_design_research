// Offline frontend launcher for intranet deployment.
// Serves the already-built frontend/dist/ build on port 5173 and proxies
// /api/* (JSON) and /audio/noise/** (wav playback) to the backend like the
// Vite dev proxy in vite.config.ts.
//
// When to use:
//   - The intranet host cannot reach npm (no registry), and the aarch64-native
//     @rollup / @esbuild packages needed by `vite dev`/`vite build` are missing,
//     so `npm run dev`/`npm run build` cannot run on this host.
//   - You still want the web UI reachable on 5173 against the running backend.
//
// To get a *fresh* dist/ on another (internet-connected) machine:
//   cd frontend && rm -rf node_modules && npm ci && npm run build
//   then copy the resulting frontend/dist/ back to this host.

import http from 'node:http';
import { createReadStream, existsSync, statSync } from 'node:fs';
import { extname, join, normalize, resolve } from 'node:path';

const PORT = Number(process.env.PORT || 5173);
const HOST = process.env.HOST || '0.0.0.0';
const DIST_DIR = resolve(process.env.DIST_DIR || 'dist');
const API_TARGET = process.env.API_TARGET || 'http://localhost:8081';

if (!existsSync(DIST_DIR)) {
  console.error(`[serve-dist] dist directory not found: ${DIST_DIR}`);
  process.exit(1);
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.map': 'application/json',
};

function sendFile(res, filePath) {
  const stat = statSync(filePath);
  const mime = MIME[extname(filePath)] || 'application/octet-stream';
  res.writeHead(200, {
    'Content-Type': mime,
    'Content-Length': stat.size,
    'Cache-Control': 'no-cache',
  });
  createReadStream(filePath).pipe(res);
}

function send404(res, msg = 'Not Found') {
  res.writeHead(404, { 'Content-Type': 'text/plain; charset=utf-8' });
  res.end(msg);
}

// Headers that must be passed through unchanged for media playback and caching.
// 关键：浏览器读取 wav 时会发送 Range 请求，后端返回 206 + Content-Range。
// 如果不转发 Content-Range / Content-Length / Accept-Ranges，浏览器会认为
// 这个音频流不完整而拒绝播放（表现为“音频播放失败”，与本地声卡无关）。
const PASS_THROUGH_HEADERS = [
  'content-type',
  'content-length',
  'content-range',
  'accept-ranges',
  'content-encoding',
  'content-disposition',
  'cache-control',
  'last-modified',
  'etag',
];

// Proxy an HTTP request to the backend (used for /api/*, /audio/noise/**, /spectra/noise/**).
function proxyApi(req, res) {
  const apiReq = http.request(
    API_TARGET + req.url,
    { method: req.method, headers: req.headers },
    (apiRes) => {
      const headers = {};
      for (const name of PASS_THROUGH_HEADERS) {
        if (apiRes.headers[name] !== undefined) {
          headers[name] = apiRes.headers[name];
        }
      }
      res.writeHead(apiRes.statusCode || 502, headers);
      apiRes.pipe(res);
    },
  );
  apiReq.on('error', (err) => {
    if (!res.headersSent) {
      res.writeHead(502, { 'Content-Type': 'text/plain; charset=utf-8' });
      res.end(`Bad Gateway (${err.message})`);
    } else {
      res.end();
    }
  });
  // 浏览器切换页面/拖动进度条时会中止请求，及时释放后端连接
  req.on('aborted', () => apiReq.destroy());
  res.on('close', () => apiReq.destroy());
  req.pipe(apiReq);
}

const server = http.createServer((req, res) => {
  const urlPath = decodeURIComponent((req.url || '/').split('?')[0]);

  // Pass API calls straight through to the backend.
  if (urlPath.startsWith('/api/') || urlPath.startsWith('/audio/') || urlPath.startsWith('/spectra/')) {
    return proxyApi(req, res);
  }

  // Static file, guarded against path traversal.
  let filePath = normalize(join(DIST_DIR, urlPath));
  if (!filePath.startsWith(DIST_DIR)) {
    return send404(res, 'Forbidden');
  }

  if (existsSync(filePath) && statSync(filePath).isFile()) {
    return sendFile(res, filePath);
  }

  // SPA fallback → serve index.html (Vue Router history mode).
  const index = join(DIST_DIR, 'index.html');
  if (existsSync(index)) {
    return sendFile(res, index);
  }

  send404(res);
});

server.listen(PORT, HOST, () => {
  console.log(`[serve-dist] serving ${DIST_DIR} on http://${HOST}:${PORT}`);
  console.log(`[serve-dist] /api/* proxied to ${API_TARGET}`);
});

process.on('SIGTERM', () => server.close(() => process.exit(0)));
process.on('SIGINT', () => server.close(() => process.exit(0)));
