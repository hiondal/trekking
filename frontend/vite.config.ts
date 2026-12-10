import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import path from 'node:path'

// 루트 .env 의 DEV_PROXY_* 만 읽음(비밀 값은 읽지 않음, 브라우저에 노출되지 않음)
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, path.resolve(import.meta.dirname, '..'), ['DEV_PROXY_'])
  const proxyTo = (key: string, fallback: string) => ({
    target: env[key] || fallback,
    changeOrigin: true,
    rewrite: (p: string) => p.replace(/^\/api\/(member|course|outing)/, ''),
  })

  return {
    plugins: [react()],
    resolve: {
      alias: { '@': path.resolve(import.meta.dirname, './src') },
    },
    server: {
      port: 3000,
      strictPort: true,
      proxy: {
        '/api/member': proxyTo('DEV_PROXY_MEMBER', 'http://localhost:8081'),
        '/api/course': proxyTo('DEV_PROXY_COURSE', 'http://localhost:8082'),
        '/api/outing': proxyTo('DEV_PROXY_OUTING', 'http://localhost:8083'),
      },
    },
  }
})
