import { useEffect, useState } from "react";
import { Spin } from "antd";

/** 已耗时提示：秒数计时抽成独立小组件——页面级每秒 setState 会毒化同文件 vitest 用例 */
export function PreviewElapsedHint(): JSX.Element {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => {
      // jsdom 拆除后的竞态窗口（测试收尾未走卸载清理时）window 已不存在：
      // 此时 setState 会打进已卸载的 react-dom → ReferenceError: window is
      // not defined → vitest 记未处理异常退出码 1（CI ubuntu 实证）。停更即可，
      // 遗留定时器随 worker 进程退出消亡，无害。
      if (typeof window === "undefined") return;
      setSeconds((value) => value + 1);
    }, 1000);
    return () => window.clearInterval(timer);
  }, []);
  return <small className="preview-progress-hint" role="status">已进行 {seconds} 秒，样本量大时需要几分钟，请勿关闭页面。</small>;
}

/**
 * 统一的预览进度显示（2026-12-07 用户需求：手动/自动各入口的进度显示方式一致）：
 * 旋转指示 + 进度条 + 百分比，运行中附已耗时提示。进度条样式走全局
 * .preview-progress（原 spot-weld-annotation__progress-track 样式嵌套在
 * meta-progress 下，裸用时不可见）。
 */
export default function PreviewProgress({ progress, running = true }: { progress: number; running?: boolean }) {
  const clamped = Math.min(99, Math.max(3, Math.round(Number(progress) || 0)));
  return <>
    <div className="preview-progress-row">
      {running && <Spin size="small" />}
      <div className="preview-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={clamped}>
        <i style={{ width: `${clamped}%` }} />
      </div>
      <b>{clamped}%</b>
    </div>
    {running && <PreviewElapsedHint />}
  </>;
}
