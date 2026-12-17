import { fileURLToPath } from 'node:url'
import { searchForWorkspaceRoot } from 'vite'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Backend target is overridable for e2e runs where port 8000 is occupied.
// 默认用显式 IPv4：uvicorn e2e 实例只绑 127.0.0.1，而 localhost 在部分环境
// 优先解析为 ::1（IPv6），代理会静默连不上后端（登录停留 /login）。
const apiProxyTarget = process.env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000'
const wsProxyTarget = apiProxyTarget.replace(/^http/, 'ws')

// 升级热切换标记（2026-12-09 r20 现场实证：升级后已开标签页驻留旧包，
// 登录是页内路由看不到新界面，须手动刷新）。构建时烙 __BUILD_ID__ 进包
// 并随产物输出 build-id.txt；登录成功后比对两者（src/utils/buildVersion.ts），
// 不一致即整页重载换新包。仅构建模式产出，dev 不受影响。
const BUILD_MARKER_ID = new Date().toISOString()
const buildVersionMarker = {
  name: 'build-version-marker',
  config() {
    return { define: { __BUILD_ID__: JSON.stringify(BUILD_MARKER_ID) } }
  },
  generateBundle() {
    this.emitFile({ type: 'asset', fileName: 'build-id.txt', source: BUILD_MARKER_ID })
  },
}

export default defineConfig({
  plugins: [react(), buildVersionMarker],
  server: {
    port: 5173,
    // 允许画布「操作手册」弹窗 ?raw 导入仓库级 docs 手册（位于 frontend 根之外）
    fs: { allow: [searchForWorkspaceRoot(process.cwd()), fileURLToPath(new URL('../docs', import.meta.url))] },
    proxy: {
      // 代理 key 必须带尾斜杠：'/api' 前缀匹配会把前端路由 /api-marketplace
      // 吞进后端代理（整页加载/F5 404，r21 门禁 e2e 实证）；前端 API 调用
      // 恒为 /api/xxx、WS 恒为 /ws/xxx，无裸 /api、/ws 路径。
      '/api/': { target: apiProxyTarget, changeOrigin: true },
      '/ws/': { target: wsProxyTarget, ws: true },
    },
  },
})
