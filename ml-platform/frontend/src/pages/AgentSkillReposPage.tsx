import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Button, Empty, Input, Modal, Popconfirm, Space, Spin, Tag, Upload, message,
} from "antd";
import {
  CloudUploadOutlined, DatabaseOutlined, DeleteOutlined, EditOutlined, FileMarkdownOutlined,
  FileOutlined, FolderOpenOutlined, PlusOutlined, ReloadOutlined,
} from "@ant-design/icons";
import AppLayout from "../components/AppLayout";
import PageHeading from "../components/PageHeading";
import { useI18n } from "../i18n";
import {
  createRepository, deleteRepository, deleteRepositoryEntry, listRepositories,
  listRepositoryCatalog, publishRepositoryEntry, renameRepository,
  type CatalogEntry, type SkillRepository,
} from "../api/agentSkills";
import {
  isJunkPath, isSkillNameValid, normalizeUploadItems, uploadItemsFromFiles,
  type UploadItem,
} from "../utils/agentSkillFiles";

/** 智能体中心→技能仓库（/agent/skill-repos，2026-12-15 四期）：自建技能仓库的
 *  独立管理页——建仓、把本地技能包发布进目录、目录条目与仓库删除；内置仓库
 *  （2026K-04 工业技能库）只读展示。仓库是货架、已安装技能是拷贝：删仓库/条目
 *  均不影响已安装技能。安装走「已安装技能 → 从仓库注册」。 */

const STYLES = `
.skill-repos-toolbar { display: flex; align-items: center; gap: 18px; margin: 0 0 14px; }
.skill-repos-stats { display: flex; gap: 18px; color: var(--v2-sub); font-size: 13px; white-space: nowrap; }
.skill-repos-stats b { color: var(--v2-txt); margin-left: 4px; }
.skill-repos-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(560px, 1fr)); gap: 14px; }
.skill-repo-card {
  border: 1px solid var(--v2-line); border-radius: 12px; background: var(--v2-panel);
  padding: 14px 16px; transition: border-color .15s, background .15s; min-width: 0;
}
.skill-repo-card:hover { border-color: var(--v2-blue); }
.skill-repo-head { display: flex; align-items: flex-start; gap: 10px; min-width: 0; }
.skill-repo-icon {
  width: 30px; height: 30px; border-radius: 9px; flex-shrink: 0; font-size: 15px;
  display: inline-flex; align-items: center; justify-content: center;
}
.skill-repo-icon.is-builtin { background: rgba(150, 110, 220, .16); color: #b39ddb; }
.skill-repo-icon.is-custom { background: rgba(64, 150, 238, .16); color: #6cb6ff; }
.skill-repo-titles { flex: 1; min-width: 0; }
.skill-repo-title-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
.skill-repo-name { font-weight: 600; color: var(--v2-txt); font-size: 14.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-repo-sub { color: var(--v2-dim); font-size: 12px; margin-top: 2px; }
.skill-repo-desc {
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
  color: var(--v2-sub); font-size: 12.5px; line-height: 17px; margin-top: 8px;
}
.skill-repo-actions { display: flex; align-items: center; gap: 6px; flex-shrink: 0; flex-wrap: wrap; justify-content: flex-end; }
.skill-repo-stats { display: flex; align-items: center; gap: 14px; margin-top: 10px; padding-top: 10px; border-top: 1px solid var(--v2-line); color: var(--v2-sub); font-size: 12.5px; flex-wrap: wrap; }
.skill-repo-stats b { color: var(--v2-txt); margin-left: 4px; }
.skill-repo-catalog {
  margin-top: 12px; border: 1px solid var(--v2-line); border-radius: 10px;
  background: var(--v2-hover, rgba(128, 150, 185, .06)); padding: 8px;
  display: flex; flex-direction: column; gap: 6px; max-height: 420px; overflow-y: auto;
  scrollbar-width: thin; scrollbar-color: rgba(128, 150, 185, .5) transparent;
}
.skill-repo-entry {
  display: flex; align-items: center; gap: 10px; padding: 8px 10px; border-radius: 8px;
  border: 1px solid transparent; color: var(--v2-txt); transition: background .15s;
}
.skill-repo-entry:hover { background: var(--v2-hover); border-color: var(--v2-line); }
.skill-repo-entry > .anticon { color: var(--v2-blue); font-size: 15px; flex-shrink: 0; }
.skill-repo-entry-main { flex: 1; min-width: 0; }
.skill-repo-entry-title { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
.skill-repo-entry-title b { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-repo-entry-desc { color: var(--v2-sub); font-size: 12px; margin-top: 2px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-repo-catalog-empty {
  border: 1px dashed var(--v2-line); border-radius: 8px; padding: 14px; text-align: center;
  color: var(--v2-dim); font-size: 12.5px;
}
.skill-repos-form { display: flex; flex-direction: column; gap: 14px; padding-top: 4px; }
.skill-repos-form label { font-size: 12.5px; margin-bottom: 6px; display: block; }
.skill-repos-staged {
  border: 1px dashed var(--v2-line); border-radius: 8px; padding: 8px 10px; min-height: 64px;
  max-height: 200px; overflow-y: auto;
}
.skill-repos-staged-row { display: flex; align-items: center; gap: 8px; font-size: 12.5px; padding: 2px 0; color: var(--v2-txt); }
.skill-repos-staged-row .anticon { color: var(--v2-blue); flex-shrink: 0; }
.skill-repos-staged-row span.path { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.skill-repos-staged-row .anticon-delete { color: var(--v2-dim); cursor: pointer; }
.skill-repos-staged-row .anticon-delete:hover { color: #ff6b6b; }
.skill-repos-hint-error { color: #ff6b6b; font-size: 12px; }
`;

export default function AgentSkillReposPage() {
  const { lang } = useI18n();
  const zh = lang === "zh";
  const isAdmin = localStorage.getItem("role") === "admin";

  const copy = zh ? {
    desc: "管理自建技能仓库：建仓、把本地技能包发布进目录、按需删除；安装走「已安装技能 → 从仓库注册」。",
    refresh: "刷新", newRepo: "新建仓库", builtin: "内置", custom: "自建",
    catalogTitle: "目录条目", catalogEmpty: "目录为空——点「发布技能」把本地技能包放进来。",
    expand: "展开目录", collapse: "收起目录",
    publishSkill: "发布技能", deleteRepo: "删除仓库",
    rename: "重命名", renameTitle: "重命名仓库",
    renameNameLabel: "仓库名称（唯一；内置保留名除外）",
    renamed: "已重命名",
    repoDeleteConfirm: "删除该仓库及其全部目录条目？已安装的技能不受影响。",
    repoDeleted: "仓库已删除",
    entryDelete: "删除", entryDeleteConfirm: "从仓库目录移除该条目？已安装的技能不受影响。",
    entryDeleted: "条目已从目录移除",
    newRepoTitle: "新建技能仓库", repoNameLabel: "仓库名称（唯一）",
    repoNamePlaceholder: "2026-工业智能体", repoDescLabel: "仓库描述",
    repoProviderLabel: "提供方", createOk: "创建", repoCreated: "仓库已创建",
    publishTitle: "发布技能到仓库", publishRepoLabel: "目标仓库",
    publishTarget: "技能名（须与 SKILL.md 的 name 一致或为其命名）",
    publishDescLabel: "摘要（可留空，以 frontmatter 为准）",
    chooseFolder: "选择文件夹", chooseFiles: "选择文件", stagedEmpty: "尚未选择文件",
    publishSubmit: "发布", publishNeedMd: "技能包必须包含 SKILL.md（包一层文件夹也可以，会自动剥离）",
    publishOk: (name: string, version: string) => `已发布 ${name} ${version}`,
    publishReplaced: (name: string, version: string) => `已更新 ${name} → ${version}（覆盖同名条目）`,
    skipped: (count: number) => `已跳过 ${count} 个文件（二进制、超限或系统杂项）`,
    nothingToUpload: "没有可上传的文件", cancel: "取 消",
    installed: "已安装",
  } : {
    desc: "Manage custom skill repositories: create, publish local packages into the catalog, and remove entries or repositories. Install via Installed Skills → Register from repository.",
    refresh: "Refresh", newRepo: "New repository", builtin: "Built-in", custom: "Custom",
    catalogTitle: "Catalog", catalogEmpty: "Empty catalog — use Publish to add a local skill package.",
    expand: "Show catalog", collapse: "Hide catalog",
    publishSkill: "Publish skill", deleteRepo: "Delete repository",
    rename: "Rename", renameTitle: "Rename repository",
    renameNameLabel: "Repository name (unique; built-in names reserved)",
    renamed: "Renamed",
    repoDeleteConfirm: "Delete this repository and all its catalog entries? Installed skills are unaffected.",
    repoDeleted: "Repository deleted",
    entryDelete: "Remove", entryDeleteConfirm: "Remove this entry from the catalog? Installed skills are unaffected.",
    entryDeleted: "Entry removed from the catalog",
    newRepoTitle: "New skill repository", repoNameLabel: "Repository name (unique)",
    repoNamePlaceholder: "2026-industrial-agents", repoDescLabel: "Description",
    repoProviderLabel: "Provider", createOk: "Create", repoCreated: "Repository created",
    publishTitle: "Publish skill to repository", publishRepoLabel: "Target repository",
    publishTarget: "Skill name (matching the SKILL.md name, or naming the package)",
    publishDescLabel: "Description (optional; frontmatter wins)",
    chooseFolder: "Pick folder", chooseFiles: "Pick files", stagedEmpty: "No files selected",
    publishSubmit: "Publish", publishNeedMd: "The package must contain SKILL.md (a single wrapping folder is fine)",
    publishOk: (name: string, version: string) => `Published ${name} ${version}`,
    publishReplaced: (name: string, version: string) => `Updated ${name} → ${version} (replaced the existing entry)`,
    skipped: (count: number) => `Skipped ${count} file(s) (binary, oversize or system junk)`,
    nothingToUpload: "No files to upload", cancel: "Cancel",
    installed: "Installed",
  };

  const [repos, setRepos] = useState<SkillRepository[]>([]);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [repoBusy, setRepoBusy] = useState(false);
  // 建仓弹窗
  const [createOpen, setCreateOpen] = useState(false);
  const [repoFormName, setRepoFormName] = useState("");
  const [repoFormDesc, setRepoFormDesc] = useState("");
  const [repoFormProvider, setRepoFormProvider] = useState("");
  const [createBusy, setCreateBusy] = useState(false);
  // 发布弹窗（绑定单个自建仓库）
  const [publishRepo, setPublishRepo] = useState<SkillRepository | null>(null);
  const [publishName, setPublishName] = useState("");
  const [publishNameTouched, setPublishNameTouched] = useState(false);
  const [publishDesc, setPublishDesc] = useState("");
  const [publishItems, setPublishItems] = useState<UploadItem[]>([]);
  const [publishBusy, setPublishBusy] = useState(false);
  // 重命名弹窗（2026-12-16）：仅自建仓库；名称/描述/提供方一并可改
  const [renameOpen, setRenameOpen] = useState(false);
  const [renameRepo, setRenameRepo] = useState<SkillRepository | null>(null);
  const [renameName, setRenameName] = useState("");
  const [renameDesc, setRenameDesc] = useState("");
  const [renameProvider, setRenameProvider] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setRepos(await listRepositories());
    } catch {
      setRepos([]);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const loadCatalog = useCallback(async (repoId: string) => {
    setCatalogLoading(true);
    try {
      setCatalog(await listRepositoryCatalog(repoId));
    } catch {
      setCatalog([]);
    } finally {
      setCatalogLoading(false);
    }
  }, []);

  const toggleExpand = async (repo: SkillRepository) => {
    if (expandedId === repo.id) { setExpandedId(null); return; }
    setExpandedId(repo.id);
    await loadCatalog(repo.id);
  };

  const submitCreateRepo = async () => {
    const name = repoFormName.trim();
    if (!name) return;
    setCreateBusy(true);
    try {
      const repo = await createRepository({ name, description: repoFormDesc.trim(), provider: repoFormProvider.trim() });
      message.success(`${copy.repoCreated}：${repo.name}`);
      setCreateOpen(false);
      setRepoFormName(""); setRepoFormDesc(""); setRepoFormProvider("");
      await load();
    } catch (error) {
      message.error(String((error as Error).message || error).slice(0, 200));
    } finally {
      setCreateBusy(false);
    }
  };

  const openRename = (repo: SkillRepository) => {
    setRenameRepo(repo);
    setRenameName(repo.name);
    setRenameDesc(repo.description);
    setRenameProvider(repo.provider);
    setRenameOpen(true);
  };

  const submitRename = async () => {
    if (!renameRepo || !renameName.trim()) return;
    setRenameBusy(true);
    try {
      const renamed = await renameRepository(renameRepo.id, {
        name: renameName.trim(),
        description: renameDesc.trim(),
        provider: renameProvider.trim(),
      });
      message.success(`${zh ? "已重命名" : "Renamed"}：${renamed.name}`);
      setRenameOpen(false);
      if (expandedId === renameRepo.id) await loadCatalog(renameRepo.id);
      await load();
    } catch (error) {
      message.error(String((error as Error).message || error).slice(0, 200));
    } finally {
      setRenameBusy(false);
    }
  };

  const submitDeleteRepo = async (repo: SkillRepository) => {
    setRepoBusy(true);
    try {
      await deleteRepository(repo.id);
      message.success(copy.repoDeleted);
      if (expandedId === repo.id) { setExpandedId(null); setCatalog([]); }
      await load();
    } catch (error) {
      message.error(String((error as Error).message || error).slice(0, 200));
    } finally {
      setRepoBusy(false);
    }
  };

  const submitDeleteEntry = async (repoId: string, name: string) => {
    setRepoBusy(true);
    try {
      await deleteRepositoryEntry(repoId, name);
      message.success(copy.entryDeleted);
      await loadCatalog(repoId);
      await load();
    } catch (error) {
      message.error(String((error as Error).message || error).slice(0, 200));
    } finally {
      setRepoBusy(false);
    }
  };

  // 发布弹窗：暂存归一（与已安装技能页同一套工具函数与规则）
  const staged = useMemo(() => normalizeUploadItems(publishItems), [publishItems]);
  const stagedPath = (original: string) => (staged.wrapper ? original.slice(staged.wrapper.length + 1) : original);
  const hasSkillMd = staged.items.some((item) => item.path === "SKILL.md");
  useEffect(() => {
    if (publishRepo && !publishNameTouched && !publishName.trim() && staged.wrapper) setPublishName(staged.wrapper);
  }, [staged.wrapper, publishRepo, publishNameTouched, publishName]);

  const stageFiles = (files: File[]) => {
    const incoming = uploadItemsFromFiles(files).filter((item) => !isJunkPath(item.path));
    if (!incoming.length) { message.info(copy.nothingToUpload); return; }
    const paths = new Set(incoming.map((item) => item.path));
    setPublishItems((prev) => [...prev.filter((item) => !paths.has(item.path)), ...incoming]);
  };

  const openPublish = (repo: SkillRepository) => {
    setPublishRepo(repo);
    setPublishName(""); setPublishNameTouched(false); setPublishDesc(""); setPublishItems([]);
  };

  const submitPublish = async () => {
    if (!publishRepo || !publishName.trim() || staged.items.length === 0) return;
    setPublishBusy(true);
    try {
      const result = await publishRepositoryEntry(publishRepo.id, publishName.trim(), publishDesc.trim(), staged.items);
      if (result.skipped.length > 0) message.warning(copy.skipped(result.skipped.length));
      if (result.replaced) message.success(copy.publishReplaced(result.name, result.version));
      else message.success(copy.publishOk(result.name, result.version));
      setPublishRepo(null);
      setPublishItems([]); setPublishName(""); setPublishDesc(""); setPublishNameTouched(false);
      await load();
      if (expandedId === publishRepo.id) await loadCatalog(publishRepo.id);
    } catch (error) {
      message.error(String((error as Error).message || error).slice(0, 200));
    } finally {
      setPublishBusy(false);
    }
  };

  const totalEntries = repos.reduce((sum, repo) => sum + repo.catalog_size, 0);
  const customCount = repos.filter((repo) => !repo.is_builtin).length;

  return (
    <AppLayout>
      <PageHeading
        section="agent"
        navKey="agent_skill_repos"
        desc={copy.desc}
        actions={(
          <Space wrap>
            <Button icon={<ReloadOutlined />} onClick={() => void load()}>{copy.refresh}</Button>
            {isAdmin && (
              <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)} data-testid="skill-repos-new">
                {copy.newRepo}
              </Button>
            )}
          </Space>
        )}
      />
      <style>{STYLES}</style>
      <div className="skill-repos-toolbar">
        <span className="skill-repos-stats">
          {`${zh ? "仓库" : "Repositories"}`}
          <b data-testid="skill-repos-stat-repos">{repos.length}</b>
          {`${zh ? "目录条目" : "Catalog entries"}`}
          <b data-testid="skill-repos-stat-entries">{totalEntries}</b>
          {`${zh ? "自建" : "Custom"}`}
          <b data-testid="skill-repos-stat-custom">{customCount}</b>
        </span>
      </div>
      <Spin spinning={loading}>
        <div className="skill-repos-grid">
          {repos.map((repo) => (
            <div key={repo.id} className="skill-repo-card" data-testid={`skill-repo-card-${repo.name}`}>
              <div className="skill-repo-head">
                <span className={`skill-repo-icon ${repo.is_builtin ? "is-builtin" : "is-custom"}`}>
                  <DatabaseOutlined />
                </span>
                <div className="skill-repo-titles">
                  <div className="skill-repo-title-row">
                    <span className="skill-repo-name">{repo.name}</span>
                    <Tag color={repo.is_builtin ? "purple" : "blue"} style={{ marginInlineEnd: 0 }}>
                      {repo.is_builtin ? copy.builtin : copy.custom}
                    </Tag>
                  </div>
                  <div className="skill-repo-sub">
                    {repo.provider || (zh ? "未标注提供方" : "No provider")}
                    {` · ${zh ? "目录" : "Catalog"} ${repo.catalog_size}`}
                  </div>
                </div>
                <div className="skill-repo-actions">
                  <Button size="small" onClick={() => void toggleExpand(repo)}>
                    {expandedId === repo.id ? copy.collapse : copy.expand}
                  </Button>
                  {isAdmin && !repo.is_builtin && (
                    <>
                      <Button size="small" icon={<EditOutlined />} onClick={() => openRename(repo)} data-testid={`skill-repo-rename-${repo.name}`}>
                        {copy.rename}
                      </Button>
                      <Button size="small" type="primary" icon={<CloudUploadOutlined />} onClick={() => openPublish(repo)} data-testid={`skill-repo-publish-${repo.name}`}>
                        {copy.publishSkill}
                      </Button>
                      <Popconfirm
                        title={copy.repoDeleteConfirm}
                        okText={copy.deleteRepo}
                        cancelText={copy.cancel}
                        onConfirm={() => void submitDeleteRepo(repo)}
                      >
                        <Button size="small" danger icon={<DeleteOutlined />} loading={repoBusy} data-testid={`skill-repo-delete-${repo.name}`}>
                          {copy.deleteRepo}
                        </Button>
                      </Popconfirm>
                    </>
                  )}
                </div>
              </div>
              {repo.description ? <div className="skill-repo-desc" title={repo.description}>{repo.description}</div> : null}
              <div className="skill-repo-stats">
                <span>{copy.catalogTitle}<b>{repo.catalog_size}</b></span>
                {expandedId === repo.id && !repo.is_builtin && isAdmin ? (
                  <span style={{ color: "var(--v2-dim)" }}>{zh ? "点「发布技能」上架本地技能包" : "Use Publish to add local packages"}</span>
                ) : null}
              </div>
              {expandedId === repo.id ? (
                <div className="skill-repo-catalog" data-testid={`skill-repo-catalog-${repo.name}`}>
                  {catalogLoading ? (
                    <div className="skill-repos-hint-error" style={{ color: "var(--v2-sub)" }}>{`${zh ? "加载中" : "Loading"}…`}</div>
                  ) : catalog.map((entry) => (
                    <div key={entry.name} className="skill-repo-entry" data-testid={`skill-repo-entry-${entry.name}`}>
                      <FileMarkdownOutlined />
                      <div className="skill-repo-entry-main">
                        <div className="skill-repo-entry-title">
                          <b>{entry.name}</b>
                          <Tag style={{ marginInlineEnd: 0 }}>{entry.version}</Tag>
                          {entry.safety_level ? <Tag style={{ marginInlineEnd: 0 }}>{entry.safety_level}</Tag> : null}
                          {entry.installed ? <Tag color="success" style={{ marginInlineEnd: 0 }}>{copy.installed}</Tag> : null}
                        </div>
                        <div className="skill-repo-entry-desc" title={entry.description}>{entry.description}</div>
                      </div>
                      {isAdmin && !repo.is_builtin && (
                        <Popconfirm
                          title={copy.entryDeleteConfirm}
                          okText={copy.entryDelete}
                          cancelText={copy.cancel}
                          onConfirm={() => void submitDeleteEntry(repo.id, entry.name)}
                        >
                          <Button size="small" icon={<DeleteOutlined />} loading={repoBusy} data-testid={`skill-repo-entry-del-${entry.name}`}>
                            {copy.entryDelete}
                          </Button>
                        </Popconfirm>
                      )}
                    </div>
                  ))}
                  {!catalogLoading && catalog.length === 0 ? <div className="skill-repo-catalog-empty">{copy.catalogEmpty}</div> : null}
                </div>
              ) : null}
            </div>
          ))}
        </div>
        {!loading && repos.length === 0 ? <Empty /> : null}
      </Spin>

      {/* 重命名仓库（2026-12-16） */}
      <Modal
        title={copy.renameTitle}
        open={renameOpen}
        onOk={() => void submitRename()}
        onCancel={() => setRenameOpen(false)}
        okText={zh ? "保存" : "Save"}
        cancelText={copy.cancel}
        okButtonProps={{ disabled: !renameName.trim(), loading: renameBusy }}
        width={480}
        destroyOnHidden
      >
        <div className="skill-repos-form">
          <div>
            <label>{copy.repoNameLabel}</label>
            <Input value={renameName} onChange={(event) => setRenameName(event.target.value)} data-testid="skill-repos-rename-name" />
          </div>
          <div>
            <label>{copy.repoDescLabel}</label>
            <Input value={renameDesc} onChange={(event) => setRenameDesc(event.target.value)} data-testid="skill-repos-rename-desc" />
          </div>
          <div>
            <label>{copy.repoProviderLabel}</label>
            <Input value={renameProvider} onChange={(event) => setRenameProvider(event.target.value)} data-testid="skill-repos-rename-provider" />
          </div>
        </div>
      </Modal>

      {/* 新建仓库 */}
      <Modal
        title={copy.newRepoTitle}
        open={createOpen}
        onOk={() => void submitCreateRepo()}
        onCancel={() => setCreateOpen(false)}
        okText={copy.createOk}
        cancelText={copy.cancel}
        okButtonProps={{ disabled: !repoFormName.trim(), loading: createBusy }}
        width={480}
        destroyOnHidden
      >
        <div className="skill-repos-form">
          <div>
            <label>{copy.repoNameLabel}</label>
            <Input value={repoFormName} onChange={(event) => setRepoFormName(event.target.value)} placeholder={copy.repoNamePlaceholder} data-testid="skill-repos-repo-name" />
          </div>
          <div>
            <label>{copy.repoDescLabel}</label>
            <Input value={repoFormDesc} onChange={(event) => setRepoFormDesc(event.target.value)} data-testid="skill-repos-repo-desc" />
          </div>
          <div>
            <label>{copy.repoProviderLabel}</label>
            <Input value={repoFormProvider} onChange={(event) => setRepoFormProvider(event.target.value)} data-testid="skill-repos-repo-provider" />
          </div>
        </div>
      </Modal>

      {/* 发布技能到仓库 */}
      <Modal
        title={`${copy.publishTitle}${publishRepo ? ` · ${publishRepo.name}` : ""}`}
        open={publishRepo != null}
        onOk={() => void submitPublish()}
        onCancel={() => setPublishRepo(null)}
        okText={copy.publishSubmit}
        cancelText={copy.cancel}
        okButtonProps={{
          disabled: !isSkillNameValid(publishName.trim()) || staged.items.length === 0 || !hasSkillMd,
          loading: publishBusy,
        }}
        width={580}
        destroyOnHidden
      >
        <div className="skill-repos-form">
          <div>
            <label>{copy.publishRepoLabel}</label>
            <Input value={publishRepo?.name ?? ""} disabled data-testid="skill-repos-publish-repo" />
          </div>
          <div>
            <label>{copy.publishTarget}</label>
            <Input
              value={publishName}
              onChange={(event) => { setPublishNameTouched(true); setPublishName(event.target.value); }}
              placeholder="my-welding-checklist"
              status={publishName && !isSkillNameValid(publishName.trim()) ? "error" : undefined}
              data-testid="skill-repos-publish-name"
            />
          </div>
          <div>
            <label>{copy.publishDescLabel}</label>
            <Input value={publishDesc} onChange={(event) => setPublishDesc(event.target.value)} data-testid="skill-repos-publish-desc" />
          </div>
          <Space wrap>
            <Upload directory multiple beforeUpload={() => false} showUploadList={false}
              onChange={({ fileList }) => stageFiles(fileList.map((item) => item.originFileObj as File).filter(Boolean))}>
              <Button icon={<FolderOpenOutlined />}>{copy.chooseFolder}</Button>
            </Upload>
            <Upload multiple beforeUpload={() => false} showUploadList={false}
              onChange={({ fileList }) => stageFiles(fileList.map((item) => item.originFileObj as File).filter(Boolean))}>
              <Button icon={<FileOutlined />}>{zh ? "选择文件" : "Pick files"}</Button>
            </Upload>
          </Space>
          <div className="skill-repos-staged" data-testid="skill-repos-staged">
            {staged.items.length === 0 ? (
              <span style={{ color: "var(--v2-dim)", fontSize: 12.5 }}>{copy.stagedEmpty}</span>
            ) : staged.items.map((item) => (
              <div key={item.path} className="skill-repos-staged-row" data-testid={`skill-repos-staged-${item.path}`}>
                <FileMarkdownOutlined />
                <span className="path" title={item.path}>{item.path}</span>
                <DeleteOutlined className="anticon-delete"
                  onClick={() => setPublishItems((prev) => prev.filter((entry) => stagedPath(entry.path) !== item.path))}
                />
              </div>
            ))}
          </div>
          {!hasSkillMd ? <div className="skill-repos-hint-error">{copy.publishNeedMd}</div> : null}
        </div>
      </Modal>
    </AppLayout>
  );
}
