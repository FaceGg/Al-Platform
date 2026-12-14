/**
 * 白名单 HTML 净化（2026-12-14 智能体技能预览引入）。
 *
 * 技能 SKILL.md 是用户可编辑内容，经 marked 渲染后不能直接进 innerHTML
 * （`<img onerror>`、`<script>`、`javascript:` 链接都是存储型 XSS 入口）。
 * 仓库没有 DOMPurify 依赖且受离线闭包约束，这里用 DOMParser 解析 + 逐节点
 * 重建：文本节点只经 textContent 复制，元素/属性按白名单逐个校验，脚本、
 * 样式、内联框架、SVG/MathML（mXSS 高发区）等连同子树整体丢弃。
 */

const ALLOWED_TAGS = new Set([
  "a", "b", "blockquote", "br", "code", "del", "details", "div", "em", "h1", "h2", "h3",
  "h4", "h5", "h6", "hr", "i", "img", "li", "ol", "p", "pre", "s", "span", "strong", "sub",
  "summary", "sup", "table", "tbody", "td", "tfoot", "th", "thead", "tr", "ul",
]);

/** 连同子树整体丢弃：可执行、可加载外部资源、或解析规则随上下文变化的元素。 */
const DROP_WITH_SUBTREE = new Set([
  "script", "style", "iframe", "object", "embed", "svg", "math", "template", "noscript",
  "link", "meta", "base", "form", "input", "button", "textarea", "select", "option",
  "optgroup", "audio", "video", "canvas", "frame", "frameset", "applet", "title", "xmp",
  "plaintext", "marquee", "dialog", "slot", "portal",
]);

const ALLOWED_ATTRIBUTES: Record<string, readonly string[]> = {
  a: ["href", "title"],
  img: ["src", "alt", "title"],
  code: ["class"],
  td: ["colspan", "rowspan"],
  th: ["colspan", "rowspan"],
  ol: ["start"],
};

const NUMERIC_ATTRIBUTES = new Set(["colspan", "rowspan", "start"]);
const ABSOLUTE_URL = /^(?:https?:|mailto:)/i;
const HAS_SCHEME = /^[a-z][a-z0-9+.-]*:/i;

const ELEMENT_NODE = 1;
const TEXT_NODE = 3;

/** 去掉控制字符：浏览器会把 `jav&#x09;ascript:` 这类拆分写法还原成可执行协议。 */
function compact(value: string): string {
  return value.replace(/[\u0000-\u0020\u007f]+/g, "");
}

/** 只放行绝对地址（http/https/mailto）；相对路径会触发整页跳转，`javascript:`/`data:` 等协议一律拒绝。 */
export function safeLinkUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  const value = raw.trim();
  const probe = compact(value);
  if (!probe || probe.startsWith("//") || HAS_SCHEME.test(probe) && !ABSOLUTE_URL.test(probe)) {
    return null;
  }
  return ABSOLUTE_URL.test(probe) ? value : null;
}

export function safeImageUrl(raw: string | null | undefined): string | null {
  const value = safeLinkUrl(raw);
  return value && /^https?:/i.test(compact(value)) ? value : null;
}

function rebuild(node: Node, doc: Document): Node | null {
  if (node.nodeType === TEXT_NODE) {
    return doc.createTextNode(node.nodeValue ?? "");
  }
  if (node.nodeType !== ELEMENT_NODE) {
    return null;
  }
  const element = node as Element;
  const tag = element.localName.toLowerCase();
  if (DROP_WITH_SUBTREE.has(tag)) {
    return null;
  }
  if (!ALLOWED_TAGS.has(tag)) {
    // 未知但无害的容器：去掉外壳，保留净化后的子节点
    const fragment = doc.createDocumentFragment();
    for (const child of Array.from(element.childNodes)) {
      const safe = rebuild(child, doc);
      if (safe) fragment.appendChild(safe);
    }
    return fragment;
  }
  const clean = doc.createElement(tag);
  const allowed = ALLOWED_ATTRIBUTES[tag];
  if (allowed) {
    for (const attribute of Array.from(element.attributes)) {
      const name = attribute.name.toLowerCase();
      if (!allowed.includes(name)) continue;
      let value = attribute.value;
      if (tag === "a" && name === "href") {
        const url = safeLinkUrl(value);
        if (!url) continue;
        value = url;
        clean.setAttribute("target", "_blank");
        clean.setAttribute("rel", "noopener noreferrer");
      } else if (tag === "img" && name === "src") {
        const url = safeImageUrl(value);
        if (!url) return null;
        value = url;
      } else if (name === "class") {
        const tokens = value.split(/\s+/).filter((token) => /^language-[\w-]+$/.test(token));
        if (!tokens.length) continue;
        value = tokens.join(" ");
      } else if (NUMERIC_ATTRIBUTES.has(name)) {
        if (!/^\d{1,4}$/.test(value)) continue;
      }
      clean.setAttribute(name, value);
    }
  }
  if (tag === "img") {
    clean.setAttribute("loading", "lazy");
    clean.setAttribute("referrerpolicy", "no-referrer");
  }
  for (const child of Array.from(element.childNodes)) {
    const safe = rebuild(child, doc);
    if (safe) clean.appendChild(safe);
  }
  return clean;
}

/** 把不可信 HTML 净化为可安全赋给 innerHTML 的字符串。 */
export function sanitizeHtml(html: string): string {
  if (!html) return "";
  const parsed = new DOMParser().parseFromString(html, "text/html");
  const target = document.implementation.createHTMLDocument("");
  const container = target.createElement("div");
  for (const child of Array.from(parsed.body.childNodes)) {
    const safe = rebuild(child, target);
    if (safe) container.appendChild(safe);
  }
  return container.innerHTML;
}
