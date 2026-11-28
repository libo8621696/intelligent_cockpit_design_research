import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { resolve } from 'path'

// 后端地址可通过环境变量覆盖，默认指向本机，便于外部复现。
const backendOrigin = process.env.VITE_BACKEND_ORIGIN || 'http://127.0.0.1:8081'

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': resolve(__dirname, 'src')
    }
  },
  server: {
    host: '0.0.0.0',
    port: 5173,
    allowedHosts: true,
    // Increase request body size limit for large imports (default 1MB is too small)
    fs: {
      strict: false,
    },
    proxy: {
      '/api': {
        target: backendOrigin,
        changeOrigin: true,
        // Prevent proxy-level timeouts on long-running batch imports
        timeout: 300000,        // 5 min – socket timeout for incoming client connection
        proxyTimeout: 300000,   // 5 min – socket timeout for proxy → target upstream
        configure: (proxy) => {
          proxy.on('error', (err, req, res) => {
            console.error('[Vite Proxy Error]', err.message)
            // Don't crash on proxy errors – let the client handle them
          })
        },
      },
      // 驾驶舱噪声库：切分好的 wav 音频片段（后端 8081 以 /audio/noise/** 静态挂载）
      '/audio': {
        target: backendOrigin,
        changeOrigin: true,
      },
      // 驾驶舱噪声库：噪声音频片段频谱分析图（后端 8081 以 /spectra/noise/** 静态挂载）
      '/spectra': {
        target: backendOrigin,
        changeOrigin: true,
      }
    }
  }
})
