"""Store Phase 4 preparation, approval and manual submission evidence."""
from alembic import op
import sqlalchemy as sa

revision = "e704_applications"
down_revision = "e703_resume"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "application_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("approver", sa.String(50), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_application_reviews_application_id", "application_reviews", ["application_id"])
    op.create_table(
        "application_preparations",
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("draft", sa.JSON(), nullable=False),
        sa.Column("reviewed_hash", sa.String(64)),
        sa.Column("approved_review_id", sa.Integer(), sa.ForeignKey("application_reviews.id", ondelete="SET NULL")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_table(
        "application_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("application_id", sa.Integer(), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("review_id", sa.Integer(), sa.ForeignKey("application_reviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("key", sa.String(64), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("receipt", sa.JSON()),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("application_id", name="uq_application_submission_application"),
    )


def downgrade():
    op.drop_table("application_submissions")
    op.drop_table("application_preparations")
    op.drop_table("application_reviews")
