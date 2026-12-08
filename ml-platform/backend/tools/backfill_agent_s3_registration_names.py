# -*- coding: utf-8 -*-
"""存量 agent-s3-* 注册模型命名回填（2026-12-08 用户反馈一次性数据修）。

新部署链（s3_deploy.deploy_s3_champion）注册名已带语义（agent-s3-{run8} -
{固化配方名} - {算法中文名}，描述带任务类型/配方/目标列）；本脚本把存量
旧名（agent-s3-{run8}）按同一规则回填。引用走 UUID 外键（部署/服务化绑
定 RegisteredModel.id），改名不影响任何引用。

溯源链（每条注册）：
  最新 ModelVersion.source_model_library_id → ModelLibrary（backbone=算法键）
  → model_artifact metadata（algorithm / run_id）
  → AgentRun（task_type via guidance_json / target_column）
  → PipelineRecipeVersion.content_json.cast_deployment.s3_run_id == run_id
    的配方 → PipelineRecipe.name（固化配方名）

用法：python tools/backfill_agent_s3_registration_names.py [--apply]
缺省 dry-run（只打印将变更的行）；--apply 才写库。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

_OLD_NAME = re.compile(r"^agent-s3-[0-9a-f]{8}$")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="写库（缺省 dry-run）")
    args = parser.parse_args()

    from app.database import SessionLocal
    from app.models.agent_run import AgentRun
    from app.models.model_library import ModelLibrary
    from app.models.model_registry import ModelVersion, RegisteredModel
    from app.models.recipe import PipelineRecipe, PipelineRecipeVersion
    from app.services.agent.s3_deploy import (
        _ALGORITHM_LABELS,
        _registered_name_and_description,
    )

    db = SessionLocal()
    changed = skipped = 0
    try:
        rows = (
            db.query(RegisteredModel)
            .filter(RegisteredModel.name.like("agent-s3-%"))
            .order_by(RegisteredModel.created_at)
            .all()
        )
        for registered in rows:
            if not _OLD_NAME.match(str(registered.name or "")):
                continue  # 已是新名/非本链形态
            version = (
                db.query(ModelVersion)
                .filter(ModelVersion.registered_model_id == registered.id)
                .order_by(ModelVersion.created_at.desc())
                .first()
            )
            library_id = getattr(version, "source_model_library_id", None)
            library = db.get(ModelLibrary, library_id) if library_id else None
            artifact_meta = {}
            if library is not None and library.model_artifact_id is not None:
                from app.services.artifact_service import build_artifact_service

                try:
                    artifact = build_artifact_service(db).resolve(
                        library.model_artifact_id, registered.project_id,
                        expected_type="model",
                    )
                    artifact_meta = dict(artifact.metadata_ or {})
                except Exception as error:  # noqa: BLE001 - 工件缺失按空元数据回填
                    print(f"  ! artifact resolve failed for {registered.name}: {error}")
            algorithm_key = str(artifact_meta.get("algorithm") or getattr(library, "backbone", "") or "")
            algorithm_label = _ALGORITHM_LABELS.get(algorithm_key, algorithm_key or "S3 冠军")
            run_id = str(artifact_meta.get("run_id") or "")
            run_row = db.get(AgentRun, run_id) if run_id else None
            task_label = "无监督"
            target_column = ""
            if run_row is not None:
                task_label = (
                    "无监督"
                    if str(((run_row.guidance_json or {}).get("task_type")) or "supervised") == "anomaly"
                    else "有监督"
                )
                target_column = str(run_row.target_column or "")
            recipe_name = ""
            if run_id:
                # cast_meta.s3_run_id 随部署锚留档（s3_deploy 写入）——数据量
                # 小，Python 侧遍历（JSON 操作符双库方言不兼容，Py 遍历最稳）
                recipe_versions = (
                    db.query(PipelineRecipeVersion.recipe_id, PipelineRecipeVersion.content_json)
                    .all()
                )
                recipes_by_id = {
                    row.id: row.name
                    for row in db.query(PipelineRecipe).all()
                }
                for version_recipe_id, content in recipe_versions:
                    cast_meta = dict((content or {}).get("cast_deployment") or {})
                    if str(cast_meta.get("s3_run_id") or "") == run_id:
                        recipe_name = str(recipes_by_id.get(version_recipe_id) or "")
                        break
            new_name, description = _registered_name_and_description(
                run_id or str(registered.id), recipe_name, algorithm_label,
                task_label, target_column,
            )
            conflict = (
                db.query(RegisteredModel)
                .filter(
                    RegisteredModel.project_id == registered.project_id,
                    RegisteredModel.name == new_name,
                    RegisteredModel.id != registered.id,
                )
                .one_or_none()
            )
            if conflict is not None:
                print(f"  = skip (name conflict): {registered.name} -> {new_name}")
                skipped += 1
                continue
            print(f"  {registered.name}  ->  {new_name}")
            print(f"      description: {description}")
            if args.apply:
                registered.name = new_name
                registered.description = description
                db.commit()
            changed += 1
        if not args.apply:
            print(f"DRY-RUN: {changed} 行待回填，{skipped} 行跳过——加 --apply 写库")
        else:
            print(f"DONE: {changed} 行回填，{skipped} 行跳过")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
