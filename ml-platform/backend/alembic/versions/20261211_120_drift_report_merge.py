# -*- coding: utf-8 -*-
"""漂移报告同因合并（occurrence_count / signal_signature / last_seen_at）。

2026-12-11 用户裁定「这种重复的要合并」：调度器每 5 分钟重扫一次，判定结果
没变（同部署+同级别+同特征信号集）也会每轮落一条一模一样的报告——演示数据
在 24h 窗口里漂一整天，监控页就堆几十页同一个问题（实测 62 条）。

本迁移：①加三列（触发次数/信号签名/最近确认时间）；②给存量报告回填签名；
③把存量「同部署+同签名」的报告归并成一条（保留最早一条作主记录，触发次数
累加，最近确认时间/结束时间/样本数取最新一轮），其余删除——升级完成后监控
页即是合并后的视图，无需手工清理。
"""
from alembic import op
import sqlalchemy as sa

revision = "20261211_120"
down_revision = "20261202_119"
branch_labels = None
depends_on = None


def _backfill_and_merge(connection) -> None:
    reports = sa.table(
        "drift_reports",
        sa.column("id", sa.Uuid),
        sa.column("deployment_id", sa.Uuid),
        sa.column("level", sa.String),
        sa.column("sample_count", sa.Integer),
        sa.column("started_at", sa.DateTime),
        sa.column("ended_at", sa.DateTime),
        sa.column("created_at", sa.DateTime),
        sa.column("occurrence_count", sa.Integer),
        sa.column("signal_signature", sa.String),
        sa.column("last_seen_at", sa.DateTime),
    )
    features = sa.table(
        "drift_report_features",
        sa.column("report_id", sa.Uuid),
        sa.column("feature_name", sa.String),
        sa.column("signal_kind", sa.String),
    )
    rows = connection.execute(sa.select(
        reports.c.id, reports.c.deployment_id, reports.c.level,
        reports.c.sample_count, reports.c.ended_at, reports.c.created_at,
    ).order_by(reports.c.created_at.asc(), reports.c.id.asc())).mappings().all()
    feature_rows = connection.execute(sa.select(
        features.c.report_id, features.c.feature_name, features.c.signal_kind,
    )).mappings().all()
    signals_by_report: dict = {}
    for item in feature_rows:
        signals_by_report.setdefault(item["report_id"], []).append(
            f"{item['feature_name']}:{item['signal_kind']}",
        )
    groups: dict = {}
    for row in rows:
        signature = (
            f"{row['level']}|{','.join(sorted(signals_by_report.get(row['id'], [])))}"
        )[:512]
        connection.execute(
            reports.update().where(reports.c.id == row["id"]).values(
                signal_signature=signature,
                occurrence_count=1,
                last_seen_at=row["created_at"],
            ),
        )
        key = (str(row["deployment_id"]) if row["deployment_id"] else None, signature)
        groups.setdefault(key, []).append({**row, "signature": signature})
    # 同部署+同签名：保留最早一条（首见时间不变），次数累加，最新一轮的
    # 结束时间/样本数覆盖——与扫描合并语义一致
    for group in groups.values():
        if len(group) <= 1:
            continue
        keep, latest = group[0], group[-1]
        connection.execute(
            reports.update().where(reports.c.id == keep["id"]).values(
                occurrence_count=len(group),
                last_seen_at=latest["created_at"],
                ended_at=latest["ended_at"],
                sample_count=latest["sample_count"],
            ),
        )
        for stale in group[1:]:
            connection.execute(
                features.delete().where(features.c.report_id == stale["id"]),
            )
            connection.execute(
                reports.delete().where(reports.c.id == stale["id"]),
            )


def upgrade() -> None:
    with op.batch_alter_table("drift_reports") as batch:
        batch.add_column(sa.Column(
            "occurrence_count", sa.Integer(), nullable=False, server_default=sa.text("1"),
        ))
        batch.add_column(sa.Column("signal_signature", sa.String(length=512), nullable=True))
        batch.add_column(sa.Column("last_seen_at", sa.DateTime(), nullable=True))
    op.create_index(
        "ix_drift_reports_deployment_signature",
        "drift_reports",
        ["deployment_id", "signal_signature"],
    )
    _backfill_and_merge(op.get_bind())


def downgrade() -> None:
    op.drop_index("ix_drift_reports_deployment_signature", table_name="drift_reports")
    with op.batch_alter_table("drift_reports") as batch:
        batch.drop_column("last_seen_at")
        batch.drop_column("signal_signature")
        batch.drop_column("occurrence_count")
