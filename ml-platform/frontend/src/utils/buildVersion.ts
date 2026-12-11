// 升级热切换：构建时 vite 烙 __BUILD_ID__ 进包，并同步在静态根输出
// build-id.txt（见 vite.config.ts 的 build-version-marker 插件）。
// 登录成功后比对两者——不一致说明标签页驻留的是升级前的旧包（登录是
// 页内路由不刷新文档），整页重载换新包（2026-12-09 r20 现场实证）。
declare const __BUILD_ID__: string

export async function ensureFreshBundle(): Promise<void> {
  // 仅生产构建启用：dev/测试环境静态根没有 build-id.txt，且 dev 本就即时刷新
  if (!import.meta.env.PROD) return
  try {
    const res = await fetch(`/build-id.txt?bust=${Date.now()}`, { cache: "no-store" })
    if (!res.ok) return
    const served = (await res.text()).trim()
    if (served && served !== __BUILD_ID__) {
      window.location.reload()
      // 重载已发起：挂起调用方，避免抢在文档卸载前继续路由
      await new Promise(() => {})
    }
  } catch {
    // 探测失败按原路径继续（静态根缺失/网络异常等）
  }
}
