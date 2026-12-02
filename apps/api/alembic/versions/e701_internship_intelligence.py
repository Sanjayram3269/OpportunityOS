"""Add internship metadata and profile preferences without changing existing rows.

Revision ID: e701_internship
Revises: d6e7f8g9h0i1
"""
from alembic import op
import sqlalchemy as sa

revision = "e701_internship"
down_revision = "d6e7f8g9h0i1"
branch_labels = None
depends_on = None

STRINGS = {"department": 100, "subdepartment": 100, "location": 300, "country": 80,
           "arrangement": 20, "remote_scope": 30, "eligibility_status": 30,
           "joining_month": 7, "compensation_status": 30, "compensation_currency": 3,
           "compensation_frequency": 20, "compensation_verification": 30,
           "source_name": 100, "verification_status": 30}
DATES = ["start_date", "end_date", "application_opens_at", "last_verified_at", "last_seen_at"]
INDEXED = ["department", "country", "arrangement", "joining_month", "compensation_status", "source_name"]


def upgrade():
    op.add_column("profiles", sa.Column("internship_preferences", sa.JSON(), nullable=True))
    op.add_column("notifications", sa.Column("snoozed_until", sa.DateTime(timezone=True), nullable=True))
    for name, size in STRINGS.items():
        op.add_column("opportunities", sa.Column(name, sa.String(size), nullable=True))
    for name in DATES:
        op.add_column("opportunities", sa.Column(name, sa.DateTime(timezone=True), nullable=True))
    for name in ["eligibility_text", "compensation_text", "user_notes"]:
        op.add_column("opportunities", sa.Column(name, sa.Text(), nullable=True))
    for name in ["eligible_countries", "requirements", "intelligence"]:
        op.add_column("opportunities", sa.Column(name, sa.JSON(), nullable=True))
    for name in ["compensation_min", "compensation_max"]:
        op.add_column("opportunities", sa.Column(name, sa.Numeric(16, 2), nullable=True))
    op.add_column("opportunities", sa.Column("duration_weeks", sa.Float(), nullable=True))
    for name in ["saved", "archived", "interesting"]:
        op.add_column("opportunities", sa.Column(name, sa.Boolean(), nullable=False, server_default=sa.false()))
    for name in INDEXED:
        op.create_index(f"ix_opportunities_{name}", "opportunities", [name])
    op.create_index("ix_internship_feed", "opportunities", ["type", "archived", "joining_month"])
    op.create_index("ix_evidence_source_external", "opportunity_evidence", ["source", "evidence_type"])


def downgrade():
    op.drop_column("notifications", "snoozed_until")
    op.drop_index("ix_evidence_source_external", table_name="opportunity_evidence")
    op.drop_index("ix_internship_feed", table_name="opportunities")
    for name in INDEXED:
        op.drop_index(f"ix_opportunities_{name}", table_name="opportunities")
    for name in list(STRINGS) + DATES + ["eligibility_text", "compensation_text", "user_notes", "eligible_countries", "requirements", "intelligence", "compensation_min", "compensation_max", "duration_weeks", "saved", "archived", "interesting"]:
        op.drop_column("opportunities", name)
    op.drop_column("profiles", "internship_preferences")
