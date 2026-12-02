from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, Text, func,Index, JSON, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OpportunityEvidence(Base):
    __tablename__ = "opportunity_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)

    opportunity_id: Mapped[int] = mapped_column(
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    evidence_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    weight: Mapped[float | None] = mapped_column(
        Float,
    )
    external_id: Mapped[str | None] = mapped_column(String(500))
    original_url: Mapped[str | None] = mapped_column(String(1000))
    canonical_url: Mapped[str | None] = mapped_column(String(1000))
    source_title: Mapped[str | None] = mapped_column(String(300))
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_status: Mapped[str | None] = mapped_column(String(30))
    source_data: Mapped[dict | None] = mapped_column(JSON)
    description_hash: Mapped[str | None] = mapped_column(String(64))

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

Index("ix_opportunity_evidence_opportunity_id", OpportunityEvidence.opportunity_id)
Index("ix_evidence_source_external", OpportunityEvidence.source, OpportunityEvidence.evidence_type)
Index("uq_source_record_identity", OpportunityEvidence.source, OpportunityEvidence.external_id, unique=True,
      postgresql_where=text("evidence_type = 'source_record'"))
