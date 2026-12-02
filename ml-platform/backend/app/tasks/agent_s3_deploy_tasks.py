"""智能体 S3 冠军直部署任务（2026-12-01 段错误 P1 根修）。

部署链（注册→ONNX 转换→批准→部署→启动）在 uvicorn 进程内执行曾三次确定性
段错误杀掉 worker（仅 HTTP 现场、独立进程/线程探针全通、根因未定位）——现
挪到 celery worker 执行：web 端点只入队并落「部署中」标记，前端轮询
/cast-deployment/current 恢复状态（锚=deployed / s3_error=failed / 标记=running）。
"""

import json
import threading
import uuid as uuid_module
from types import SimpleNamespace

from app.config import settings
from app.tasks.celery_app import celery_app


def enqueue_deploy_s3_champion(recipe_id, project_id, run_id, champion_artifact_id, actor_id):
    args = (str(recipe_id), str(project_id), str(run_id), str(champion_artifact_id), str(actor_id))
    if settings.task_backend == "celery":
        return deploy_s3_champion_task.delay(*args)
    threading.Thread(target=deploy_s3_champion_task.run, args=args, daemon=True).start()
    return SimpleNamespace(id=str(uuid_module.uuid4()))


@celery_app.task(bind=True, name="ml_platform.deploy_s3_champion")
def deploy_s3_champion_task(self, recipe_id: str, project_id: str, run_id: str,
                            champion_artifact_id: str, actor_id: str):
    del self
    worker_id = f"s3-deploy:{recipe_id}"
    from app.database import SessionLocal
    from app.models.agent_run import AgentRun
    from app.models.recipe import PipelineRecipe
    from app.services.agent.recipe import get_current_version, update_recipe
    from app.services.agent.s3_deploy import deploy_s3_champion

    db = SessionLocal()
    try:
        recipe_row = db.get(PipelineRecipe, uuid_module.UUID(recipe_id))
        run_row = db.get(AgentRun, uuid_module.UUID(run_id))
        if recipe_row is None or run_row is None:
            return {"status": "failed", "error": "RECIPE_OR_RUN_NOT_FOUND"}
        deployment_id = deploy_s3_champion(
            db, project_uuid=uuid_module.UUID(project_id),
            champion_artifact_id=champion_artifact_id,
            actor_id=uuid_module.UUID(actor_id),
            recipe_row=recipe_row, run_row=run_row,
        )
        return {"status": "deployed", "deployment_id": deployment_id}
    except Exception as error:
        # 失败落配方元数据（前端轮询 current 据此显示 failed+原因），可重试。
        db.rollback()
        code = getattr(error, "code", None) or type(error).__name__
        message = str(error)[:300]
        try:
            version_row = get_current_version(db, recipe_row.id)
            updated = dict(version_row.content_json or {})
            cast_meta = dict(updated.get("cast_deployment") or {})
            cast_meta["s3_error"] = f"{code}: {message}"
            cast_meta.pop("s3_deploy_started", None)
            updated["cast_deployment"] = cast_meta
            update_recipe(db, recipe_row.id, content=updated,
                          change_note=f"s3 deploy failed: {code}")
        except Exception:  # noqa: BLE001 - 落锚失败不留死锁标记
            pass
        return {"status": "failed", "error": code, "message": message}
    finally:
        db.close()
