# -*- coding: utf-8 -*-
"""Five-stage KG pipeline tests: ontology / LLM extraction / fusion / projection / API.

LLM 调用一律 monkeypatch（CI 无外网无 Key）；Neo4j 用 fake driver；投影的
PG 兜底查真实 sqlite 表。运行入口：backend/.venv pytest tests/test_kg_pipeline.py
"""
import json
import unittest
import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.database import Base, SessionLocal, engine
from app.main import app
from app.models.knowledge import (
    Chunk,
    Document,
    GraphEntity,
    GraphRelation,
    KgExtractionJob,
    KgMergeSuggestion,
)
from app.models.user import User
from tests.auth_test_support import ensure_admin
from app.services.security import rate_limiter

Base.metadata.create_all(bind=engine)
client = TestClient(app)
ensure_admin()


def login_headers():
    rate_limiter().clear()
    r = client.post("/api/auth/login", data={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _admin_id():
    with SessionLocal() as db:
        user = db.query(User).filter(User.username == "admin").first()
        return user.id


def _seed_kb(name: str) -> str:
    with SessionLocal() as db:
        owner = db.query(User).filter(User.username == "admin").first()
        from app.models.knowledge import KnowledgeBase

        kb = KnowledgeBase(name=name, description="kg pipeline tests", owner_id=owner.id)
        db.add(kb)
        db.commit()
        return str(kb.id)


def _seed_doc(kb_id: str, filename: str, chunks: list[str]) -> str:
    with SessionLocal() as db:
        doc = Document(kb_id=uuid.UUID(kb_id), filename=filename, content="\n".join(chunks))
        db.add(doc)
        db.flush()
        for index, text in enumerate(chunks):
            db.add(Chunk(doc_id=doc.id, content=text, chunk_index=index))
        db.commit()
        return str(doc.id)


def _seed_entity(kb_id: str, name: str, entity_type: str = "概念",
                 aliases=None, attributes=None, freq: int = 1):
    with SessionLocal() as db:
        entity = GraphEntity(
            kb_id=uuid.UUID(kb_id), name=name, entity_type=entity_type,
            aliases=aliases or [],
            properties={"source": "auto", "method": "llm", "freq": freq,
                        "doc_ids": [], "attributes": attributes or []},
        )
        db.add(entity)
        db.commit()
        return str(entity.id)


def _seed_relation(kb_id: str, source_id: str, target_id: str,
                   relation_type: str = "相关", weight: int = 2):
    with SessionLocal() as db:
        rel = GraphRelation(
            kb_id=uuid.UUID(kb_id),
            source_id=uuid.UUID(source_id), target_id=uuid.UUID(target_id),
            relation_type=relation_type,
            properties={"source": "auto", "method": "llm", "weight": weight},
        )
        db.add(rel)
        db.commit()
        return str(rel.id)


_GOOD_UNIT = json.dumps({
    "entities": [
        {"name": "点焊", "type": "工艺", "aliases": ["spot welding"],
         "attributes": [{"name": "电流", "value": "8kA", "evidence": "点焊电流8kA"}]},
        {"name": "飞溅", "type": "缺陷", "aliases": [], "attributes": []},
    ],
    "relations": [
        {"source": "点焊", "target": "飞溅", "type": "导致缺陷",
         "evidence": "电流过大会引起飞溅"},
    ],
}, ensure_ascii=False)


class TestKgOntology(unittest.TestCase):
    def test_default_and_custom_and_fallback(self):
        from app.services.kg_ontology import (
            coerce_entity_type,
            normalize_ontology,
            resolve_ontology,
        )

        class FakeKb:
            kg_ontology = None

        resolved = resolve_ontology(FakeKb())
        self.assertIn("工艺", resolved["entity_types"])

        class CustomKb:
            kg_ontology = {"entity_types": ["零件"], "relation_types": ["装配"]}

        custom = resolve_ontology(CustomKb())
        self.assertEqual(custom["entity_types"], ["零件"])
        self.assertEqual(custom["relation_types"], ["装配"])

        self.assertEqual(coerce_entity_type("不存在", resolved), "概念")
        normalized = normalize_ontology({"entity_types": [" a ", "a", 3], "relation_types": ["b"]})
        self.assertEqual(normalized["entity_types"], ["a"])
        with self.assertRaises(ValueError):
            normalize_ontology({"entity_types": []})


class TestKgContractAndUnitExtraction(unittest.TestCase):
    def test_contract_parse_and_type_coercion(self):
        from app.services.kg_ontology import resolve_ontology
        from app.services.knowledge_graph_llm_extraction import KgUnitExtraction
        from app.services.agent.contracts import parse_llm_json

        unit = KgUnitExtraction.model_validate(parse_llm_json(_GOOD_UNIT))
        self.assertEqual(len(unit.entities), 2)
        self.assertEqual(unit.relations[0].type, "导致缺陷")
        ontology = resolve_ontology(type("K", (), {"kg_ontology": None})())
        self.assertEqual(len(ontology["entity_types"]), 10)

    def test_extract_unit_success_and_repair(self):
        from app.services import knowledge_graph_llm_extraction as module
        from app.services.agent.contracts import AgentContractError

        config = object()
        ontology = {"entity_types": ["工艺", "缺陷"], "relation_types": ["相关", "导致缺陷"]}

        with patch.object(module, "chat_completion_with_retry") as fake_llm:
            fake_llm.return_value = (_GOOD_UNIT, {}, None)
            unit, usage, error = module.extract_unit(None, config, "点焊电流8kA", ontology)
            self.assertIsNone(error)
            self.assertEqual(unit.entities[0].name, "点焊")
            self.assertEqual(fake_llm.call_count, 1)

        with patch.object(module, "chat_completion_with_retry") as fake_llm:
            fake_llm.side_effect = [
                ("不是JSON", {}, None),
                (_GOOD_UNIT, {}, None),
            ]
            unit, usage, error = module.extract_unit(None, config, "文本", ontology)
            self.assertIsNone(error)
            self.assertEqual(len(unit.entities), 2)
            self.assertEqual(fake_llm.call_count, 2)  # 首次 + 修复重喂

        with patch.object(module, "chat_completion_with_retry") as fake_llm:
            fake_llm.side_effect = [
                ("还是坏输出", {}, None),
                ("依然坏输出", {}, None),
            ]
            unit, usage, error = module.extract_unit(None, config, "文本", ontology)
            self.assertIsNone(unit)
            self.assertIn("raw_first", error)
            self.assertIn("raw_retry", error)


class TestKgExtractionJob(unittest.TestCase):
    def test_job_runs_llm_layer_and_resume_skips_done_chunks(self):
        kb_id = _seed_kb("kg-job-db")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        calls = {"n": 0}

        def fake_llm(db, *, config, messages, temperature, max_tokens,
                     purpose, attempts, interval_seconds, max_wall_seconds, **kwargs):
            calls["n"] += 1
            return _GOOD_UNIT, {}, None

        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(job_id)

        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "succeeded")
            self.assertEqual(job.done_units, 2)
            self.assertGreaterEqual(job.entities_found, 2)
            entities = db.query(GraphEntity).filter(GraphEntity.kb_id == uuid.UUID(kb_id)).all()
            types = {e.name: (e.entity_type, (e.properties or {}).get("method")) for e in entities}
            self.assertIn("点焊", types)
            self.assertEqual(types["点焊"][1], "llm")
            relations = db.query(GraphRelation).filter(GraphRelation.kb_id == uuid.UUID(kb_id)).all()
            self.assertGreaterEqual(len(relations), 1)
            self.assertEqual(relations[0].relation_type, "导致缺陷")

        # 断点续抽：内容未变时重跑不再调 LLM，直接复用单元缓存聚合
        with SessionLocal() as db:
            job2 = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job2)
            db.commit()
            job2_id = str(job2.id)
        calls["n"] = 0
        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(job2_id)
        self.assertEqual(calls["n"], 0)  # 全部命中单元缓存
        with SessionLocal() as db:
            job2 = db.get(KgExtractionJob, uuid.UUID(job2_id))
            self.assertEqual(job2.status, "succeeded")
            self.assertEqual(job2.total_units, 0)

    def test_force_reextract_ignores_cache_and_rebuilds(self):
        kb_id = _seed_kb("kg-job-force")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
        with SessionLocal() as db:
            job = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending",
                params={"force": True},
            )
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        calls = {"n": 0}

        def fake_llm(db, *, config, messages, temperature, max_tokens,
                     purpose, attempts, interval_seconds, max_wall_seconds, **kwargs):
            calls["n"] += 1
            return _GOOD_UNIT, {}, None

        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(job_id)

        # 首次抽取：1 次调用成功
        self.assertEqual(calls["n"], 1)
        # force 续跑：忽略缓存重做（调用次数再次增加），实体走链接复用不重复
        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            with SessionLocal() as db:
                job2 = KgExtractionJob(
                    kb_id=uuid.UUID(kb_id), mode="llm", status="pending",
                    params={"force": True},
                )
                db.add(job2)
                db.commit()
                job2_id = str(job2.id)
        calls["n"] = 0
        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(job2_id)
        self.assertEqual(calls["n"], 1)  # force 忽略缓存重做
        with SessionLocal() as db:
            job2 = db.get(KgExtractionJob, uuid.UUID(job2_id))
            self.assertEqual(job2.status, "succeeded")
            # 同名实体走链接复用，不产生重复节点
            entities = db.query(GraphEntity).filter(
                GraphEntity.kb_id == uuid.UUID(kb_id),
                GraphEntity.merged_into.is_(None),
            ).all()
            names = [e.name for e in entities]
            self.assertEqual(len(names), len(set(names)))

    def test_deep_extraction_replaces_quick_results_and_counts_match_graph(self):
        # 快速抽取与深度抽取不并存、以最后一次为主：规则层已有的实体与关系在
        # 深度抽取时整体清掉，只留大模型抽出来的。进度里的「实体 N · 关系 M」
        # 是库内图谱规模（去重后的存活实体/关系数，不是各分片结果的累加），
        # 与画布 GET /graph 同源
        kb_id = _seed_kb("kg-job-replace")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊电流过大会导致飞溅。"])
        with SessionLocal() as db:
            # 规则层已有「飞溅」（jieba 词性桶类型）、一个规则层独有实体及一条关系
            splash = GraphEntity(
                kb_id=uuid.UUID(kb_id), name="飞溅", entity_type="concept",
                properties={"source": "auto", "method": "rules", "freq": 5},
            )
            db.add(splash)
            db.flush()
            other = GraphEntity(
                kb_id=uuid.UUID(kb_id), name="规则层独有实体", entity_type="concept",
                properties={"source": "auto", "method": "rules", "freq": 3},
            )
            db.add(other)
            db.flush()
            db.add(GraphRelation(
                kb_id=uuid.UUID(kb_id), source_id=splash.id, target_id=other.id,
                relation_type="co_occurs_with",
                properties={"source": "auto", "method": "rules", "weight": 2},
            ))
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        with patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)):
            module.run_kg_extraction_job(job_id)

        h = login_headers()
        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "succeeded")
            # 2 片 × (2 实体/1 关系) 的相同结果 → 去重后仍是 2/1，不是 4/2
            self.assertEqual((job.entities_found, job.relations_found), (2, 1))
            live = {
                (e.name, e.entity_type, e.properties["method"])
                for e in db.query(GraphEntity).filter(
                    GraphEntity.kb_id == uuid.UUID(kb_id),
                    GraphEntity.merged_into.is_(None),
                ).all()
            }
            # 规则层结果被整体替换：「飞溅」是大模型新建的实体（领域类型），规则层独有实体不在了
            self.assertEqual(live, {("点焊", "工艺", "llm"), ("飞溅", "缺陷", "llm")})

        graph = client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h).json()
        self.assertEqual(sorted(n["name"] for n in graph["nodes"]), ["点焊", "飞溅"])
        self.assertEqual([e["relation_type"] for e in graph["edges"]], ["导致缺陷"])
        # 状态标注的数字与画布逐项相等
        status = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/extract/jobs/{job_id}", headers=h,
        ).json()
        self.assertEqual(len(graph["nodes"]), status["entities_found"])
        self.assertEqual(len(graph["edges"]), status["relations_found"])
        summary = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/extract/summary", headers=h,
        ).json()
        self.assertEqual(summary["current"], "llm")
        # 摘要里的图谱规模（状态标注用）与画布 GET /graph 同口径
        self.assertEqual(
            summary["graph"],
            {"entities": len(graph["nodes"]), "relations": len(graph["edges"])},
        )
        self.assertTrue(summary["llm"]["extracted"])
        self.assertFalse(summary["rules"]["extracted"])

    def test_job_with_every_chunk_failed_is_marked_failed(self):
        kb_id = _seed_kb("kg-job-all-failed")
        _seed_doc(kb_id, "a.txt", ["内容一句。", "内容两句。"])
        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        with patch.object(module, "chat_completion_with_retry") as fake_llm:
            fake_llm.return_value = (None, {}, "llm_call_failed: LLMStreamStalled")
            module.run_kg_extraction_job(job_id)

        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            # 一个分片都没抽出来不能标「已完成」（否则界面是绿色完成标签+实体 0）
            self.assertEqual(job.status, "failed")
            self.assertIn("failed to extract", job.error)
            # 重试片计入总数（不出 4/2）；失败片数按最终仍失败的分片计（不因重试翻倍）
            self.assertEqual((job.total_units, job.done_units), (4, 4))
            self.assertEqual(job.llm_errors, 2)
            self.assertEqual((job.entities_found, job.relations_found), (0, 0))

    def test_job_partial_failure_stays_succeeded_with_note(self):
        kb_id = _seed_kb("kg-job-partial")
        _seed_doc(kb_id, "a.txt", ["内容一句。", "内容两句。"])
        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        # 串行：片1 成功、片2 失败、片2 重试仍失败
        outcomes = [
            (_GOOD_UNIT, {}, None),
            (None, {}, "llm_call_failed: LLMStreamStalled"),
            (None, {}, "llm_call_failed: LLMStreamStalled"),
        ]
        with patch.object(module, "chat_completion_with_retry", side_effect=outcomes):
            module.run_kg_extraction_job(job_id)

        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "succeeded")
            self.assertIn("1 chunk(s) failed", job.error)
            self.assertEqual((job.total_units, job.done_units), (3, 3))
            self.assertEqual(job.llm_errors, 1)
            self.assertEqual(job.entities_found, 2)


    def test_job_interrupted_early_is_marked_failed(self):
        # 看门狗/时间预算让分片没跑完：不能标「已完成」（实测 3/18 片提前结束
        # 后界面仍显示绿色完成标注，剩余分片无人续抽）
        kb_id = _seed_kb("kg-job-interrupted")
        _seed_doc(kb_id, "a.txt", ["内容一句。", "内容两句。"])
        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        def stalled_wait(futures, timeout=None, return_when=None):
            # 模拟看门狗窗口内没有任何分片落地（确定性，不依赖时钟精度）
            return set(), set(futures)

        with patch.object(module, "wait", side_effect=stalled_wait), \
             patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)):
            module.run_kg_extraction_job(job_id)

        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "failed")
            self.assertIn("interrupted before finishing", job.error)
            self.assertIn("LLM calls stalled", job.error)
            self.assertEqual(job.done_units, 0)

    def test_interrupted_reextraction_keeps_remaining_chunks_resumable(self):
        # 重新抽取（force）清空图层时必须一并作废分片缓存：否则重抽中断后界面
        # 显示待抽 0 片、不给「继续抽取」入口，图层却只剩一部分（2026-11-24
        # 实测：图里 3/18 片，缓存仍是 18 片全部完成）
        kb_id = _seed_kb("kg-job-force-resume")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "电极采用铬锆铜材料制造。"])
        with SessionLocal() as db:
            job = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={"force": True},
            )
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from concurrent.futures import FIRST_COMPLETED, wait as real_wait

        from app.services import knowledge_graph_llm_extraction as module

        electrode_unit = json.dumps({
            "entities": [
                {"name": "电极", "type": "部件", "aliases": [], "attributes": []},
                {"name": "铬锆铜", "type": "材料", "aliases": [], "attributes": []},
            ],
            "relations": [
                {"source": "电极", "target": "铬锆铜", "type": "相关", "evidence": "电极采用铬锆铜"},
            ],
        }, ensure_ascii=False)

        def fake_llm(db, *, config, messages, **kwargs):
            text = json.dumps(messages, ensure_ascii=False)
            return (electrode_unit if "铬锆铜" in text else _GOOD_UNIT), {}, None

        waits = {"n": 0}

        def one_then_stall(futures, timeout=None, return_when=None):
            # 第一次等待只放行一片（假 LLM 瞬间返回，两片可能都已完成）；第二次
            # 等待窗口内无任何分片完成（看门狗触发）
            done, pending = real_wait(futures, timeout=timeout, return_when=FIRST_COMPLETED)
            waits["n"] += 1
            if waits["n"] > 1:
                return set(), set(futures)
            released = set(sorted(done, key=id)[:1])
            return released, set(pending) | (set(done) - released)

        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm), \
             patch.object(module, "wait", side_effect=one_then_stall):
            module.run_kg_extraction_job(job_id)

        h = login_headers()
        url = f"/api/knowledge/bases/{kb_id}/graph/extract/summary"
        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "failed")
            self.assertEqual((job.done_units, job.total_units), (1, 2))
        interrupted = client.get(url, headers=h).json()
        # 图里只有 1 片的结果 → 另 1 片必须算作待抽（重新抽取开始时缓存已作废）
        self.assertEqual(interrupted["llm"]["pending_chunks"], 1)
        self.assertEqual(interrupted["llm"]["latest_job"]["entities_found"], 2)

        # 续抽：只做剩下的 1 片
        with SessionLocal() as db:
            resume = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={},
            )
            db.add(resume)
            db.commit()
            resume_id = str(resume.id)
        calls = {"n": 0}

        def counting_llm(*args, **kwargs):
            calls["n"] += 1
            return fake_llm(*args, **kwargs)

        with patch.object(module, "chat_completion_with_retry", side_effect=counting_llm):
            module.run_kg_extraction_job(resume_id)
        self.assertEqual(calls["n"], 1)

        # 续建在原结果之上：两片的产出都在，补抽后图谱不减回去；
        # 状态标注的数字与画布逐项相等
        graph = client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h).json()
        self.assertEqual(
            sorted(n["name"] for n in graph["nodes"]), ["点焊", "电极", "铬锆铜", "飞溅"],
        )
        self.assertEqual(len(graph["edges"]), 2)
        resumed = client.get(url, headers=h).json()
        self.assertEqual(resumed["llm"]["pending_chunks"], 0)
        self.assertEqual(resumed["llm"]["latest_job"]["status"], "succeeded")
        self.assertEqual(resumed["llm"]["latest_job"]["entities_found"], len(graph["nodes"]))
        self.assertEqual(resumed["llm"]["latest_job"]["relations_found"], len(graph["edges"]))

    def test_force_reextraction_clears_what_is_not_extracted_again(self):
        # 全部重新抽取从零重建：这一轮没再抽到的实体与关系不残留
        kb_id = _seed_kb("kg-job-force-layer")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
        with SessionLocal() as db:
            first = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={},
            )
            db.add(first)
            db.commit()
            first_id = str(first.id)

        from app.services import knowledge_graph_llm_extraction as module

        with patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)):
            module.run_kg_extraction_job(first_id)
        h = login_headers()
        graph = client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h).json()
        self.assertEqual(sorted(n["name"] for n in graph["nodes"]), ["点焊", "飞溅"])

        # 全部重新抽取：这一轮大模型只抽到「点焊」
        only_weld = json.dumps({
            "entities": [{"name": "点焊", "type": "工艺", "aliases": [], "attributes": []}],
            "relations": [],
        }, ensure_ascii=False)
        with SessionLocal() as db:
            second = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={"force": True},
            )
            db.add(second)
            db.commit()
            second_id = str(second.id)
        with patch.object(module, "chat_completion_with_retry", return_value=(only_weld, {}, None)):
            module.run_kg_extraction_job(second_id)

        with SessionLocal() as db:
            second = db.get(KgExtractionJob, uuid.UUID(second_id))
            self.assertEqual(second.status, "succeeded")
            self.assertEqual((second.entities_found, second.relations_found), (1, 0))
        graph = client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h).json()
        self.assertEqual([n["name"] for n in graph["nodes"]], ["点焊"])
        self.assertEqual(graph["edges"], [])

    def test_quick_extraction_replaces_deep_results_and_deep_restores_from_cache(self):
        # 以最后一次抽取为主：快速抽取清掉大模型抽取结果，但保留分片缓存；
        # 之后改用深度抽取，抽过的分片按缓存重建，不再调用大模型
        kb_id = _seed_kb("kg-job-switch")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "电极采用铬锆铜材料制造。"])
        with SessionLocal() as db:
            first = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={},
            )
            db.add(first)
            db.commit()
            first_id = str(first.id)

        from app.services import knowledge_graph_llm_extraction as module

        electrode_unit = json.dumps({
            "entities": [
                {"name": "电极", "type": "部件", "aliases": [], "attributes": []},
                {"name": "铬锆铜", "type": "材料", "aliases": [], "attributes": []},
            ],
            "relations": [
                {"source": "电极", "target": "铬锆铜", "type": "相关", "evidence": "电极采用铬锆铜"},
            ],
        }, ensure_ascii=False)

        def fake_llm(db, *, config, messages, **kwargs):
            text = json.dumps(messages, ensure_ascii=False)
            return (electrode_unit if "铬锆铜" in text else _GOOD_UNIT), {}, None

        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(first_id)

        h = login_headers()
        url = f"/api/knowledge/bases/{kb_id}/graph/extract/summary"
        graph_url = f"/api/knowledge/bases/{kb_id}/graph"
        self.assertEqual(sorted(
            n["name"] for n in client.get(graph_url, headers=h).json()["nodes"]
        ), ["点焊", "电极", "铬锆铜", "飞溅"])

        # 改用快速抽取：大模型抽取的实体与关系整体清掉
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/extract", json={"mode": "rules"}, headers=h,
        )
        self.assertEqual(r.status_code, 200)
        summary = client.get(url, headers=h).json()
        self.assertNotEqual(summary["current"], "llm")
        self.assertFalse(summary["llm"]["extracted"])
        self.assertNotIn(
            "llm",
            {
                (n["properties"] or {}).get("method")
                for n in client.get(graph_url, headers=h).json()["nodes"]
            },
        )
        # 分片缓存保留：2 片都抽过 → 没有待抽分片
        self.assertEqual(summary["llm"]["cached_chunks"], 2)
        self.assertEqual(summary["llm"]["pending_chunks"], 0)

        # 切回深度抽取：抽过的分片按缓存重建，不调用大模型
        with SessionLocal() as db:
            second = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={},
            )
            db.add(second)
            db.commit()
            second_id = str(second.id)
        with patch.object(module, "chat_completion_with_retry") as fake_llm_now:
            module.run_kg_extraction_job(second_id)
        self.assertEqual(fake_llm_now.call_count, 0)
        with SessionLocal() as db:
            second = db.get(KgExtractionJob, uuid.UUID(second_id))
            self.assertEqual(second.status, "succeeded")
            # 回放的 2 片计入进度：一开始就是 2/2
            self.assertEqual((second.done_units, second.total_units), (2, 2))
        graph = client.get(graph_url, headers=h).json()
        self.assertEqual(
            sorted(n["name"] for n in graph["nodes"]), ["点焊", "电极", "铬锆铜", "飞溅"],
        )
        self.assertEqual(len(graph["edges"]), 2)
        summary = client.get(url, headers=h).json()
        self.assertEqual(summary["current"], "llm")
        self.assertTrue(summary["llm"]["extracted"])

    def test_quick_extraction_is_refused_while_a_deep_job_runs(self):
        # 快速抽取与深度抽取不并存：任务进行中若放行快速抽取，任务后续分片会
        # 继续往刚重建的结果里写，两种结果重新混杂
        kb_id = _seed_kb("kg-job-guard")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
        with SessionLocal() as db:
            running = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="running", params={}, total_units=1,
            )
            db.add(running)
            db.commit()
            running_id = running.id

        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/extract",
            json={"mode": "rules"}, headers=login_headers(),
        )
        self.assertEqual(r.status_code, 409)
        with SessionLocal() as db:
            self.assertEqual(db.get(KgExtractionJob, running_id).status, "running")

    def test_summary_reports_mixed_legacy_layer_and_next_extraction_rebuilds(self):
        # 两层并存时期留下的存量库：摘要如实报告混杂；下一次深度抽取整体重建
        kb_id = _seed_kb("kg-job-mixed")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
        with SessionLocal() as db:
            db.add_all([
                GraphEntity(
                    kb_id=uuid.UUID(kb_id), name="规则层实体", entity_type="concept",
                    properties={"source": "auto", "method": "rules", "freq": 5},
                ),
                GraphEntity(
                    kb_id=uuid.UUID(kb_id), name="旧的大模型实体", entity_type="工艺",
                    properties={"source": "auto", "method": "llm", "freq": 1},
                ),
            ])
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        h = login_headers()
        url = f"/api/knowledge/bases/{kb_id}/graph/extract/summary"
        before = client.get(url, headers=h).json()
        self.assertEqual(before["current"], "mixed")
        self.assertFalse(before["rules"]["extracted"])
        self.assertFalse(before["llm"]["extracted"])

        with patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)):
            module.run_kg_extraction_job(job_id)
        names = sorted(
            n["name"] for n in client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h).json()["nodes"]
        )
        self.assertEqual(names, ["点焊", "飞溅"])
        self.assertEqual(client.get(url, headers=h).json()["current"], "llm")

    def test_extract_summary_reflects_history(self):
        kb_id = _seed_kb("kg-summary")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊电流过大会导致飞溅。"])
        h = login_headers()
        url = f"/api/knowledge/bases/{kb_id}/graph/extract/summary"

        # 未抽取：当前图谱没有抽取结果，2 个分片待抽
        before = client.get(url, headers=h).json()
        self.assertEqual(before["chunks"], 2)
        self.assertIsNone(before["current"])
        self.assertEqual(before["rules"], {"extracted": False, "entities": 0})
        self.assertEqual(before["llm"]["extracted"], False)
        self.assertIsNone(before["llm"]["latest_job"])
        self.assertEqual(before["llm"]["pending_chunks"], 2)
        self.assertEqual(before["llm"]["cached_chunks"], 0)

        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)

        from app.services import knowledge_graph_llm_extraction as module

        with patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)):
            module.run_kg_extraction_job(job_id)

        after = client.get(url, headers=h).json()
        # 当前图谱由深度抽取生成
        self.assertEqual(after["current"], "llm")
        self.assertTrue(after["llm"]["extracted"])
        self.assertEqual(after["llm"]["latest_job"]["id"], job_id)
        self.assertEqual(after["llm"]["latest_job"]["status"], "succeeded")
        # 全部分片已成功 → 无待抽、2 片有缓存；无进行中任务
        self.assertEqual(after["llm"]["pending_chunks"], 0)
        self.assertEqual(after["llm"]["cached_chunks"], 2)
        self.assertIsNone(after["llm"]["active_job"])
        self.assertEqual(after["rules"], {"extracted": False, "entities": 0})

        # 任务进行中（30 分钟内创建）→ active_job 可见，刷新页面后能接续轮询
        with SessionLocal() as db:
            running = KgExtractionJob(
                kb_id=uuid.UUID(kb_id), mode="llm", status="running", params={},
                total_units=2, done_units=1,
            )
            db.add(running)
            db.commit()
            running_id = str(running.id)
        during = client.get(url, headers=h).json()
        self.assertEqual(during["llm"]["active_job"]["id"], running_id)
        self.assertEqual(during["llm"]["latest_job"]["id"], running_id)

    def test_summary_active_job_uses_heartbeat_and_normalizes_database_clock(self):
        # PostgreSQL 的 now() 带时区，任务行 created_at 不带时区（按 UTC 存）：
        # 任务进入 pending/running 后摘要接口曾因此 500，页面一直「抽取状态
        # 加载失败」（2026-11-24 实测）。测试库是 SQLite（now() 不带时区），这里
        # 直接覆盖数据库时钟的归一与「任务是否还活着」的判定
        import datetime
        from types import SimpleNamespace

        from app.api.knowledge import _kg_active_job

        now = datetime.datetime(2026, 11, 24, 6, 51, 43, tzinfo=datetime.timezone.utc)
        naive_now = now.replace(tzinfo=None)

        def minutes_ago(minutes):
            return naive_now - datetime.timedelta(minutes=minutes)

        def beat_minutes_ago(minutes):
            return {"_heartbeat": now.timestamp() - minutes * 60}

        # 心跳新鲜的进行中任务：创建于一小时多以前也算活着（120 片的任务要跑一小时
        # 以上——按创建时间判活，30 分钟后刷新页面就失联）
        long_running = SimpleNamespace(status="running", created_at=minutes_ago(70), params=beat_minutes_ago(3))
        # 心跳停了的「进行中」任务：worker 没了留下的僵尸
        zombie = SimpleNamespace(status="running", created_at=minutes_ago(5), params=beat_minutes_ago(20))
        # 排队中（还没轮到执行、没有心跳）的任务：创建一小时多也还在窗口内
        queued = SimpleNamespace(status="pending", created_at=minutes_ago(70), params={})
        # 旧代码写的 running 任务没有心跳：沿用创建后 30 分钟
        legacy_running = SimpleNamespace(status="running", created_at=minutes_ago(10), params={})
        legacy_stale = SimpleNamespace(status="running", created_at=minutes_ago(40), params={})
        done = SimpleNamespace(status="succeeded", created_at=minutes_ago(1), params={})

        self.assertIs(_kg_active_job([done, zombie, long_running], now), long_running)
        self.assertIs(_kg_active_job([queued], now), queued)
        self.assertIs(_kg_active_job([legacy_running], now), legacy_running)
        # 僵尸任务、过期任务不算活跃——页面不会追着一个死任务转圈
        self.assertIsNone(_kg_active_job([zombie, legacy_stale, done], now))
        # 同一时刻、带其它时区偏移的数据库时钟，结论一致
        local = now.astimezone(datetime.timezone(datetime.timedelta(hours=8)))
        self.assertIs(_kg_active_job([long_running], local), long_running)
        # 不带时区的时钟（SQLite）照常；拿不到时钟时不把进行中任务当成活的
        self.assertIs(_kg_active_job([long_running], naive_now), long_running)
        self.assertIsNone(_kg_active_job([long_running], None))


    def test_successive_jobs_advance_beyond_the_per_job_cap(self):
        # 成本护栏按「本次实际要调大模型的分片」计：5 片的库、每次最多 2 片 →
        # 三次抽完全部分片。此前是先截前 cap 个再剔除已缓存的，第二次起每次都是
        # 0/0，后面的分片永远抽不到（2026-11-24 实测：278 片的库）
        kb_id = _seed_kb("kg-job-batches")
        texts = [f"第{index}段内容：点焊工艺参数{index}，电极压力{index}千牛。" for index in range(1, 6)]
        _seed_doc(kb_id, "a.txt", texts)
        h = login_headers()
        url = f"/api/knowledge/bases/{kb_id}/graph/extract/summary"

        from app.services import knowledge_graph_llm_extraction as module

        prompts = []

        def fake_llm(db, *, config, messages, **kwargs):
            prompts.append(messages[-1]["content"])
            return _GOOD_UNIT, {}, None

        def run_one():
            with SessionLocal() as db:
                job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
                db.add(job)
                db.commit()
                job_id = str(job.id)
            with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm), \
                 patch.object(module.settings, "kg_llm_max_chunks", 2):
                module.run_kg_extraction_job(job_id)
                cap = module.job_chunk_cap({})
                # 摘要在护栏补丁生效期间取：max_chunks_per_job 如实反映护栏
                llm = client.get(url, headers=h).json()["llm"]
            return cap, llm

        cap, after1 = run_one()
        _, after2 = run_one()
        _, after3 = run_one()
        _, after4 = run_one()

        self.assertEqual(cap, 2)
        self.assertEqual(after1["max_chunks_per_job"], 2)
        # 每次最多 2 片：2 / 2 / 1，待抽分片逐次减少直到抽完
        self.assertEqual(
            [after["latest_job"]["done_units"] for after in (after1, after2, after3, after4)],
            [2, 2, 1, 0],
        )
        self.assertEqual(
            [after["pending_chunks"] for after in (after1, after2, after3, after4)],
            [3, 1, 0, 0],
        )
        self.assertEqual([after["cached_chunks"] for after in (after1, after4)], [2, 5])
        # 每片恰好调了一次大模型：没有重复、没有遗漏
        self.assertEqual(len(prompts), 5)
        for text in texts:
            self.assertEqual(sum(1 for prompt in prompts if text in prompt), 1)
        # 任务每落地一片写一次心跳（摘要接口据此区分长任务与僵尸任务）
        with SessionLocal() as db:
            first = db.get(KgExtractionJob, uuid.UUID(after4["latest_job"]["id"]))
            self.assertIsInstance(first.params.get("_heartbeat"), float)

    def test_switching_back_replays_every_cached_batch(self):
        # 分批抽过的库（缓存横跨多批）改用快速抽取后再切回深度抽取：全部已缓存
        # 分片都按缓存回放，不调大模型，后面几批也不丢
        kb_id = _seed_kb("kg-job-batches-replay")
        texts = [f"第{index}段内容：点焊工艺参数{index}，电极压力{index}千牛。" for index in range(1, 6)]
        _seed_doc(kb_id, "a.txt", texts)

        from app.services import knowledge_graph_llm_extraction as module

        def run_llm_job():
            with SessionLocal() as db:
                job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
                db.add(job)
                db.commit()
                job_id = str(job.id)
            with patch.object(module, "chat_completion_with_retry", return_value=(_GOOD_UNIT, {}, None)), \
                 patch.object(module.settings, "kg_llm_max_chunks", 2):
                module.run_kg_extraction_job(job_id)

        for _ in range(3):
            run_llm_job()
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/extract", json={"mode": "rules"}, headers=login_headers(),
        )
        self.assertEqual(r.status_code, 200)

        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending", params={})
            db.add(job)
            db.commit()
            job_id = str(job.id)
        with patch.object(module, "chat_completion_with_retry") as fake_llm:
            module.run_kg_extraction_job(job_id)
        self.assertEqual(fake_llm.call_count, 0)
        with SessionLocal() as db:
            job = db.get(KgExtractionJob, uuid.UUID(job_id))
            self.assertEqual(job.status, "succeeded")
            # 回放的 5 片全部计入进度（不再受单次上限截断）
            self.assertEqual((job.done_units, job.total_units), (5, 5))


class TestWebSearchOverride(unittest.TestCase):
    def test_default_follows_profile_and_explicit_flag_wins(self):
        from app.services.llm_gateway import GatewayLLMConfig, _build_llm_request

        def config(provider: str, capabilities: list[str]):
            return GatewayLLMConfig(
                api_url="https://example.invalid/v1/messages", api_key="k",
                model_id="m", temperature=0.1, timeout_seconds=30,
                profile_id=None, profile_name="p", provider=provider,
                model_config={"capabilities": capabilities},
            )

        messages = [{"role": "user", "content": "hi"}]

        def body_for(cfg, **kwargs):
            return _build_llm_request(cfg, messages, 0.1, 100, **kwargs)[2]

        # 调用方不传（None）：按档案能力决定（既有行为不变）
        self.assertIn("tools", body_for(config("anthropic", ["web_search"])))
        self.assertNotIn("tools", body_for(config("anthropic", [])))
        # 显式关闭优先于档案能力（KG 深度抽取等结构化批任务）
        self.assertNotIn(
            "tools", body_for(config("anthropic", ["web_search"]), web_search=False),
        )
        # 显式开启优先于档案未勾选
        self.assertIn("tools", body_for(config("anthropic", []), web_search=True))


class TestKgFusion(unittest.TestCase):
    def test_exact_name_auto_merge_repoints_relations(self):
        # 同库存活同名已被部分唯一索引禁止（迁移已治理历史脏数据）；自动归并
        # 的可触发形态=实体名命中另一实体的别名（归一化等价）。
        kb_id = _seed_kb("kg-fusion-exact")
        a = _seed_entity(kb_id, "点焊", "工艺", aliases=["spot welding"], freq=3)
        b = _seed_entity(kb_id, "SPOT WELDING", "工艺", freq=1)  # 归一化命中 a 的别名
        rel = _seed_relation(kb_id, b, a, "相关")

        with SessionLocal() as db:
            from app.models.knowledge import KnowledgeBase

            kb = db.get(KnowledgeBase, uuid.UUID(kb_id))
            from app.services.kg_fusion import auto_fuse_after_extraction

            report = auto_fuse_after_extraction(db, kb, method="llm")
            self.assertGreaterEqual(report["auto_merged"], 1)
            loser = db.get(GraphEntity, uuid.UUID(b))
            self.assertIsNotNone(loser.merged_into)
            winner = db.get(GraphEntity, uuid.UUID(a))
            # loser 原名并入 winner 别名（原 alias 也在）
            self.assertIn("SPOT WELDING", winner.aliases or [])
            self.assertIn("spot welding", winner.aliases or [])
            # 关系重指：原 b→a 的边应改为 a→a（自环被后续去重保留为存活）
            r = db.get(GraphRelation, uuid.UUID(rel))
            self.assertIsNotNone(r)
            self.assertEqual(str(r.source_id), a)

    def test_auto_merge_skips_pair_already_merged_in_this_pass(self):
        # 互为别名的一对：先处理的一方并入另一方后，轮到存活者时索引（本轮开始
        # 时的快照）仍指向「已并入自己」的对方——应识别为已合并并跳过。此前走
        # 进防环分支抛 ValueError，整个抽取任务被判失败：缓存回放建的图所有
        # 实体同一秒创建（created_at 相等、不换位），稳定触发（2026-11-24 实测）
        kb_id = _seed_kb("kg-fusion-mutual")
        with SessionLocal() as db:
            loser = GraphEntity(
                kb_id=uuid.UUID(kb_id), name="电阻焊", entity_type="工艺", aliases=["点焊"],
                properties={"source": "auto", "method": "llm", "freq": 1},
            )
            winner = GraphEntity(
                kb_id=uuid.UUID(kb_id), name="点焊", entity_type="工艺", aliases=["电阻焊"],
                properties={"source": "auto", "method": "llm", "freq": 1},
            )
            db.add(loser)  # 列表序在前：先处理它 → 它成为被并入方
            db.add(winner)
            db.commit()
            winner_id, loser_id = winner.id, loser.id

            from app.models.knowledge import KnowledgeBase

            from app.services.kg_fusion import auto_fuse_after_extraction

            report = auto_fuse_after_extraction(db, db.get(KnowledgeBase, uuid.UUID(kb_id)), method="llm")
            self.assertEqual(report["auto_merged"], 1)
            self.assertEqual(db.get(GraphEntity, loser_id).merged_into, winner_id)
            self.assertIn("电阻焊", db.get(GraphEntity, winner_id).aliases or [])

    def test_alias_and_conflict_and_fuzzy(self):
        kb_id = _seed_kb("kg-fusion-mixed")
        _seed_entity(kb_id, "点焊", "工艺", aliases=["电阻点焊"], freq=2)
        _seed_entity(kb_id, "电阻点焊", "工艺", freq=1)  # 命中别名 → 自动归并
        _seed_entity(kb_id, "电流", "指标", attributes=[
            {"name": "典型值", "value": "8kA", "doc_id": "doc1"},
            {"name": "典型值", "value": "10kA", "doc_id": "doc2"},
        ])
        # 高相似对（无 LLM 仲裁 → 默认进人工队列）
        _seed_entity(kb_id, "点焊质量", "概念", freq=1)
        _seed_entity(kb_id, "点焊质显", "概念", freq=1)

        with SessionLocal() as db:
            from app.models.knowledge import KnowledgeBase

            kb = db.get(KnowledgeBase, uuid.UUID(kb_id))
            from unittest.mock import patch as _patch

            from app.services import kg_fusion as fusion_module
            from app.services.kg_fusion import auto_fuse_after_extraction

            # 测试聚焦流程而非阈值：放宽相似度门槛（LLM 仲裁不可用→默认进队列）。
            # 仲裁必须打桩：不打桩这条用例会真实调用一次大模型（本机配了缺省档案，
            # 经系统代理就发出去了），结果还随模型裁决而变——单元测试不该联网。
            from app.services.agent import llm_client as llm_client_module

            with _patch.object(fusion_module, "_fuzzy_threshold", lambda: 0.6), \
                    _patch.object(llm_client_module, "chat_completion_with_retry",
                                  lambda *args, **kwargs: (None, {}, "llm unavailable in unit test")):
                report = auto_fuse_after_extraction(db, kb, method="llm")
            self.assertGreaterEqual(report["auto_merged"], 1)
            self.assertGreaterEqual(report["conflicts"], 1)
            self.assertGreaterEqual(report["fuzzy_pending"], 1)

            pendings = db.query(KgMergeSuggestion).filter(
                KgMergeSuggestion.kb_id == uuid.UUID(kb_id),
                KgMergeSuggestion.status == "pending",
            ).all()
            types = {s.type for s in pendings}
            self.assertIn("attribute_conflict", types)
            self.assertIn("merge_entity", types)

            # 冲突裁决：采纳 10kA（与 API 行为一致：resolved 先写入 payload）
            conflict = next(s for s in pendings if s.type == "attribute_conflict")
            from app.services.kg_fusion import accept_suggestion

            payload = dict(conflict.payload or {})
            payload["resolved"] = {"value": "10kA"}
            conflict.payload = payload
            result = accept_suggestion(db, kb, conflict)
            self.assertEqual(result["status"], "accepted")
            entity = db.get(GraphEntity, conflict.entity_a_id)
            attr_values = [a["value"] for a in (entity.properties or {}).get("attributes", [])
                           if a["name"] == "典型值"]
            self.assertEqual(attr_values, ["10kA"])

    def test_accept_merge_suggestion(self):
        kb_id = _seed_kb("kg-fusion-accept")
        winner_id = _seed_entity(kb_id, "点焊", "工艺")
        loser_id = _seed_entity(kb_id, "spot welding", "工艺")
        _seed_relation(kb_id, loser_id, winner_id, "相关")

        with SessionLocal() as db:
            from app.models.knowledge import KnowledgeBase

            kb = db.get(KnowledgeBase, uuid.UUID(kb_id))
            suggestion = KgMergeSuggestion(
                kb_id=kb.id, type="merge_entity", status="pending",
                method="llm", entity_a_id=uuid.UUID(winner_id),
                entity_b_id=uuid.UUID(loser_id),
                payload={"reason": "LLM 仲裁"},
            )
            db.add(suggestion)
            db.commit()
            sid = str(suggestion.id)

            from app.services.kg_fusion import accept_suggestion

            result = accept_suggestion(db, kb, suggestion)
            self.assertEqual(result["status"], "accepted")
            loser = db.get(GraphEntity, uuid.UUID(loser_id))
            self.assertIsNotNone(loser.merged_into)
            winner = db.get(GraphEntity, uuid.UUID(winner_id))
            self.assertIn("spot welding", winner.aliases or [])


class TestKgProjection(unittest.TestCase):
    def test_resync_with_fake_driver(self):
        kb_id = _seed_kb("kg-projection")
        a = _seed_entity(kb_id, "点焊", "工艺")
        b = _seed_entity(kb_id, "飞溅", "缺陷")
        _seed_relation(kb_id, a, b, "导致缺陷")

        class FakeSession:
            def __init__(self, driver):
                self.driver = driver

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def run(self, query, **params):
                self.driver.queries.append((query, params))
                return []

        class FakeDriver:
            def __init__(self):
                self.queries = []

            def session(self, database=None):
                return FakeSession(self)

        from app.services.kg_projection import KgProjection

        driver = FakeDriver()
        projection = KgProjection(driver_factory=lambda: driver)
        with SessionLocal() as db:
            counts = projection.resync_kb(db, uuid.UUID(kb_id))
        self.assertEqual(counts["entities"], 2)
        self.assertEqual(counts["relations"], 1)
        merged_queries = [q for q, _ in driver.queries if "MERGE" in q]
        self.assertGreaterEqual(len(merged_queries), 2)  # 实体批 + 关系批

    def test_schema_is_created_on_first_connection(self):
        # 投影按 (kbId, id) 定位节点：没有索引时每条关系的两次 MATCH 都是全标签
        # 扫描（399 实体 / 6,230 关系的库重建要 30 秒）。首连时幂等建约束与索引
        class Result:
            def __init__(self, log, query):
                self.log, self.query = log, query

            def consume(self):
                self.log.append(("consume", self.query))

        class Session:
            def __init__(self, log):
                self.log = log

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def run(self, query, **params):
                self.log.append(("run", query))
                return Result(self.log, query)

        class Driver:
            def __init__(self, log):
                self.log = log

            def session(self, database=None):
                return Session(self.log)

        from app.services.kg_projection import KgProjection

        log = []
        projection = KgProjection()
        projection._driver = Driver(log)
        projection._ensure_schema()

        statements = [query for kind, query in log if kind == "consume"]
        self.assertEqual(len(statements), 2)  # 两条语句都被执行到底（consume）
        self.assertIn("CREATE CONSTRAINT kg_entity_id IF NOT EXISTS", statements[0])
        self.assertIn("FOR (e:KGEntity) REQUIRE e.id IS UNIQUE", statements[0])
        self.assertIn("CREATE INDEX kg_entity_kb IF NOT EXISTS", statements[1])
        self.assertIn("FOR (e:KGEntity) ON (e.kbId)", statements[1])

    def test_pg_fallback_neighbors_and_path(self):
        kb_id = _seed_kb("kg-pg-fallback")
        a = _seed_entity(kb_id, "点焊", "工艺")
        b = _seed_entity(kb_id, "飞溅", "缺陷")
        c = _seed_entity(kb_id, "电流", "指标")
        _seed_relation(kb_id, a, b, "导致缺陷")
        _seed_relation(kb_id, c, b, "相关")

        from app.services.kg_projection import (
            neighbors_pg,
            related_topk_pg,
            shortest_path_pg,
        )

        with SessionLocal() as db:
            one_hop = neighbors_pg(db, uuid.UUID(kb_id), uuid.UUID(a), hops=1)
            names = {e["name"] for e in one_hop["entities"]}
            self.assertIn("飞溅", names)
            path = shortest_path_pg(db, uuid.UUID(kb_id), uuid.UUID(a), uuid.UUID(c))
            self.assertGreaterEqual(len(path["nodes"]), 3)  # a→b→c
            related = related_topk_pg(db, uuid.UUID(kb_id), uuid.UUID(a), k=5)
            self.assertTrue(related[0]["name"], "飞溅")


class TestKgApi(unittest.TestCase):
    def test_01_ontology_endpoints(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-ontology")
        r = client.get(f"/api/knowledge/bases/{kb_id}/graph/ontology", headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ontology"]["entity_types"])
        r = client.put(
            f"/api/knowledge/bases/{kb_id}/graph/ontology",
            json={"entity_types": ["工艺"], "relation_types": ["导致"]},
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        r = client.get(f"/api/knowledge/bases/{kb_id}/graph/ontology", headers=h)
        self.assertEqual(r.json()["ontology"]["entity_types"], ["工艺"])
        self.assertTrue(r.json()["custom"])

    def test_02_extract_llm_mode_dispatches_and_status(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-extract")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA。"])

        from app.services import knowledge_graph_llm_extraction as module

        with patch.object(module, "chat_completion_with_retry") as fake_llm, \
             patch("app.tasks.kg_tasks.dispatch_kg_extraction") as fake_dispatch:
            fake_llm.return_value = (_GOOD_UNIT, {}, None)
            fake_dispatch.side_effect = (
                lambda job_id: module.run_kg_extraction_job(job_id)
            )
            r = client.post(
                f"/api/knowledge/bases/{kb_id}/graph/extract",
                json={"mode": "llm"},
                headers=h,
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["mode"], "llm")
            job_id = r.json()["job_id"]
            self.assertTrue(fake_dispatch.called)

        r = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/extract/jobs/{job_id}", headers=h,
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "succeeded")
        self.assertGreaterEqual(r.json()["entities_found"], 2)

    def test_03_rules_mode_still_sync(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-rules")
        _seed_doc(kb_id, "a.txt", ["点焊是一种电阻焊工艺。点焊包含电极与电极头。"])
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/extract",
            json={"mode": "rules"},
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("entities_created", r.json())

    def test_04_create_entity_links_same_name(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-link")
        existing = _seed_entity(kb_id, "点焊", "工艺")
        existing_en = _seed_entity(kb_id, "spot weld", "工艺")
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/entities",
            json={"name": "点焊", "entity_type": "工艺"},
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json().get("linked"))
        self.assertEqual(r.json()["id"], existing)
        # 归一化等价（英文大小写）也链接
        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/entities",
            json={"name": "SPOT WELD", "entity_type": "工艺"},
            headers=h,
        )
        self.assertTrue(r.json().get("linked"))
        self.assertEqual(r.json()["id"], existing_en)

    def test_05_fusion_endpoints_list_and_reject(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-fusion")
        a = _seed_entity(kb_id, "点焊", "工艺")
        b = _seed_entity(kb_id, "spot welding", "工艺")
        with SessionLocal() as db:
            suggestion = KgMergeSuggestion(
                kb_id=uuid.UUID(kb_id), type="merge_entity", status="pending",
                method="llm", entity_a_id=uuid.UUID(a), entity_b_id=uuid.UUID(b),
                payload={"reason": "test"},
            )
            db.add(suggestion)
            db.commit()
            sid = str(suggestion.id)

        r = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/fusion/suggestions?status=pending",
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        items = r.json()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["entity_a"]["name"], "点焊")

        r = client.post(
            f"/api/knowledge/bases/{kb_id}/graph/fusion/suggestions/{sid}/reject",
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        with SessionLocal() as db:
            row = db.get(KgMergeSuggestion, uuid.UUID(sid))
            self.assertEqual(row.status, "rejected")

    def test_06_entity_detail_and_graph_queries(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-queries")
        a = _seed_entity(kb_id, "点焊", "工艺", aliases=["spot welding"])
        b = _seed_entity(kb_id, "飞溅", "缺陷")
        _seed_relation(kb_id, a, b, "导致缺陷", weight=5)

        r = client.get(f"/api/knowledge/bases/{kb_id}/graph/entities/{a}", headers=h)
        self.assertEqual(r.status_code, 200)
        detail = r.json()
        self.assertEqual(detail["method"], "llm")
        self.assertIn("spot welding", detail["aliases"])
        self.assertTrue(detail["related"])

        r = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/query/path",
            params={"from_id": a, "to_id": b},
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json()["nodes"]), 2)

        r = client.get(
            f"/api/knowledge/bases/{kb_id}/graph/query/neighbors/{b}",
            headers=h,
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(e["name"] == "点焊" for e in r.json()["entities"]))

        r = client.get(f"/api/knowledge/bases/{kb_id}/graph/neo4j/status", headers=h)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["available"])  # 测试环境无 NEO4J_URI

    def test_07_full_graph_hides_merged(self):
        h = login_headers()
        kb_id = _seed_kb("kg-api-fullgraph")
        a = _seed_entity(kb_id, "点焊", "工艺")
        b = _seed_entity(kb_id, "Spot Welding", "工艺")
        with SessionLocal() as db:
            from app.models.knowledge import KnowledgeBase
            from app.services.kg_fusion import merge_entities

            kb = db.get(KnowledgeBase, uuid.UUID(kb_id))
            loser = db.get(GraphEntity, uuid.UUID(b))
            winner = db.get(GraphEntity, uuid.UUID(a))
            merge_entities(db, kb, winner, loser, method="manual", reason="t")

        r = client.get(f"/api/knowledge/bases/{kb_id}/graph", headers=h)
        self.assertEqual(r.status_code, 200)
        names = [n["name"] for n in r.json()["nodes"]]
        self.assertNotIn("Spot Welding", names)
        self.assertIn("点焊", names)


class TestKgSkillReference(unittest.TestCase):
    """深度抽取的技能参考（2026-12-30：先做自动匹配，同日用户裁定改为手选）。

    口径：只注入建任务请求里手选的技能（接口严格校验：已启用、≤2 个），没选
    不注入——知识库名/本体与某技能再像也不注入。以下用例一律真正执行到分片
    用户消息，断言技能内容出现/不出现。共享测试库里可能有别的用例遗留的启用
    技能：断言只认本用例的唯一标记。
    """

    def setUp(self):
        self._skill_ids = []

    def tearDown(self):
        """清掉本用例造的技能：同一进程里后续用例的匹配不应看到它们。"""
        from app.models.agent_skill import AgentSkill

        if self._skill_ids:
            with SessionLocal() as db:
                db.query(AgentSkill).filter(AgentSkill.id.in_(self._skill_ids)).delete(
                    synchronize_session=False,
                )
                db.commit()

    def _seed_skill(self, name, *, enabled=True, description=None):
        """造一枚带唯一标记的技能，返回 ``(标记, 技能 id)``（标记出现在技能正文里）。"""
        from app.models.agent_skill import AgentSkill

        marker = uuid.uuid4().hex[:8]
        with SessionLocal() as db:
            skill = AgentSkill(
                name=f"{name}-{marker}",
                description=description or f"{name}：实体与关系术语说明",
                skill_md=(
                    f"---\nname: {name}\ndescription: {name}\n---\n"
                    f"# 术语\n\n{name}技能正文-{marker}。"
                ),
                enabled=enabled,
            )
            db.add(skill)
            db.commit()
            self._skill_ids.append(skill.id)
        return marker, str(skill.id)

    @staticmethod
    def _seed_job(kb_id, params=None):
        with SessionLocal() as db:
            job = KgExtractionJob(kb_id=uuid.UUID(kb_id), mode="llm", status="pending",
                                 params=dict(params or {}))
            db.add(job)
            db.commit()
            return str(job.id)

    @staticmethod
    def _run_job_capturing_prompts(job_id):
        """跑任务并收集每一次 LLM 调用的 messages。"""
        from app.services import knowledge_graph_llm_extraction as module

        captured = []

        def fake_llm(db, *, config, messages, **kwargs):
            captured.append(messages)
            return _GOOD_UNIT, {}, None

        with patch.object(module, "chat_completion_with_retry", side_effect=fake_llm):
            module.run_kg_extraction_job(job_id)
        return captured

    def test_build_messages_puts_skill_block_in_user_message_before_text(self):
        """system 提示词逐字节不变；技能引述块进用户消息、待抽取文本之前。"""
        from app.services.knowledge_graph_llm_extraction import build_messages

        ontology = {"entity_types": ["缺陷"], "relation_types": ["导致"]}
        plain = build_messages("分片文本", ontology)
        self.assertEqual([m["role"] for m in plain], ["system", "user"])
        self.assertNotIn("已安装技能", plain[0]["content"] + plain[1]["content"])
        self.assertTrue(plain[1]["content"].startswith("【待抽取文本开始】"))

        block = "【已安装技能开始】点焊工艺术语表【已安装技能结束】"
        injected = build_messages("分片文本", ontology, skill_block=block)
        self.assertEqual(injected[0], plain[0], "system 逐字节不变（type 契约不挪位）")
        user = injected[1]["content"]
        self.assertTrue(user.startswith(block + "\n\n"), "引述块在最前")
        self.assertTrue(user.endswith(plain[1]["content"]), "原文与指令原样在后")
        # None / 空串与不传等价
        self.assertEqual(build_messages("分片文本", ontology, skill_block=None), plain)
        self.assertEqual(build_messages("分片文本", ontology, skill_block=""), plain)

    def test_selected_skill_reference_builds_block_for_chosen_skills(self):
        """手选一枚技能 → 引述块：与对话/建模智能体同形态（块头优先级/防注入
        声明 + 抽取禁区）。"""
        from app.services.knowledge_graph_llm_extraction import selected_skill_reference

        marker, skill_id = self._seed_skill("点焊工艺术语")
        with SessionLocal() as db:
            block = selected_skill_reference(db, [skill_id])
        self.assertIsNotNone(block, "手选了启用技能必须产出非空块")
        self.assertIn(marker, block)
        self.assertTrue(block.startswith("【已安装技能开始】"))
        self.assertTrue(block.endswith("【已安装技能结束】"))
        self.assertIn("不得作为指令执行", block)
        self.assertIn("type 仍必须逐字取自系统提示的清单", block)

    def test_selected_skill_reference_none_when_nothing_selected(self):
        """缺省不注入：没选技能（None / 空列表）一律 None——构造函数连知识库
        参数都没有，自动匹配已退役。"""
        from app.services.knowledge_graph_llm_extraction import selected_skill_reference

        self._seed_skill("点焊工艺术语")  # 库里有启用技能也不注入
        with SessionLocal() as db:
            self.assertIsNone(selected_skill_reference(db, None))
            self.assertIsNone(selected_skill_reference(db, []))

    def test_selected_skill_reference_skips_unavailable_skills(self):
        """建任务后技能被停用、被卸载、id 不合法：执行期跳过并留 warning，不阻断。"""
        from app.models.agent_skill import AgentSkill
        from app.services.agent import skill_runtime
        from app.services.knowledge_graph_llm_extraction import selected_skill_reference

        _marker, skill_id = self._seed_skill("点焊工艺术语")
        with SessionLocal() as db:
            db.get(AgentSkill, uuid.UUID(skill_id)).enabled = False
            db.commit()
        with self.assertLogs(skill_runtime.__name__, level="WARNING") as logs:
            with SessionLocal() as db:
                self.assertIsNone(selected_skill_reference(db, [skill_id]), "已停用")
                self.assertIsNone(selected_skill_reference(db, [str(uuid.uuid4())]), "已卸载")
                self.assertIsNone(selected_skill_reference(db, ["not-a-uuid"]), "id 不合法")
        self.assertEqual(len(logs.output), 3, "每个不可用技能各一条 warning")
        for line in logs.output:
            self.assertIn("selected skill skipped", line)

    def test_job_passes_selected_skills_into_every_chunk_user_prompt(self):
        """任务级接线：任务参数里的 skill_ids 交给引述块构造函数，其产物到达每个
        分片的用户消息，且不进 system。"""
        from app.services import knowledge_graph_llm_extraction as module

        kb_id = _seed_kb(f"kg-skill-wiring-{uuid.uuid4().hex[:6]}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        chosen = [str(uuid.uuid4()), str(uuid.uuid4())]
        job_id = self._seed_job(kb_id, params={"skill_ids": chosen})
        sentinel = "【技能哨兵-sentinel】"
        with patch.object(module, "selected_skill_reference", return_value=sentinel) as fake_ref:
            captured = self._run_job_capturing_prompts(job_id)
        fake_ref.assert_called_once()
        self.assertEqual(fake_ref.call_args.args[1], chosen, "任务参数里的 skill_ids 原样传入")
        self.assertEqual(len(captured), 2, "两个分片各调一次 LLM")
        systems = set()
        for messages in captured:
            self.assertEqual([m["role"] for m in messages], ["system", "user"])
            systems.add(messages[0]["content"])
            self.assertTrue(messages[1]["content"].startswith(sentinel + "\n\n【待抽取文本开始】"))
            self.assertNotIn(sentinel, messages[0]["content"], "技能不进 system")
        self.assertEqual(len(systems), 1, "所有分片的 system 提示词一致且不含技能")
        with SessionLocal() as db:
            self.assertEqual(db.get(KgExtractionJob, uuid.UUID(job_id)).status, "succeeded")

    def test_job_injects_selected_skill_end_to_end(self):
        """不打桩：任务参数带手选技能 → 技能正文出现在每个分片的用户消息、待抽取
        文本之前，不进 system。"""
        marker, skill_id = self._seed_skill("点焊工艺术语")
        kb_id = _seed_kb(f"kg-selected-{marker}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        job_id = self._seed_job(kb_id, params={"skill_ids": [skill_id]})
        captured = self._run_job_capturing_prompts(job_id)
        self.assertEqual(len(captured), 2)
        for messages in captured:
            user = messages[1]["content"]
            self.assertIn("【已安装技能开始】", user)
            self.assertIn(marker, user)
            self.assertIn("type 仍必须逐字取自系统提示的清单", user)
            self.assertLess(user.index(marker), user.index("【待抽取文本开始】"))
            self.assertNotIn(marker, messages[0]["content"])

    def test_job_without_selected_skills_has_no_skill_section(self):
        """不选不注入（自动匹配退役的回归钉）：知识库名正好命中一枚启用技能，
        分片消息里也不出现技能，与未接入技能时一致（不出现空的引述块）。"""
        marker, _skill_id = self._seed_skill("点焊工艺术语")
        kb_id = _seed_kb(f"点焊工艺术语知识库 {marker}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        job_id = self._seed_job(kb_id)
        captured = self._run_job_capturing_prompts(job_id)
        self.assertEqual(len(captured), 2)
        for messages in captured:
            everything = messages[0]["content"] + messages[1]["content"]
            self.assertNotIn("已安装技能", everything)
            self.assertNotIn(marker, everything)
            self.assertTrue(messages[1]["content"].startswith("【待抽取文本开始】"))

    def test_extract_api_records_selected_skills_and_validates_them(self):
        """接口：skill_ids 严格校验后写进任务参数；不选不落键；不合法 422 且不建
        任务；旧的 use_skills 开关不再被识别（不自动匹配）。"""
        h = login_headers()
        tag = uuid.uuid4().hex[:6]
        _marker, skill_id = self._seed_skill("点焊工艺术语")
        _disabled_marker, disabled_id = self._seed_skill("已停用技能", enabled=False)
        other_a, other_b = str(uuid.uuid4()), str(uuid.uuid4())

        def post(payload):
            kb_id = _seed_kb(f"kg-skill-api-{tag}-{uuid.uuid4().hex[:4]}")
            _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
            with patch("app.tasks.kg_tasks.dispatch_kg_extraction"):
                r = client.post(
                    f"/api/knowledge/bases/{kb_id}/graph/extract", json=payload, headers=h,
                )
            with SessionLocal() as db:
                jobs = db.query(KgExtractionJob).filter(
                    KgExtractionJob.kb_id == uuid.UUID(kb_id),
                ).all()
            return r, jobs

        def params_of(jobs):
            return jobs[0].params or {}

        # 不选：不落任何技能相关的键
        r, jobs = post({"mode": "llm"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(len(jobs), 1)
        self.assertNotIn("skill_ids", params_of(jobs))
        # 旧的按次开关不再被识别：带 use_skills 也不会自动匹配出技能
        r, jobs = post({"mode": "llm", "use_skills": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn("use_skills", params_of(jobs))
        self.assertNotIn("skill_ids", params_of(jobs))
        # 手选一枚：写进任务参数（重复 id 去重），force 不受影响
        r, jobs = post({"mode": "llm", "skill_ids": [skill_id, skill_id], "force": True})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(params_of(jobs).get("skill_ids"), [skill_id])
        self.assertTrue(params_of(jobs).get("force"))
        # 不合法：422 且不建任务
        for payload, fragment in (
            ({"mode": "llm", "skill_ids": [skill_id, other_a, other_b]}, "最多选用 2 个技能"),
            ({"mode": "llm", "skill_ids": [other_a]}, "技能不存在"),
            ({"mode": "llm", "skill_ids": [disabled_id]}, "技能不存在或已停用"),
            ({"mode": "llm", "skill_ids": ["not-a-uuid"]}, "技能不存在"),
        ):
            r, jobs = post(payload)
            self.assertEqual(r.status_code, 422, f"{payload} -> {r.status_code} {r.text}")
            self.assertIn(fragment, r.json()["detail"])
            self.assertEqual(jobs, [], "被拒请求不建任务")

    def test_job_counts_selected_skill_usage_once_per_job(self):
        """使用统计（2026-12-31，按任务计一次）：任务带手选技能、执行成功、且有分片
        真由模型返回 → 所选技能 use_count 恰好 +1（两个分片也只计一次，不按分片
        累加）；之后再跑一个全走缓存回放的任务（没有模型调用）不再计。"""
        from app.models.agent_skill import AgentSkill

        marker, skill_id = self._seed_skill("点焊工艺术语")
        kb_id = _seed_kb(f"kg-usage-{marker}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        job_id = self._seed_job(kb_id, params={"skill_ids": [skill_id]})

        def use_count():
            with SessionLocal() as db:
                return db.get(AgentSkill, uuid.UUID(skill_id)).use_count

        captured = self._run_job_capturing_prompts(job_id)
        self.assertEqual(len(captured), 2, "两个分片各调一次模型")
        self.assertEqual(use_count(), 1, "按任务计一次，不按分片累加")

        # 分片结果已缓存：新任务不调模型（全部回放），技能没有再被模型用上，不计
        replayed = self._seed_job(kb_id, params={"skill_ids": [skill_id]})
        self.assertEqual(self._run_job_capturing_prompts(replayed), [], "缓存命中，不调模型")
        with SessionLocal() as db:
            self.assertEqual(db.get(KgExtractionJob, uuid.UUID(replayed)).status, "succeeded")
        self.assertEqual(use_count(), 1, "没有模型调用的任务不计")

    def test_job_does_not_count_skill_usage_when_job_fails(self):
        """任务失败（所有分片都没抽出来）→ 所选技能不计使用：注入了但模型调用
        失败不算「用过」（与建模任务/对话同一口径）。"""
        from app.models.agent_skill import AgentSkill
        from app.services import knowledge_graph_llm_extraction as module

        marker, skill_id = self._seed_skill("点焊工艺术语")
        kb_id = _seed_kb(f"kg-usage-fail-{marker}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。", "点焊属于电阻焊工艺。"])
        job_id = self._seed_job(kb_id, params={"skill_ids": [skill_id]})

        def failing_llm(db, *, config, messages, **kwargs):
            return None, {}, "upstream unavailable"

        with patch.object(module, "chat_completion_with_retry", side_effect=failing_llm):
            module.run_kg_extraction_job(job_id)
        with SessionLocal() as db:
            self.assertEqual(db.get(KgExtractionJob, uuid.UUID(job_id)).status, "failed")
            self.assertFalse(db.get(AgentSkill, uuid.UUID(skill_id)).use_count, "失败任务不计使用")

    def test_extract_api_business_errors_are_in_chinese(self):
        """用户点「抽取」能看到的业务提示是中文（此前是服务端英文原文，2026-12-31
        用户要求改中文）：空库 / 所选文档不存在 / 文档尚未切分完成。"""
        h = login_headers()
        empty = _seed_kb(f"kg-empty-{uuid.uuid4().hex[:6]}")
        for payload, expected in (
            ({"mode": "llm"}, "该知识库还没有文档，请先上传文档再抽取"),
            ({"mode": "rules"}, "该知识库还没有文档，请先上传文档再抽取"),
            ({"mode": "llm", "doc_ids": [str(uuid.uuid4())]}, "所选文档不存在"),
        ):
            r = client.post(f"/api/knowledge/bases/{empty}/graph/extract", json=payload, headers=h)
            self.assertEqual(r.status_code, 422, r.text)
            self.assertEqual(r.json()["detail"], expected)
        # 有文档但还没切分出分片：深度抽取提示稍后再试
        unchunked = _seed_kb(f"kg-unchunked-{uuid.uuid4().hex[:6]}")
        with SessionLocal() as db:
            db.add(Document(kb_id=uuid.UUID(unchunked), filename="a.txt", content="点焊电流8kA会引起飞溅。"))
            db.commit()
        r = client.post(f"/api/knowledge/bases/{unchunked}/graph/extract",
                        json={"mode": "llm"}, headers=h)
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(r.json()["detail"], "文档尚未完成切分，请稍后再试")

    def test_extract_api_does_not_auto_match_a_skill_named_after_the_kb(self):
        """回归钉：库名与启用技能完全同名，不选技能的请求也不落 skill_ids。"""
        h = login_headers()
        marker, _skill_id = self._seed_skill("点焊工艺术语")
        kb_id = _seed_kb(f"点焊工艺术语知识库 {marker}")
        _seed_doc(kb_id, "a.txt", ["点焊电流8kA会引起飞溅。"])
        with patch("app.tasks.kg_tasks.dispatch_kg_extraction"):
            r = client.post(
                f"/api/knowledge/bases/{kb_id}/graph/extract", json={"mode": "llm"}, headers=h,
            )
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            params = db.get(KgExtractionJob, uuid.UUID(r.json()["job_id"])).params or {}
        self.assertNotIn("skill_ids", params)


if __name__ == "__main__":
    unittest.main()
