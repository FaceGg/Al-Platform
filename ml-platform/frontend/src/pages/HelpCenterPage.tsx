import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { App as AntApp, Button, Card, Collapse, Empty, Input, List, Space, Tag } from "antd";
import {
  ArrowLeftOutlined, DatabaseOutlined, ExperimentOutlined, FileMarkdownOutlined,
  HomeOutlined, LeftOutlined, RightOutlined, RobotOutlined, SafetyCertificateOutlined,
  SearchOutlined, SettingOutlined,
} from "@ant-design/icons";
import { marked } from "marked";
import AppLayout from "../components/AppLayout";
import V2PageFrame from "../components/V2PageFrame";
import PageHeading from "../components/PageHeading";
import { findChapterByPage, HELP_CHAPTERS } from "../content/help";
import type { HelpChapter } from "../content/help";
import { useI18n } from "../i18n";

/**
 * 帮助中心（补齐路线第一批 B1-15，顶栏全局入口）：
 * - 章节目录按平台板块分组折叠（质量管理一章多达 21 节，平铺目录过长——2026-12-16 重设计）；
 * - 全文内存检索（标题/正文子串命中，关键词高亮）；
 * - 「本页帮助」：/help?page={pathname} 打开时定位对应章节并展开其分组；
 * - 阅读面板带章节头与上一章/下一章导航；未选章节时右侧为板块瓷砖导航。
 */

// 板块分组：与侧边栏的板块口径一致；无路由前缀的智能体手册归入智能体中心。
const HELP_GROUPS: { key: string; zh: string; en: string; icon: ReactNode; tint: string }[] = [
  { key: "portal", zh: "首页门户", en: "Portal", icon: <HomeOutlined />, tint: "#6cb6ff" },
  { key: "algo", zh: "算法平台", en: "Algorithms", icon: <ExperimentOutlined />, tint: "#7ee0d0" },
  { key: "agent", zh: "智能体中心", en: "Agent center", icon: <RobotOutlined />, tint: "#f5a623" },
  { key: "quality", zh: "质量管理", en: "Quality", icon: <SafetyCertificateOutlined />, tint: "#7ad39a" },
  { key: "admin", zh: "系统管理", en: "Administration", icon: <SettingOutlined />, tint: "#b39ddb" },
];

function chapterGroupKey(chapter: HelpChapter): string {
  const prefixes = chapter.navPrefixes || [];
  // 算法平台（与侧边栏 algo 分组同一批路由：工作台/项目/数据/标注/AutoML/训练/编排/模型/画布/市场）
  if (prefixes.some((p) =>
    p.startsWith("/models") || p.startsWith("/algo") || p.startsWith("/projects") ||
    p.startsWith("/workspace") || p.startsWith("/template") || p.startsWith("/data") ||
    p.startsWith("/automl") || p.startsWith("/training") || p.startsWith("/orchestration") ||
    p.startsWith("/api-marketplace"),
  )) return "algo";
  if (prefixes.some((p) => p.startsWith("/agent") || p.startsWith("/knowledge") || p.startsWith("/chat"))) return "agent";
  if (prefixes.some((p) => p.startsWith("/quality"))) return "quality";
  if (prefixes.some((p) => p.startsWith("/admin"))) return "admin";
  if (["closed-loop-demo", "agent-oneclick-deploy", "agent-e2e"].includes(chapter.id)) return "agent";
  return "portal";
}

/** 摘要里的关键词高亮（大小写不敏感；纯 JSX 拼接，不走 HTML 注入）。 */
function highlight(text: string, query: string): ReactNode {
  const queryTrimmed = query.trim();
  if (!queryTrimmed) return text;
  const lower = text.toLowerCase();
  const needle = queryTrimmed.toLowerCase();
  const parts: ReactNode[] = [];
  let cursor = 0;
  let hit = lower.indexOf(needle);
  let key = 0;
  while (hit >= 0) {
    if (hit > cursor) parts.push(text.slice(cursor, hit));
    parts.push(<b key={`kw-${key++}`} style={{ color: "var(--v2-blue)" }}>{text.slice(hit, hit + needle.length)}</b>);
    cursor = hit + needle.length;
    hit = lower.indexOf(needle, cursor);
  }
  if (cursor < text.length) parts.push(text.slice(cursor));
  return parts;
}

export default function HelpCenterPage() {
  const { message } = AntApp.useApp();
  const { lang } = useI18n();
  const zh = lang === "zh";
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();
  const pageParam = searchParams.get("page") || "";
  const located = useMemo(() => (pageParam ? findChapterByPage(pageParam) : undefined), [pageParam]);
  const [selectedId, setSelectedId] = useState<string | null>(located?.id ?? null);
  const [keyword, setKeyword] = useState("");

  const chapters = HELP_CHAPTERS.slice().sort((left, right) => left.order - right.order);

  const groups = useMemo(() => {
    return HELP_GROUPS.map((meta) => ({
      ...meta,
      chapters: chapters.filter((chapter) => chapterGroupKey(chapter) === meta.key),
    })).filter((group) => group.chapters.length > 0);
  }, [chapters]);

  // 上一章/下一章与进度 N/32 沿**目录显示顺序**（板块分组拼回的序列），
  // 与左侧目录从上到下完全一致——不能用 order 字段全局排序（那是元数据序，
  // 与分组后的展示顺序不一致，2026-12-16 用户实测点名）。
  const displayOrder = useMemo(() => groups.flatMap((group) => group.chapters), [groups]);
  const selectedIndex = displayOrder.findIndex((chapter) => chapter.id === selectedId);
  const prevChapter = selectedIndex > 0 ? displayOrder[selectedIndex - 1] : null;
  const nextChapter = selectedIndex >= 0 && selectedIndex < displayOrder.length - 1 ? displayOrder[selectedIndex + 1] : null;

  const groupOf = (chapter: HelpChapter | null | undefined) =>
    groups.find((group) => group.chapters.some((item) => item.id === chapter?.id)) ?? null;
  // 默认只展开当前章节所在分组（目录 32 节平铺过长——折叠分组是本次重设计的核心）
  const [openGroups, setOpenGroups] = useState<string[]>(() => [groupOf(located)?.key ?? "portal"]);
  useEffect(() => {
    const key = groupOf(chapters.find((chapter) => chapter.id === selectedId))?.key;
    setOpenGroups((prev) => (key && !prev.includes(key) ? [...prev, key] : prev));
  }, [selectedId, chapters, groups]);

  const searchHits = useMemo(() => {
    const query = keyword.trim().toLowerCase();
    if (!query) return null;
    return chapters
      .map((chapter) => {
        const title = zh ? chapter.titleZh : chapter.titleEn;
        const titleHit = title.toLowerCase().includes(query);
        const bodyIndex = chapter.md.toLowerCase().indexOf(query);
        if (!titleHit && bodyIndex < 0) return null;
        const excerpt = bodyIndex >= 0
          ? chapter.md.slice(Math.max(0, bodyIndex - 40), bodyIndex + 80).replace(/\s+/g, " ")
          : title;
        return { chapter, titleHit, excerpt };
      })
      .filter((hit): hit is { chapter: HelpChapter; titleHit: boolean; excerpt: string } => hit !== null);
  }, [keyword, chapters, zh]);

  const selected = chapters.find((chapter) => chapter.id === selectedId) || located || null;
  const selectedGroup = groupOf(selected);
  const html = useMemo(
    () => (selected ? (marked.parse(selected.md, { async: false }) as string) : ""),
    [selected],
  );

  const chapterRow = (chapter: HelpChapter) => (
    <div
      key={chapter.id}
      className="help-toc-item"
      style={{
        cursor: "pointer",
        borderColor: selected?.id === chapter.id ? "var(--v2-blue)" : "transparent",
        background: selected?.id === chapter.id ? "var(--v2-hover, rgba(26,111,196,0.08))" : undefined,
      }}
      data-testid={`help-toc-item-${chapter.id}`}
      onClick={() => setSelectedId(chapter.id)}
    >
      {zh ? chapter.titleZh : chapter.titleEn}
    </div>
  );

  return (
    <AppLayout>
      <V2PageFrame section="portal" navKey="help_center" testId="v2-help-center">
        <PageHeading
          section="portal"
          navKey="help_center"
            desc={zh
            ? (located ? `本页帮助：${located.titleZh}` : "产品内帮助：章节目录、全文搜索与各页面操作指引。")
            : (located ? `Page help: ${located.titleEn}` : "In-product help: chapters, full-text search and page guides.")}
          actions={
            <Button
              icon={<ArrowLeftOutlined />}
              data-testid="back-to-portal"
              onClick={() => navigate((location.state as { from?: string } | null)?.from ?? "/")}
            >
              {zh ? "返回主平台" : "Back to portal"}
            </Button>
          }
        />
        <style>{HELP_STYLES}</style>
        <Space direction="vertical" style={{ width: "100%" }} size={16}>
          {/* 搜索横幅：输入 + 平台统计 */}
          <div className="help-hero">
            <Input
              aria-label={zh ? "搜索帮助" : "Search help"}
              allowClear
              prefix={<SearchOutlined style={{ color: "var(--v2-blue)" }} />}
              placeholder={zh ? "搜索标题与正文，例如「发布」「审计」…" : "Search titles and contents, e.g. \"publish\", \"audit\"…"}
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              data-testid="help-search"
            />
            <div className="help-hero-stats">
              <span className="help-hero-stat">
                <DatabaseOutlined style={{ color: "#6cb6ff" }} />
                {`${zh ? "章节" : "Chapters"}`}
                <b>{chapters.length}</b>
              </span>
              <span className="help-hero-stat">
                <SafetyCertificateOutlined style={{ color: "#7ad39a" }} />
                {`${zh ? "板块" : "Areas"}`}
                <b>{groups.length}</b>
              </span>
              <span className="help-hero-stat">
                <SearchOutlined style={{ color: "#f5a623" }} />
                {zh ? "标题与正文全文检索" : "Full-text search"}
              </span>
            </div>
          </div>
          {searchHits !== null ? (
            <Card size="small" className="help-search-card" title={zh ? `搜索结果 ${searchHits.length} 条` : `Search results (${searchHits.length})`}>
              {searchHits.length === 0 ? (
                <Empty description={zh ? `未命中「${keyword}」` : `No match for "${keyword}"`} />
              ) : (
                <List
                  size="small"
                  dataSource={searchHits}
                  renderItem={({ chapter, titleHit, excerpt }) => (
                    <List.Item
                      className="help-search-hit"
                      onClick={() => { setSelectedId(chapter.id); setKeyword(""); message.success(zh ? `已打开「${chapter.titleZh}」` : `Opened "${chapter.titleEn}"`); }}
                    >
                      <FileMarkdownOutlined className="help-search-hit-icon" />
                      <List.Item.Meta
                        title={(zh ? chapter.titleZh : chapter.titleEn) + (titleHit ? "" : "")}
                        description={<span style={{ color: "var(--v2-dim)" }}>…{highlight(excerpt, keyword)}…</span>}
                      />
                      <RightOutlined style={{ color: "var(--v2-dim)" }} />
                    </List.Item>
                  )}
                />
              )}
            </Card>
          ) : (
            <div style={{ display: "grid", gridTemplateColumns: "320px 1fr", gap: 16, alignItems: "start" }}>
              <Card size="small" className="help-toc-card" title={zh ? "章节目录" : "Chapters"} data-testid="help-toc">
                <Collapse
                  ghost
                  size="small"
                  className="help-toc"
                  activeKey={openGroups}
                  onChange={(keys) => setOpenGroups(Array.isArray(keys) ? keys : [keys])}
                  items={groups.map((group) => ({
                    key: group.key,
                    label: (
                      <Space size={8}>
                        <span className="help-group-icon" style={{ background: `${group.tint}22`, color: group.tint }}>{group.icon}</span>
                        <span className="help-group-name">{zh ? group.zh : group.en}</span>
                        <span className="help-group-count">{group.chapters.length}</span>
                      </Space>
                    ),
                    children: <div className="help-toc-items">{group.chapters.map(chapterRow)}</div>,
                  }))}
                />
              </Card>
              <Card size="small" className="help-reader">
                {selected ? (
                  <>
                    <div className="help-reader-head">
                      <span
                        className="help-group-icon"
                        style={{ background: `${selectedGroup?.tint ?? "#6cb6ff"}22`, color: selectedGroup?.tint ?? "#6cb6ff" }}
                      >
                        {selectedGroup?.icon ?? <FileMarkdownOutlined />}
                      </span>
                      <div className="help-reader-titles">
                        <b className="help-reader-title">{zh ? selected.titleZh : selected.titleEn}</b>
                        <span className="help-reader-sub">{selectedGroup ? (zh ? selectedGroup.zh : selectedGroup.en) : ""}</span>
                      </div>
                      <div className="help-reader-nav">
                        <Button
                          size="small"
                          icon={<LeftOutlined />}
                          disabled={!prevChapter}
                          onClick={() => prevChapter && setSelectedId(prevChapter.id)}
                        >
                          {zh ? "上一章" : "Prev"}
                        </Button>
                        <span className="help-reader-pos">{selectedIndex + 1} / {chapters.length}</span>
                        <Button
                          size="small"
                          disabled={!nextChapter}
                          onClick={() => nextChapter && setSelectedId(nextChapter.id)}
                        >
                          {zh ? "下一章" : "Next"} <RightOutlined />
                        </Button>
                      </div>
                    </div>
                    <div
                      className="help-reader-body loop-manual-md"
                      // 手册为仓库内静态内容（同仓库随版本发布），非用户输入
                      dangerouslySetInnerHTML={{ __html: html }}
                    />
                  </>
                ) : (
                  <div className="help-landing">
                    <div className="help-landing-title">{zh ? "按板块浏览帮助" : "Browse help by area"}</div>
                    <div className="help-landing-grid">
                      {groups.map((group) => (
                        <div
                          key={group.key}
                          className="help-landing-tile"
                          data-testid={`help-landing-${group.key}`}
                          onClick={() => {
                            setSelectedId(group.chapters[0]?.id ?? null);
                            setOpenGroups((prev) => (prev.includes(group.key) ? prev : [...prev, group.key]));
                          }}
                        >
                          <span className="help-group-icon" style={{ background: `${group.tint}22`, color: group.tint }}>{group.icon}</span>
                          <b>{zh ? group.zh : group.en}</b>
                          <span className="help-landing-count">{`${group.chapters.length} ${zh ? "章" : "chapters"}`}</span>
                        </div>
                      ))}
                    </div>
                    <div className="help-landing-hint">
                      {zh
                        ? "点击板块进入章节；或用上方搜索框全文检索。从任意页面点顶栏「帮助」直达本页帮助。"
                        : "Pick an area; or search above. On any page, the topbar Help button opens this page help."}
                    </div>
                  </div>
                )}
              </Card>
            </div>
          )}
        </Space>
      </V2PageFrame>
    </AppLayout>
  );
}

const HELP_STYLES = `
.help-hero { display: flex; gap: 16px; align-items: center; }
.help-hero .ant-input-affix-wrapper { border-radius: 10px; }
.help-hero-stats { display: flex; gap: 18px; flex-shrink: 0; color: var(--v2-sub); font-size: 12.5px; white-space: nowrap; }
.help-hero-stat { display: inline-flex; align-items: center; gap: 6px; }
.help-hero-stat b { color: var(--v2-txt); margin-left: 2px; }
.help-toc-card .ant-card-head { border-bottom: 1px solid var(--v2-line); min-height: 40px; }
.help-toc { max-height: 66vh; overflow-y: auto; scrollbar-width: thin; scrollbar-color: rgba(128,150,185,.5) transparent; }
.help-group-icon {
  width: 26px; height: 26px; border-radius: 8px; font-size: 13px; flex-shrink: 0;
  display: inline-flex; align-items: center; justify-content: center;
}
.help-group-name { color: var(--v2-txt); font-weight: 600; }
.help-group-count {
  margin-left: auto; font-size: 11.5px; color: var(--v2-dim);
  border: 1px solid var(--v2-line); border-radius: 999px; padding: 0 8px; line-height: 18px;
}
.help-toc-items { display: flex; flex-direction: column; gap: 2px; }
.help-toc-item {
  padding: 6px 10px 6px 12px; border-radius: 8px; border: 1px solid transparent;
  border-left: 3px solid transparent; color: var(--v2-sub); font-size: 13px;
  transition: background .15s, border-color .15s, color .15s;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.help-toc-item:hover { background: var(--v2-hover); color: var(--v2-txt); }
.help-toc .ant-collapse-header { padding: 8px 0 !important; color: var(--v2-txt); }
.help-toc .ant-collapse-content-box { padding: 4px 0 8px !important; }
.help-search-card .help-search-hit { cursor: pointer; border-radius: 8px; padding-inline: 10px; }
.help-search-card .help-search-hit:hover { background: var(--v2-hover); }
.help-search-hit-icon { color: var(--v2-blue); font-size: 15px; margin-inline-end: 4px; }
.help-reader .help-reader-head {
  display: flex; align-items: center; gap: 10px; padding-bottom: 12px; margin-bottom: 14px;
  border-bottom: 1px solid var(--v2-line); flex-wrap: wrap;
}
.help-reader-titles { flex: 1; min-width: 160px; }
.help-reader-title { color: var(--v2-txt); font-size: 15px; font-weight: 600; }
.help-reader-sub { display: block; color: var(--v2-dim); font-size: 12px; margin-top: 2px; }
.help-reader-nav { display: flex; align-items: center; gap: 8px; }
.help-reader-pos { color: var(--v2-dim); font-size: 12px; min-width: 56px; text-align: center; }
.help-reader-body { max-height: 66vh; overflow-y: auto; line-height: 1.75; font-size: 13.5px;
  scrollbar-width: thin; scrollbar-color: rgba(128,150,185,.5) transparent; }
.help-landing { padding: 8px 4px 4px; }
.help-landing-title { color: var(--v2-sub); font-size: 13px; margin-bottom: 12px; }
.help-landing-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
.help-landing-tile {
  border: 1px solid var(--v2-line); border-radius: 12px; padding: 16px 12px; cursor: pointer;
  display: flex; flex-direction: column; align-items: flex-start; gap: 8px;
  transition: border-color .15s, background .15s, transform .15s;
}
.help-landing-tile:hover { border-color: var(--v2-blue); background: var(--v2-hover); transform: translateY(-1px); }
.help-landing-tile b { color: var(--v2-txt); font-size: 13.5px; }
.help-landing-tile .help-group-icon { width: 32px; height: 32px; font-size: 15px; }
.help-landing-count { color: var(--v2-dim); font-size: 12px; }
.help-landing-hint { color: var(--v2-dim); font-size: 12.5px; margin-top: 14px; }
`;
