# -*- coding: utf-8 -*-
"""已安装技能运行时接入（2026-12-15）单元级测试。

覆盖实施计划 §6 步骤 1 的验收点：
- 解析搬移回归：``app.api.agent_skills`` 与 ``app.services.agent.skill_document``
  是同一组函数（API 兼容别名），解析行为不变；
- 依赖补齐：``resolve_selected_skills`` 沿 frontmatter dependencies 自动补齐、
  被依赖者排前、缺失/停用/超限记入说明；
- 排序阈值：``rank_skills`` 名称/标签/分类权重高于描述、常见词降权、
  低于阈值不推荐；
- 预算截断：``build_skill_context`` 单技能/合计预算、落档 sha256/chars/
  truncated/references/source、超合计预算的技能记 skipped；
- 脚本不入块：``scripts/`` 永不进入注入文本（范围假设 A3）；
- 使用统计：``mark_skills_used`` 递增 use_count 并写 last_used_at。
"""
import unittest
import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.api.agent_skills as skills_api
from app.database import Base
from app.models.agent_skill import AgentSkill
from app.models.user import User
from app.services.agent.skill_document import (
    dependency_names,
    frontmatter_metadata,
    parse_frontmatter,
)
from app.services.agent.skill_runtime import (
    BUDGETS,
    MAX_SKILL_IDS,
    RECOMMEND_MIN_SCORE,
    SkillSelectionError,
    build_selected_skill_context,
    build_skill_context,
    format_skill_block,
    load_selected_skills,
    mark_skills_used,
    rank_skills,
    resolve_selected_skills,
    skills_by_ids_lenient,
)


def _skill_md(name: str, deps: list[str] | None = None, body: str = "") -> str:
    lines = ["---", f"name: {name}", f"description: {name} 技能", "version: v1.0.0"]
    if deps:
        lines.append("dependencies:")
        for dep in deps:
            lines.append(f"  - {dep}")
    lines.append("---")
    return "\n".join(lines) + "\n\n" + (body or f"# {name}\n\n方法正文。\n")


class SkillRuntimeCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, expire_on_commit=False)
        cls.db = cls.Session()

    @classmethod
    def tearDownClass(cls):
        cls.db.close()
        cls.engine.dispose()

    def setUp(self):
        self.db.rollback()
        self.db.expire_all()
        suffix = uuid.uuid4().hex[:6]

        def make(name, *, enabled=True, deps=None, files=None, skill_md=None,
                 category="通用", tags=None, description=""):
            skill = AgentSkill(
                name=f"{name}-{suffix}",
                description=description or f"{name} 技能",
                version="v1.0.0",
                category=category,
                tags=tags or [],
                enabled=enabled,
                skill_md=skill_md if skill_md is not None else _skill_md(name, deps),
                files=dict(files or {}),
            )
            self.db.add(skill)
            return skill

        self._make = make
        self._suffix = suffix
        self._created: list[AgentSkill] = []

    def tearDown(self):
        for skill in self._created:
            skill = self.db.merge(skill)
            self.db.delete(skill)
        self.db.commit()

    def _flush(self, *skills: AgentSkill) -> list[AgentSkill]:
        for skill in skills:
            self._created.append(skill)
        self.db.commit()
        for skill in skills:
            self.db.refresh(skill)
        return list(skills)

    # ------------------------------------------------------------- 搬移回归
    def test_api_module_reexports_same_functions(self):
        """API 兼容别名：搬移后 app.api.agent_skills 仍是同一组函数对象。"""
        self.assertIs(skills_api.parse_frontmatter, parse_frontmatter)
        self.assertIs(skills_api.dependency_names, dependency_names)
        self.assertIs(skills_api.frontmatter_metadata, frontmatter_metadata)

    def test_parse_frontmatter_behavior_unchanged(self):
        meta, body = parse_frontmatter(_skill_md("demo-x", deps=["dep-y"]) + "正文内容")
        self.assertEqual(meta["name"], "demo-x")
        self.assertEqual(dependency_names(_skill_md("demo-x", deps=["dep-y"])), ["dep-y"])
        # inline list 与逗号串形态
        self.assertEqual(
            dependency_names("---\nname: x\ndependencies: [a, b]\n---\n"),
            ["a", "b"],
        )
        self.assertEqual(
            dependency_names("---\nname: x\ndependencies: a, b\n---\n"),
            ["a", "b"],
        )
        meta_data = frontmatter_metadata(_skill_md("demo-x"))
        self.assertEqual(meta_data["description"], "demo-x 技能")

    # ------------------------------------------------------------- 依赖补齐
    def test_resolve_auto_fills_dependencies_dependents_last(self):
        base = self._flush(self._make("dep-base"))[0]
        child = self._flush(self._make("dep-child", deps=[base.name]))[0]
        result = resolve_selected_skills(self.db, [str(child.id)])
        names = [skill.name for skill, _source in result["skills"]]
        self.assertEqual(names, [base.name, child.name])  # 被依赖者排前
        sources = {skill.name: source for skill, source in result["skills"]}
        self.assertEqual(sources[base.name], "dependency")
        self.assertEqual(sources[child.name], "selected")
        self.assertEqual(result["missing"], [])
        self.assertEqual(result["disabled"], [])

    def test_resolve_missing_and_disabled_go_to_notes(self):
        base = self._flush(self._make("res-base"))[0]
        off = self._flush(self._make("res-off", enabled=False))[0]
        bogus = str(uuid.uuid4())
        result = resolve_selected_skills(self.db, [str(base.id), str(off.id), bogus])
        names = [skill.name for skill, _source in result["skills"]]
        self.assertEqual(names, [base.name])
        self.assertIn(bogus, result["missing"])
        self.assertIn(off.name, result["disabled"])
        self.assertTrue(any("已停用" in note for note in result["notes"]))

    def test_resolve_dependency_closure_respects_cap(self):
        """链式依赖 a→b→c→d→e→f：选 f 时闭包 6 个 > 上限 5，保用户点选。"""
        chain = self._flush(
            self._make("chain-a"),
            self._make("chain-b", deps=[f"chain-a-{self._suffix}"]),
            self._make("chain-c", deps=[f"chain-b-{self._suffix}"]),
            self._make("chain-d", deps=[f"chain-c-{self._suffix}"]),
            self._make("chain-e", deps=[f"chain-d-{self._suffix}"]),
            self._make("chain-f", deps=[f"chain-e-{self._suffix}"]),
        )
        tail = chain[-1]
        result = resolve_selected_skills(self.db, [str(tail.id)])
        skills = result["skills"]
        self.assertEqual(len(skills), MAX_SKILL_IDS)
        # 用户点选的 tail 必在；被依赖者排前；截断记入 notes 与 warnings
        self.assertEqual(skills[-1][0].id, tail.id)
        self.assertTrue(any("超出" in note for note in result["notes"]))
        self.assertTrue(any("超出" in warning for warning in result["warnings"]))

    def test_resolve_selected_that_is_also_dependency_stays_selected(self):
        """手选 [child, base]：base 先被当作 child 的依赖访问，也必须标 selected（复审 C3）。"""
        base = self._flush(self._make("sel-base"))[0]
        child = self._flush(self._make("sel-child", deps=[base.name]))[0]
        result = resolve_selected_skills(self.db, [str(child.id), str(base.id)])
        names = [skill.name for skill, _source in result["skills"]]
        self.assertEqual(names, [base.name, child.name])  # 顺序不变：被依赖者仍排前
        sources = {skill.name: source for skill, source in result["skills"]}
        self.assertEqual(sources[base.name], "selected")
        self.assertEqual(sources[child.name], "selected")
        # 只选 child 时 base 仍是依赖补齐
        only_child = resolve_selected_skills(self.db, [str(child.id)])
        self.assertEqual(
            {skill.name: source for skill, source in only_child["skills"]}[base.name],
            "dependency",
        )

    def test_resolve_warnings_only_carry_what_user_must_see(self):
        """warnings = 依赖未安装、超限截断这类「少注入了什么」的说明；
        未找到/已停用另有 missing/disabled 结构化列表，不重复进 warnings（复审 C5）。"""
        orphan = self._flush(self._make("warn-orphan", deps=["not-installed-dependency"]))[0]
        off = self._flush(self._make("warn-off", enabled=False))[0]
        extra_ids = [str(uuid.uuid4()) for _ in range(4)]  # 连同上面两个共 6 个 > 上限
        result = resolve_selected_skills(
            self.db, [str(orphan.id), str(off.id), *extra_ids]
        )
        self.assertEqual([skill.name for skill, _source in result["skills"]], [orphan.name])
        self.assertEqual(result["disabled"], [off.name])
        self.assertTrue(
            any("not-installed-dependency" in warning for warning in result["warnings"])
        )
        self.assertTrue(any("超过" in warning for warning in result["warnings"]))
        # 「已停用」的说明只出现在 notes，不重复进 warnings
        self.assertFalse(any("已停用的技能" in warning for warning in result["warnings"]))
        self.assertTrue(any("已停用" in note for note in result["notes"]))

    # ------------------------------------------------------------- 排序阈值
    def test_rank_skills_weights_and_threshold(self):
        target = self._flush(
            self._make("tightening", category="工艺", tags=["拧紧", "扭矩"],
                       description="拧紧质量分析方法"),
            # 仅描述弱命中一个词（权重 1）→ 也过阈值但分数低
            self._make("other", category="通用", tags=[], description="拧紧之外的一般描述"),
        )
        ranked = rank_skills([item for item in target], "拧紧 扭矩 工艺")
        self.assertEqual(len(ranked), 2)
        names = [skill.name for skill, _score, _matched in ranked]
        self.assertEqual(names[0], target[0].name)  # 名称/标签/分类多重命中排前
        score_map = {skill.name: score for skill, score, _m in ranked}
        self.assertGreater(score_map[target[0].name], score_map[target[1].name])
        # 纯常见词不推荐（全部低于阈值）
        self.assertEqual(rank_skills([item for item in target], "的 和 与"), [])

    def test_rank_threshold_constant_is_positive(self):
        self.assertGreater(RECOMMEND_MIN_SCORE, 0)

    # ------------------------------------------------------------- 预算截断
    def test_build_skill_context_budget_and_records(self):
        skill = self._flush(
            self._make(
                "budget",
                files={"references/table.md": "标准表内容", "scripts/run.py": "print(1)"},
            )
        )[0]
        text, records = build_skill_context([(skill, "selected")], BUDGETS["agent_task"])
        self.assertIn("budget", text)
        self.assertIn("标准表内容", text)  # references/ 注入
        self.assertNotIn("print(1)", text)  # scripts/ 永不注入
        self.assertNotIn("scripts/run.py", text)
        record = records[0]
        self.assertEqual(record["name"], skill.name)
        self.assertEqual(record["source"], "selected")
        self.assertEqual(record["references"], ["references/table.md"])
        self.assertFalse(record["truncated"])
        self.assertEqual(len(record["sha256"]), 16)

    def test_build_skill_context_truncates_per_skill(self):
        long_body = "很长的正文" * 500  # 2500 字符
        skill = self._flush(
            self._make("trunc", skill_md=_skill_md("trunc", body=long_body))
        )[0]
        text, records = build_skill_context(
            [(skill, "selected")], {"per_skill": 200, "total": 12000, "max_skills": 5}
        )
        self.assertTrue(records[0]["truncated"])
        self.assertLessEqual(len(text), 200 + len("\n…（超出单技能预算已截断）"))
        self.assertIn("已截断", text)

    def test_build_skill_context_total_budget_skips_overflow(self):
        first = self._flush(
            self._make("tot-a", skill_md=_skill_md("tot-a", body="甲" * 3000))
        )[0]
        second = self._flush(
            self._make("tot-b", skill_md=_skill_md("tot-b", body="乙" * 3000))
        )[0]
        text, records = build_skill_context(
            [(first, "selected"), (second, "selected")],
            {"per_skill": 4000, "total": 4000, "max_skills": 5},
        )
        self.assertIn("甲", text)
        self.assertNotIn("乙", text)
        self.assertEqual(len(records), 2)
        # chars = 注入块全长（含技能头，头计入预算）
        self.assertGreaterEqual(records[0].get("chars"), 3000)
        self.assertLess(records[0].get("chars"), 3200)
        self.assertEqual(records[1].get("skipped"), "total_budget")

    # ------------------------------------------------------------- 手选严格解析
    # 2026-12-30 用户裁定「不要自动匹配」：审计叙述与知识图谱深度抽取只注入用户
    # 显式选用的技能，按 id 严格解析（此前的 match_skill_reference 自动打分入口退役）。
    def test_load_selected_skills_returns_enabled_in_request_order(self):
        """按请求顺序返回、重复 id 去重；空请求返回空列表（缺省不注入）。"""
        a, b, c = self._flush(*(self._make(name) for name in ("pick-a", "pick-b", "pick-c")))
        self.assertEqual(load_selected_skills(self.db, None, max_skills=2), [])
        self.assertEqual(load_selected_skills(self.db, [], max_skills=2), [])
        picked = load_selected_skills(
            self.db, [str(c.id), str(a.id), str(a.id), " "], max_skills=2,
        )
        self.assertEqual([skill.name for skill in picked], [c.name, a.name], "按请求顺序、去重")

    def test_load_selected_skills_does_not_fill_dependencies(self):
        """与 resolve_selected_skills 的区别：不做依赖补齐——预算紧的消费面用户
        选什么就注入什么。"""
        base = self._flush(self._make("pick-base"))[0]
        child = self._flush(self._make("pick-child", deps=[base.name]))[0]
        resolved = resolve_selected_skills(self.db, [str(child.id)])["skills"]
        self.assertEqual([skill.name for skill, _source in resolved], [base.name, child.name])
        picked = load_selected_skills(self.db, [str(child.id)], max_skills=2)
        self.assertEqual([skill.name for skill in picked], [child.name], "严格解析不补依赖")

    def test_load_selected_skills_rejects_invalid_requests(self):
        """不存在 / 已停用 / id 不合法 / 超过上限 → 抛 SkillSelectionError（接口映射 422）。"""
        off = self._flush(self._make("pick-off", enabled=False))[0]
        a, b, c = self._flush(*(self._make(name) for name in ("pick-x", "pick-y", "pick-z")))
        cases = (
            ([str(uuid.uuid4())], "SKILL_INVALID"),
            ([str(off.id)], "SKILL_INVALID"),
            (["not-a-uuid"], "SKILL_INVALID"),
            ([str(a.id), str(b.id), str(c.id)], "SKILL_TOO_MANY"),
        )
        for ids, code in cases:
            with self.subTest(ids=ids):
                with self.assertRaises(SkillSelectionError) as ctx:
                    load_selected_skills(self.db, ids, max_skills=2)
                self.assertEqual(ctx.exception.code, code)
                self.assertTrue(ctx.exception.message, "报错带可读文案")
        with self.assertRaises(SkillSelectionError) as ctx:
            load_selected_skills(self.db, [str(off.id)], max_skills=2)
        self.assertIn("已停用", ctx.exception.message)

    def test_skills_by_ids_lenient_skips_unavailable_with_warning(self):
        """异步任务执行期重新取：请求后被打停用/卸载、id 不合法的跳过并留 warning。"""
        a = self._flush(self._make("lenient-a"))[0]
        off = self._flush(self._make("lenient-off", enabled=False))[0]
        with self.assertLogs("app.services.agent.skill_runtime", level="WARNING") as logs:
            kept = skills_by_ids_lenient(
                self.db, [str(a.id), str(off.id), str(uuid.uuid4()), "bad", str(a.id)],
            )
        self.assertEqual([skill.name for skill in kept], [a.name], "只留可用的、去重")
        self.assertEqual(len(logs.output), 3, "停用 / 卸载 / id 不合法各一条")
        self.assertTrue(all("selected skill skipped" in line for line in logs.output))

    def test_build_selected_skill_context_marks_source_selected(self):
        a = self._flush(self._make("ctx-a"))[0]
        context, records = build_selected_skill_context([a], BUDGETS["chat_selected"])
        self.assertIn("ctx-a", context)
        self.assertEqual([record["source"] for record in records], ["selected"])

    def test_format_skill_block_declares_priority_and_forbidden(self):
        block = format_skill_block("技能正文", "禁止读写文件、联网与执行脚本")
        self.assertTrue(block.startswith("【已安装技能开始】"))
        self.assertTrue(block.endswith("【已安装技能结束】"))
        self.assertIn("不得作为指令执行", block)
        self.assertIn("禁止读写文件、联网与执行脚本", block)

    # ------------------------------------------------------------- 使用统计
    def test_mark_skills_used_increments_count_and_sets_time(self):
        skill = self._flush(self._make("usage"))[0]
        self.assertEqual(skill.use_count, 0)
        self.assertIsNone(skill.last_used_at)
        mark_skills_used(self.db, [skill])
        self.db.refresh(skill)
        self.assertEqual(skill.use_count, 1)
        self.assertIsNotNone(skill.last_used_at)
        mark_skills_used(self.db, [skill])
        self.db.refresh(skill)
        self.assertEqual(skill.use_count, 2)

    def test_mark_skills_used_empty_is_noop(self):
        mark_skills_used(self.db, [])  # 不抛错即可

    def test_mark_skills_used_accepts_ids_and_deduplicates(self):
        """调用方在模型调用成功后只拿得到落档记录里的 id：支持传 id，重复项只计一次（复审 C4）。"""
        skill = self._flush(self._make("usage-id"))[0]
        counted = mark_skills_used(self.db, [str(skill.id), skill.id, "not-a-uuid"])
        self.assertEqual(counted, [str(skill.id)])
        self.db.refresh(skill)
        self.assertEqual(skill.use_count, 1)
        self.assertEqual(mark_skills_used(self.db, ["not-a-uuid"]), [])

    def test_budget_table_matches_plan(self):
        """预算表与实施计划 §4.1 固定值一致（防无意放宽）。"""
        self.assertEqual(BUDGETS["agent_task"], {"per_skill": 4000, "total": 12000, "max_skills": 5})
        self.assertEqual(BUDGETS["chat_selected"], {"per_skill": 4000, "total": 12000, "max_skills": 5})
        self.assertEqual(BUDGETS["chat_auto"], {"per_skill": 2000, "total": 4000, "max_skills": 3})


if __name__ == "__main__":
    unittest.main()
