"""Persistent source controls, company watchlist and structured provenance.

Revision ID: e702_discovery
Revises: e701_internship
"""
from alembic import op
import sqlalchemy as sa
revision = "e702_discovery"
down_revision = "e701_internship"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("discovery_sources",sa.Column("key",sa.String(80),primary_key=True),
        sa.Column("enabled",sa.Boolean(),nullable=False),sa.Column("config",sa.JSON(),nullable=False),
        *[sa.Column(n,sa.Integer(),nullable=False) for n in ["requests_per_minute","concurrency","timeout_seconds","retries","failure_threshold","recovery_seconds","failures"]],
        sa.Column("requests_per_hour",sa.Float(),nullable=False),sa.Column("request_times",sa.JSON(),nullable=False),
        *[sa.Column(n,sa.DateTime(timezone=True)) for n in ["cooldown_until","lease_until","last_success_at","last_failure_at"]],
        sa.Column("last_error",sa.Text()),sa.Column("updated_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False))
    op.create_table("import_batches",sa.Column("id",sa.Integer(),primary_key=True),sa.Column("kind",sa.String(30),nullable=False),sa.Column("status",sa.String(30),nullable=False),sa.Column("rows",sa.JSON(),nullable=False),sa.Column("errors",sa.JSON(),nullable=False),sa.Column("summary",sa.JSON(),nullable=False),sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),sa.Column("confirmed_at",sa.DateTime(timezone=True)))
    for n,t in {"careers_url":sa.String(1000),"board_provider":sa.String(40),"board_identifier":sa.String(120),"last_check_error":sa.Text(),"last_checked_at":sa.DateTime(timezone=True),"last_success_at":sa.DateTime(timezone=True)}.items():op.add_column("companies",sa.Column(n,t))
    op.add_column("companies",sa.Column("watch_enabled",sa.Boolean(),nullable=False,server_default=sa.false()))
    op.add_column("companies",sa.Column("check_frequency_minutes",sa.Integer(),nullable=False,server_default="1440"))
    op.create_index("ix_companies_board_provider","companies",["board_provider"])
    op.add_column("automation_runs",sa.Column("source_key",sa.String(80)))
    op.add_column("automation_runs",sa.Column("metrics",sa.JSON()))
    op.create_index("ix_automation_runs_source_key","automation_runs",["source_key"])
    for n,t in {"external_id":sa.String(500),"original_url":sa.String(1000),"canonical_url":sa.String(1000),"source_title":sa.String(300),"last_seen_at":sa.DateTime(timezone=True),"last_verified_at":sa.DateTime(timezone=True),"source_status":sa.String(30),"source_data":sa.JSON(),"description_hash":sa.String(64)}.items():op.add_column("opportunity_evidence",sa.Column(n,t))
    op.create_index("uq_source_record_identity","opportunity_evidence",["source","external_id"],unique=True,postgresql_where=sa.text("evidence_type = 'source_record'"))


def downgrade():
    op.drop_index("uq_source_record_identity",table_name="opportunity_evidence")
    for n in ["external_id","original_url","canonical_url","source_title","last_seen_at","last_verified_at","source_status","source_data","description_hash"]:op.drop_column("opportunity_evidence",n)
    op.drop_index("ix_automation_runs_source_key",table_name="automation_runs")
    for n in ["source_key","metrics"]:op.drop_column("automation_runs",n)
    op.drop_index("ix_companies_board_provider",table_name="companies")
    for n in ["careers_url","board_provider","board_identifier","last_check_error","last_checked_at","last_success_at","watch_enabled","check_frequency_minutes"]:op.drop_column("companies",n)
    op.drop_table("import_batches");op.drop_table("discovery_sources")
