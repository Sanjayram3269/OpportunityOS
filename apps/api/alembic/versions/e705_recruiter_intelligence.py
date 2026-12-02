"""Add research history and optional CRM metadata to existing records."""
from alembic import op
import sqlalchemy as sa

revision = "e705_recruiter_intelligence"
down_revision = "e704_applications"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "company_research",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("topic", sa.String(50), nullable=False),
        sa.Column("source_url", sa.String(1000), nullable=False),
        sa.Column("source_title", sa.String(250), nullable=False),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("method", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_company_research_company_id", "company_research", ["company_id"])
    op.add_column("leads", sa.Column("intelligence", sa.JSON(), nullable=True))
    op.add_column("messages", sa.Column("review_packet", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("messages", "review_packet")
    op.drop_column("leads", "intelligence")
    op.drop_table("company_research")
