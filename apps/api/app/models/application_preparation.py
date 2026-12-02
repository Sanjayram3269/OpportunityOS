"""Preparation data, immutable reviews, and durable manual submission records."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ApplicationPreparation(Base):
    __tablename__ = "application_preparations"

    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(30), default="DRAFT")
    draft: Mapped[dict] = mapped_column(JSON, default=dict)
    reviewed_hash: Mapped[str | None] = mapped_column(String(64))
    approved_review_id: Mapped[int | None] = mapped_column(
        ForeignKey("application_reviews.id", ondelete="SET NULL")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ApplicationReview(Base):
    __tablename__ = "application_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    snapshot: Mapped[dict] = mapped_column(JSON)
    digest: Mapped[str] = mapped_column(String(64))
    approver: Mapped[str] = mapped_column(String(50))
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ApplicationSubmission(Base):
    __tablename__ = "application_submissions"
    __table_args__ = (UniqueConstraint("application_id", name="uq_application_submission_application"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    review_id: Mapped[int] = mapped_column(ForeignKey("application_reviews.id", ondelete="CASCADE"))
    key: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30))
    receipt: Mapped[dict | None] = mapped_column(JSON)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
