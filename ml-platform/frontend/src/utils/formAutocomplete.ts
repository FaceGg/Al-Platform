// 平台级关闭浏览器输入历史下拉（autocomplete）。
//
// 背景（2026-12-28 用户报障）：新建手动/自动标注任务的「任务名称」输入时
// 浏览器弹出以往输入过的历史记录。浏览器对未声明 autocomplete 的单行文本框
// 默认提供历史回填下拉，对名称类字段是纯噪音。全平台单行文本框约 200 处，
// 逐个补属性会产生巨大机械 diff 且未来新页面会回潮，因此在入口统一挂
// MutationObserver，把新出现的文本类 <input> 自动钉上 autocomplete="off"。
//
// 豁免（保留浏览器默认行为）：
// - type="password"（登录/密钥字段，密码管理器照常工作）；
// - 已显式声明 autocomplete 的输入（开发者意图优先，如登录表单）；
// - 带 data-keep-autocomplete 的输入（未来个别字段想保留历史的逃生口）；
// - 非文本类 type（number/date/checkbox/radio/file/…）：浏览器本就不提供
//   历史下拉，不动它们避免无谓 DOM 改写。

const TEXT_LIKE_TYPES = new Set(["", "text", "search", "url", "tel", "email"]);

function pinInput(input: HTMLInputElement): void {
  if (input.dataset.autocompletePinned === "true") {
    return;
  }
  const type = (input.getAttribute("type") ?? "").toLowerCase();
  if (type === "password" || !TEXT_LIKE_TYPES.has(type)) {
    return;
  }
  if (input.hasAttribute("autocomplete") || input.dataset.keepAutocomplete === "true") {
    // 显式声明（含平台既有 6 处 autoComplete）与逃生口属性优先。
    input.dataset.autocompletePinned = "true";
    return;
  }
  input.setAttribute("autocomplete", "off");
  input.dataset.autocompletePinned = "true";
}

function scanTree(root: Element): void {
  if (root instanceof HTMLInputElement) {
    pinInput(root);
  }
  root.querySelectorAll("input").forEach((element) => pinInput(element));
}

export function disableBrowserFormAutocomplete(): MutationObserver | null {
  if (typeof document === "undefined" || typeof MutationObserver === "undefined") {
    return null;
  }
  if (document.body) {
    document.querySelectorAll("input").forEach((element) => pinInput(element));
  }
  const observer = new MutationObserver((records) => {
    for (const record of records) {
      record.addedNodes.forEach((node) => {
        if (node.nodeType === Node.ELEMENT_NODE) {
          scanTree(node as Element);
        }
      });
    }
  });
  observer.observe(document, { childList: true, subtree: true });
  return observer;
}
