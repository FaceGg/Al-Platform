import { describe, expect, it } from "vitest";
import { safeImageUrl, safeLinkUrl, sanitizeHtml } from "./safeHtml";

/** 净化结果里不得残留：脚本/事件属性/可执行协议/内联框架。 */
function expectHostileMarkupAbsent(output: string) {
  const lowered = output.toLowerCase();
  for (const needle of ["<script", "onerror", "onload", "onclick", "javascript:", "<iframe", "<object", "<embed", "<svg", "<math"]) {
    expect(lowered, `must not contain ${needle}`).not.toContain(needle);
  }
}

describe("sanitizeHtml", () => {
  it("keeps ordinary markdown output intact", () => {
    const output = sanitizeHtml(
      '<h2>输入规范</h2><table><thead><tr><th>字段</th></tr></thead><tbody><tr><td><code>governance_task</code></td></tr></tbody></table>'
      + '<ul><li><strong>静态</strong>确定性 DAG</li></ul><pre><code class="language-python">print(1)\n</code></pre>',
    );
    expect(output).toContain("<h2>输入规范</h2>");
    expect(output).toContain("<th>字段</th>");
    expect(output).toContain('<code class="language-python">print(1)');
    expect(output).toContain("<strong>静态</strong>");
  });

  it("drops script/style/iframe/svg subtrees entirely", () => {
    const output = sanitizeHtml(
      '<p>ok</p><script>alert(1)</script><style>body{display:none}</style>'
      + '<iframe src="https://evil.example"></iframe><svg onload="alert(1)"><circle/></svg>'
      + '<img src=x onerror="alert(1)"><math><mtext></mtext></math>'
    );
    expect(output).toBe('<p>ok</p>');
    expectHostileMarkupAbsent(output);
  });

  it("strips event handlers and unsafe attributes but keeps element text", () => {
    const output = sanitizeHtml(
      '<p id="clobber" style="color:red" onclick="alert(1)" data-x="1">文字</p>'
      + '<a href="https://example.com/doc" title="文档" ping="https://evil.example">链接</a>'
    );
    expect(output).not.toContain("onclick");
    expect(output).not.toContain("style=");
    expect(output).not.toContain("id=");
    expect(output).not.toContain("ping=");
    expect(output).toContain("文字");
    expect(output).toContain('href="https://example.com/doc"');
    expect(output).toContain('rel="noopener noreferrer"');
    expect(output).toContain('target="_blank"');
  });

  it("blocks executable and relative link protocols", () => {
    const vectors = [
      "javascript:alert(1)",
      "JaVaScRiPt:alert(1)",
      "java\tscript:alert(1)",
      "jav&#x09;ascript:alert(1)",
      "jav&#x0A;ascript:alert(document.cookie)",
      "javascript&colon;alert(1)",
      "data:text/html,<script>alert(1)</script>",
      "vbscript:msgbox(1)",
      "//evil.example/x",
      "../../admin",
      "/agent/skills",
    ];
    for (const vector of vectors) {
      const output = sanitizeHtml(`<a href="${vector}">点我</a>`);
      expect(output, vector).not.toContain("href=");
      expect(output, vector).toContain("点我");
      expectHostileMarkupAbsent(output);
    }
  });

  it("allows only http(s) images and hardens them", () => {
    expect(sanitizeHtml('<img src="https://example.com/a.png" alt="图" onerror="alert(1)">')).toBe(
      '<img src="https://example.com/a.png" alt="图" loading="lazy" referrerpolicy="no-referrer">',
    );
    for (const source of ["javascript:alert(1)", "data:image/svg+xml,<svg onload=alert(1)>", "/static/x.png", "//evil.example/pixel"]) {
      expect(sanitizeHtml(`<img src="${source}">`), source).toBe("");
    }
  });

  it("unwraps unknown containers and escapes text so markup cannot re-emerge", () => {
    const output = sanitizeHtml(
      '<section><article>正文</article></section><form action="https://evil.example"><input value="x">表单</form>'
      + '<template><img src=x onerror=alert(1)></template><p>&lt;img src=x onerror=alert(1)&gt;</p>',
    );
    expect(output).toContain("正文");
    expect(output).not.toContain("<section");
    expect(output).not.toContain("<form");
    expect(output).not.toContain("<input");
    expect(output).toContain("&lt;img src=x onerror=alert(1)&gt;");
    const container = document.createElement("div");
    container.innerHTML = output;
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });

  it("neutralizes mutation-xss shapes that depend on foreign content parsing", () => {
    const output = sanitizeHtml(
      '<table><math><mtext><table><mglyph><style><!--</style><img title="--&gt;&lt;img src=1 onerror=alert(1)&gt;">',
    );
    const container = document.createElement("div");
    container.innerHTML = output;
    expect(container.querySelector("script, style, iframe, svg, math, form, [onerror], [onload], [onclick]")).toBeNull();
  });

  it("restricts code classes to language-* and numeric cell attributes to digits", () => {
    const output = sanitizeHtml(
      '<p><code class="language-js evil-payload" onclick="x()">c</code></p>'
      + '<table><tr><td colspan="2" rowspan="abc" bgcolor="red">单元格</td></tr></table>',
    );
    expect(output).toContain('<code class="language-js">c</code>');
    expect(output).toContain('<td colspan="2">单元格</td>');
    expect(output).not.toContain("rowspan");
    expect(output).not.toContain("bgcolor");
    expect(output).not.toContain("evil-payload");
    expect(output).not.toContain("onclick");
  });

  it("handles empty input", () => {
    expect(sanitizeHtml("")).toBe("");
  });
});

describe("safeLinkUrl / safeImageUrl", () => {
  it("accepts absolute http(s) and mailto only", () => {
    expect(safeLinkUrl("https://a.example/x?y=1#z")).toBe("https://a.example/x?y=1#z");
    expect(safeLinkUrl("HTTP://a.example")).toBe("HTTP://a.example");
    expect(safeLinkUrl("mailto:a@b.example")).toBe("mailto:a@b.example");
    expect(safeLinkUrl("#section")).toBeNull();
    expect(safeLinkUrl("ftp://a.example")).toBeNull();
    expect(safeLinkUrl("   ")).toBeNull();
    expect(safeLinkUrl(null)).toBeNull();
  });

  it("images must be http(s)", () => {
    expect(safeImageUrl("http://a.example/x.png")).toBe("http://a.example/x.png");
    expect(safeImageUrl("mailto:a@b.example")).toBeNull();
    expect(safeImageUrl("data:image/png;base64,AAAA")).toBeNull();
  });
});
